import json
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.cache import cache
from django.db.models import Count, ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render

from config.middleware import SESION_ULTIMA_ACTIVIDAD

from .avatares import CLAVE_SESION_AVATAR, COOKIE_ULTIMO_AVATAR, elegir_avatar_nuevo
from .forms import RolForm, UsuarioCreacionForm, UsuarioRolForm
from .models import Rol, Usuario
from .modulos import PLANTILLAS_ROL, TODAS_LAS_CLAVES, modulos_agrupados
from .notificaciones import obtener_notificaciones
from .permissions import es_admin_principal, rol_requerido, tiene_modulo


# ---------------------------------------------------------------------
# Login con límite de intentos (protección contra fuerza bruta)
# ---------------------------------------------------------------------
MAX_INTENTOS_LOGIN = 5
BLOQUEO_LOGIN_SEGUNDOS = 15 * 60


def _ip_cliente(request):
    # Detrás del proxy de Railway, el último valor de X-Forwarded-For es el
    # que agrega el proxy más cercano (el más confiable).
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR", "")


class LoginSeguroView(LoginView):
    """
    LoginView de Django + bloqueo temporal tras MAX_INTENTOS_LOGIN fallos
    seguidos para la misma combinación IP + usuario. Si el usuario ya tiene
    sesión, lo manda directo al panel en vez de mostrar el login otra vez.
    """

    template_name = "usuarios/login.html"
    redirect_authenticated_user = True

    def _clave(self, request):
        usuario = (request.POST.get("username") or "").strip().lower()
        return f"login_fallos:{_ip_cliente(request)}:{usuario}"

    def post(self, request, *args, **kwargs):
        clave = self._clave(request)
        if cache.get(clave, 0) >= MAX_INTENTOS_LOGIN:
            form = self.get_form()
            form.add_error(
                None,
                "Demasiados intentos fallidos. Espera 15 minutos antes de volver a intentarlo.",
            )
            return self.render_to_response(
                self.get_context_data(form=form, bloqueado=True), status=429
            )
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        clave = self._clave(self.request)
        try:
            cache.add(clave, 0, BLOQUEO_LOGIN_SEGUNDOS)
            cache.incr(clave)
        except ValueError:  # la clave expiró justo entre add() e incr()
            cache.set(clave, 1, BLOQUEO_LOGIN_SEGUNDOS)
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(self._clave(self.request))
        avatar_anterior = (
            self.request.COOKIES.get(COOKIE_ULTIMO_AVATAR)
            or self.request.session.get(CLAVE_SESION_AVATAR)
        )
        response = super().form_valid(form)
        nuevo_avatar = elegir_avatar_nuevo(avatar_anterior)
        limite = getattr(settings, "SESSION_INACTIVITY_SECONDS", 3600)
        self.request.session[CLAVE_SESION_AVATAR] = nuevo_avatar
        self.request.session[SESION_ULTIMA_ACTIVIDAD] = time.time()
        self.request.session.set_expiry(limite)
        response.set_cookie(
            COOKIE_ULTIMO_AVATAR,
            nuevo_avatar,
            max_age=60 * 60 * 24 * 30,
            samesite="Lax",
        )
        return response


@login_required
def dashboard(request):
    recordatorios_pendientes = []
    if tiene_modulo(request.user, "recordatorios"):
        # Import local: evita una importación circular entre apps al arrancar.
        from apps.clinico.recordatorios import calcular_recordatorios

        recordatorios_pendientes = calcular_recordatorios()["pendientes"]

    context = {
        "es_administrador": request.user.es_administrador,
        # PB-14: los recordatorios por avisar aparecen solos al entrar al sistema
        "recordatorios_pendientes": recordatorios_pendientes,
    }
    return render(request, "usuarios/dashboard.html", context)


@login_required
def notificaciones(request):
    """Contenido de la campana. Lo pide el navegador después de cargar la página."""
    datos = obtener_notificaciones(request.user)
    response = render(request, "usuarios/_notificaciones_panel.html", datos)
    response["Cache-Control"] = "no-store"
    return response


# El rol administrador no se puede renombrar ni eliminar para no perder
# el acceso a la gestión del sistema. Los demás roles (veterinario, groomer,
# auxiliar o personalizados) los crea y configura libremente el administrador.
ROLES_PROTEGIDOS = ("administrador",)
ROLES_BASE = ROLES_PROTEGIDOS


def _administradores_activos(excluyendo_pk=None):
    """Usuarios activos con acceso total (superusuario o rol administrador)."""
    qs = Usuario.objects.filter(estado="activo").filter(
        Q(is_superuser=True) | Q(id_rol__nombre_rol__iexact="administrador")
    )
    if excluyendo_pk is not None:
        qs = qs.exclude(pk=excluyendo_pk)
    return qs


def _contexto_rol_form(form, modo, rol=None):
    seleccionados = set(form["modulos"].value() or [])
    plantillas = [
        {"clave": clave, "nombre": nombre, "modulos_json": json.dumps(modulos)}
        for clave, nombre, modulos in PLANTILLAS_ROL
    ]
    return {
        "form": form,
        "modo": modo,
        "rol": rol,
        "es_rol_admin": bool(rol and rol.es_administrador),
        "grupos_modulos": modulos_agrupados(),
        "seleccionados": seleccionados,
        "total_modulos": len(TODAS_LAS_CLAVES),
        "plantillas_rol": plantillas,
        "todas_claves_json": json.dumps(list(TODAS_LAS_CLAVES)),
    }


# ---------------------------------------------------------------------
# HU02 — "Como administrador, quiero gestionar roles y permisos,
# para controlar qué ve cada tipo de usuario."
# ---------------------------------------------------------------------


@login_required
@rol_requerido("administrador")
def roles_lista(request):
    roles = Rol.objects.annotate(total_usuarios=Count("usuarios")).order_by("nombre_rol")
    return render(
        request,
        "usuarios/roles_lista.html",
        {"roles": roles, "total_modulos": len(TODAS_LAS_CLAVES)},
    )


@login_required
@rol_requerido("administrador")
def rol_nuevo(request):
    if request.method == "POST":
        form = RolForm(request.POST)
        if form.is_valid():
            rol = form.save()
            messages.success(request, f"Rol «{rol.nombre_rol}» creado correctamente.")
            return redirect("usuarios:roles_lista")
    else:
        form = RolForm()
    return render(request, "usuarios/rol_form.html", _contexto_rol_form(form, "nuevo"))


@login_required
@rol_requerido("administrador")
def rol_editar(request, pk):
    rol = get_object_or_404(Rol, pk=pk)
    # Se guarda el nombre original: el ModelForm modifica `rol` en memoria al validar.
    nombre_original = rol.nombre_rol
    if request.method == "POST":
        form = RolForm(request.POST, instance=rol)
        if form.is_valid():
            nuevo_nombre = form.cleaned_data["nombre_rol"]
            if (
                nombre_original.strip().lower() in ROLES_PROTEGIDOS
                and nuevo_nombre.strip().lower() != nombre_original.strip().lower()
            ):
                form.add_error(
                    "nombre_rol",
                    f"El rol '{nombre_original}' no se puede renombrar: "
                    "el sistema depende de ese nombre para administrar la clínica.",
                )
            else:
                form.save()
                messages.success(request, "Rol y permisos actualizados correctamente.")
                return redirect("usuarios:roles_lista")
    else:
        form = RolForm(instance=rol)
    return render(
        request, "usuarios/rol_form.html", _contexto_rol_form(form, "editar", rol=rol)
    )


@login_required
@rol_requerido("administrador")
def rol_eliminar(request, pk):
    rol = get_object_or_404(Rol, pk=pk)
    if rol.nombre_rol.strip().lower() in ROLES_PROTEGIDOS:
        messages.error(
            request,
            f"El rol '{rol.nombre_rol}' no se puede eliminar: el sistema depende de él.",
        )
        return redirect("usuarios:roles_lista")
    if request.method == "POST":
        try:
            rol.delete()
            messages.success(request, f"Rol '{rol.nombre_rol}' eliminado.")
        except ProtectedError:
            messages.error(
                request,
                f"No se puede eliminar '{rol.nombre_rol}': todavía hay usuarios "
                "con ese rol asignado. Reasígnalos primero.",
            )
        return redirect("usuarios:roles_lista")
    return render(request, "usuarios/rol_confirmar_eliminar.html", {"rol": rol})


@login_required
@rol_requerido("administrador")
def usuarios_lista(request):
    puede_ver_claves = es_admin_principal(request.user)
    usuarios = list(Usuario.objects.select_related("id_rol").order_by("username"))
    if puede_ver_claves:
        for u in usuarios:
            u.clave_visible = "" if u == request.user else u.obtener_clave_visible()
    return render(
        request,
        "usuarios/usuarios_lista.html",
        {"usuarios": usuarios, "puede_ver_claves": puede_ver_claves},
    )


@login_required
@rol_requerido("administrador")
def usuario_nuevo(request):
    if request.method == "POST":
        form = UsuarioCreacionForm(request.POST)
        if form.is_valid():
            usuario = form.save()
            messages.success(
                request, f"Usuario '{usuario.username}' registrado correctamente."
            )
            return redirect("usuarios:usuarios_lista")
    else:
        form = UsuarioCreacionForm()
    return render(request, "usuarios/usuario_nuevo.html", {"form": form})


@login_required
@rol_requerido("administrador")
def usuario_editar(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    puede_cambiar_clave = es_admin_principal(request.user) and usuario != request.user
    if request.method == "POST":
        form = UsuarioRolForm(
            request.POST,
            instance=usuario,
            puede_cambiar_clave=puede_cambiar_clave,
        )
        if form.is_valid():
            nuevo_rol = form.cleaned_data["id_rol"]
            nuevo_estado = form.cleaned_data["estado"]
            seguira_siendo_admin = usuario.is_superuser or nuevo_rol.es_administrador
            sigue_activo = nuevo_estado == "activo"

            if usuario == request.user and not (seguira_siendo_admin and sigue_activo):
                form.add_error(
                    None,
                    "No puedes quitarte tu propio rol de administrador ni desactivar tu propia "
                    "cuenta: te quedarías sin acceso. Pídeselo a otro administrador.",
                )
            elif not (seguira_siendo_admin and sigue_activo) and not _administradores_activos(
                excluyendo_pk=usuario.pk
            ).exists():
                form.add_error(
                    None,
                    "Debe quedar al menos un administrador activo en el sistema.",
                )
            else:
                cambio_clave = bool(puede_cambiar_clave and form.cleaned_data.get("nueva_password1"))
                actualizado = form.save()
                if cambio_clave and actualizado == request.user:
                    update_session_auth_hash(request, actualizado)
                if cambio_clave:
                    messages.success(request, "Usuario y contraseña actualizados correctamente.")
                else:
                    messages.success(request, "Usuario actualizado correctamente.")
                return redirect("usuarios:usuarios_lista")
    else:
        form = UsuarioRolForm(instance=usuario, puede_cambiar_clave=puede_cambiar_clave)
    return render(
        request,
        "usuarios/usuario_form.html",
        {
            "form": form,
            "usuario": usuario,
            "puede_cambiar_clave": puede_cambiar_clave,
            "clave_actual_visible": usuario.obtener_clave_visible() if puede_cambiar_clave else "",
        },
    )


@login_required
@rol_requerido("administrador")
def usuario_eliminar(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    if usuario == request.user:
        messages.error(request, "No puedes eliminar tu propia cuenta de usuario.")
        return redirect("usuarios:usuarios_lista")
    if (
        usuario.es_administrador
        and usuario.estado == "activo"
        and not _administradores_activos(excluyendo_pk=usuario.pk).exists()
    ):
        messages.error(request, "No se puede eliminar al último administrador activo.")
        return redirect("usuarios:usuarios_lista")

    if request.method == "POST":
        nombre = usuario.username
        usuario.delete()
        messages.success(request, f"Usuario '{nombre}' eliminado correctamente.")
        return redirect("usuarios:usuarios_lista")

    return render(
        request, "usuarios/usuario_confirmar_eliminar.html", {"usuario": usuario}
    )
