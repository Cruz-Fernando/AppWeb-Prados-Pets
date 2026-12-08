from functools import wraps

from django.contrib import messages
from django.db import connection
from django.db.models import Q
from django.shortcuts import redirect, render

# Nombres que se usaron en algunas vistas pero que no existen como rol en la
# base de datos. Se traducen al rol real para no tener que cambiar cada vista.
# (En la clínica, quien hace la recepción tiene el rol «auxiliar».)
ALIAS_ROLES = {
    "recepcionista": "auxiliar",
}


def _normalizar(nombre_rol):
    nombre = (nombre_rol or "").strip().lower()
    return ALIAS_ROLES.get(nombre, nombre)


def obtener_rol(usuario):
    """Devuelve el nombre del rol del usuario en minúsculas ('' si no tiene)."""
    rol = getattr(usuario, "id_rol", None)
    return _normalizar(getattr(rol, "nombre_rol", ""))


def tiene_rol(usuario, *roles_permitidos):
    """True si el usuario es superusuario o tiene alguno de los roles dados."""
    if not getattr(usuario, "is_authenticated", False):
        return False
    if usuario.is_superuser:
        return True
    permitidos = {_normalizar(r) for r in roles_permitidos}
    return obtener_rol(usuario) in permitidos


def es_admin_principal(usuario):
    """True solo para el administrador principal (OmarPradosPets / superusuario)."""
    if not getattr(usuario, "is_authenticated", False):
        return False
    return bool(
        usuario.is_superuser
        or (getattr(usuario, "username", "") or "").strip().lower() == "omarpradospets"
    )


def tiene_modulo(usuario, *modulos_permitidos):
    """True si el usuario es administrador/superusuario o su rol tiene alguno de los módulos."""
    if not getattr(usuario, "is_authenticated", False):
        return False
    if usuario.is_superuser or getattr(usuario, "es_administrador", False):
        return True
    rol = getattr(usuario, "id_rol", None)
    if rol is None:
        return False
    activos = rol.modulos_activos
    return any(modulo in activos for modulo in modulos_permitidos)


def rol_requerido(*roles_permitidos):
    """
    Decorador que verifica si el usuario autenticado posee uno de los roles permitidos.
    Si no cumple con el rol, restringe el acceso y muestra un mensaje de advertencia.

    Uso:
        @login_required
        @rol_requerido("administrador")
        def mi_vista(request): ...
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect("usuarios:login")

            if tiene_rol(request.user, *roles_permitidos):
                return view_func(request, *args, **kwargs)

            messages.error(request, "No tienes permiso para acceder a este módulo.")
            return render(request, "403.html", status=403)

        return _wrapped_view
    return decorator


def modulo_requerido(*modulos_permitidos):
    """
    Decorador que verifica si el rol del usuario tiene habilitado al menos uno
    de los módulos indicados. El administrador siempre tiene acceso.

    Uso:
        @login_required
        @modulo_requerido("calendario")
        def calendario(request): ...
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect("usuarios:login")

            if tiene_modulo(request.user, *modulos_permitidos):
                return view_func(request, *args, **kwargs)

            messages.error(request, "No tienes permiso para acceder a este módulo.")
            return render(request, "403.html", status=403)

        return _wrapped_view
    return decorator


def _rol_es_veterinario(rol):
    nombre = _normalizar(rol.nombre_rol)
    if nombre == "veterinario":
        return True
    if nombre in ("administrador", "auxiliar"):
        return False
    return rol.tiene_modulo("historia_clinica")


def _rol_es_groomer(rol):
    nombre = _normalizar(rol.nombre_rol)
    if nombre == "groomer":
        return True
    if nombre in ("administrador", "auxiliar"):
        return False
    return rol.tiene_modulo("peluqueria") and not rol.tiene_modulo("facturacion")


def filtro_veterinarios():
    """
    Q() para usuarios que atienden consultas médicas:
    - Rol llamado «veterinario» (sin importar mayúsculas), o
    - Cualquier rol personalizado con Historia clínica habilitada (excepto administrador/auxiliar).
    """
    if connection.vendor == "postgresql":
        return Q(id_rol__nombre_rol__iexact="veterinario") | (
            Q(id_rol__modulos__contains=["historia_clinica"])
            & ~Q(id_rol__nombre_rol__iexact="administrador")
            & ~Q(id_rol__nombre_rol__iexact="auxiliar")
            & ~Q(id_rol__nombre_rol__iexact="recepcionista")
        )
    from .models import Rol

    ids = [r.pk for r in Rol.objects.all() if _rol_es_veterinario(r)]
    return Q(id_rol_id__in=ids)


def filtro_groomers():
    """
    Q() para usuarios que atienden servicios de peluquería:
    - Rol llamado «groomer» (sin importar mayúsculas), o
    - Cualquier rol personalizado con Peluquería habilitada y sin Facturación y caja.
    """
    if connection.vendor == "postgresql":
        return Q(id_rol__nombre_rol__iexact="groomer") | (
            Q(id_rol__modulos__contains=["peluqueria"])
            & ~Q(id_rol__modulos__contains=["facturacion"])
            & ~Q(id_rol__nombre_rol__iexact="administrador")
            & ~Q(id_rol__nombre_rol__iexact="auxiliar")
            & ~Q(id_rol__nombre_rol__iexact="recepcionista")
        )
    from .models import Rol

    ids = [r.pk for r in Rol.objects.all() if _rol_es_groomer(r)]
    return Q(id_rol_id__in=ids)
