import time

from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse

from config.middleware import SESION_ULTIMA_ACTIVIDAD

from .avatares import AVATAR_POR_CLAVE, CLAVE_SESION_AVATAR
from .models import Rol, Usuario


def _usuario(username, rol, password="Clave-segura-123", **extra):
    rol_obj, _ = Rol.objects.get_or_create(nombre_rol=rol)
    extra.setdefault("nombre_completo", username.title())
    return Usuario.objects.create_user(
        username=username, password=password, id_rol=rol_obj, **extra,
    )


class LoginObligatorioTests(TestCase):
    """Nadie puede entrar a una ruta escribiendo la URL sin iniciar sesión."""

    RUTAS = [
        "/panel/", "/directorio/buscar/", "/directorio/registrar-dueno/",
        "/peluqueria/", "/peluqueria/agendar/", "/peluqueria/buscar-mascota/?q=ab",
        "/agendamiento/calendario/", "/agendamiento/agendar/", "/usuarios/", "/roles/",
        "/ruta-que-no-existe/",
    ]

    def test_rutas_redirigen_al_login(self):
        for ruta in self.RUTAS:
            with self.subTest(ruta=ruta):
                r = self.client.get(ruta)
                self.assertEqual(r.status_code, 302)
                self.assertTrue(r["Location"].startswith("/login/"), r["Location"])

    def test_fetch_sin_sesion_recibe_401_json(self):
        r = self.client.get("/peluqueria/buscar-mascota/?q=ab", headers={"Sec-Fetch-Mode": "cors"})
        self.assertEqual(r.status_code, 401)
        self.assertIn("error", r.json())

    def test_login_y_estaticos_siguen_abiertos(self):
        self.assertEqual(self.client.get("/login/").status_code, 200)

    def test_con_sesion_se_puede_entrar(self):
        _usuario("ana", "auxiliar")
        self.client.login(username="ana", password="Clave-segura-123")
        self.assertEqual(self.client.get("/panel/").status_code, 200)

    def test_usuario_logueado_en_login_va_al_panel(self):
        _usuario("ana", "auxiliar")
        self.client.login(username="ana", password="Clave-segura-123")
        r = self.client.get("/login/")
        self.assertRedirects(r, "/panel/", fetch_redirect_response=False)


class LoginLimiteIntentosTests(TestCase):
    def setUp(self):
        cache.clear()
        _usuario("ana", "auxiliar")

    def test_bloquea_tras_cinco_fallos_aunque_luego_la_clave_sea_correcta(self):
        for _ in range(5):
            r = self.client.post("/login/", {"username": "ana", "password": "mala"})
            self.assertEqual(r.status_code, 200)
        r = self.client.post("/login/", {"username": "ana", "password": "Clave-segura-123"})
        self.assertEqual(r.status_code, 429)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_correcto_reinicia_el_contador(self):
        for _ in range(3):
            self.client.post("/login/", {"username": "ana", "password": "mala"})
        r = self.client.post("/login/", {"username": "ana", "password": "Clave-segura-123"})
        self.assertEqual(r.status_code, 302)
        self.client.logout()
        for _ in range(4):
            self.client.post("/login/", {"username": "ana", "password": "mala"})
        r = self.client.post("/login/", {"username": "ana", "password": "Clave-segura-123"})
        self.assertEqual(r.status_code, 302)


class AdministradoresProtegidosTests(TestCase):
    def setUp(self):
        self.admin = _usuario("jefe", "administrador")
        self.client.login(username="jefe", password="Clave-segura-123")
        self.rol_vet = Rol.objects.get_or_create(nombre_rol="veterinario")[0]

    def test_admin_no_puede_quitarse_su_propio_rol(self):
        r = self.client.post(
            reverse("usuarios:usuario_editar", args=[self.admin.pk]),
            {"id_rol": self.rol_vet.pk, "estado": "activo"},
        )
        self.assertEqual(r.status_code, 200)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.id_rol.nombre_rol, "administrador")

    def test_admin_no_puede_desactivarse(self):
        r = self.client.post(
            reverse("usuarios:usuario_editar", args=[self.admin.pk]),
            {"id_rol": self.admin.id_rol_id, "estado": "inactivo"},
        )
        self.assertEqual(r.status_code, 200)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.estado, "activo")

    def test_no_se_puede_degradar_al_ultimo_administrador(self):
        otro = _usuario("otro", "administrador")
        # Con otro admin activo, degradar a "otro" sí se permite...
        r = self.client.post(
            reverse("usuarios:usuario_editar", args=[otro.pk]),
            {"id_rol": self.rol_vet.pk, "estado": "activo"},
        )
        self.assertEqual(r.status_code, 302)
        # ...pero si "otro" es el único admin activo restante, no
        otro.refresh_from_db()
        self.assertEqual(otro.id_rol.nombre_rol, "veterinario")

    def test_roles_base_no_se_renombran_ni_se_eliminan(self):
        rol_admin = self.admin.id_rol
        r = self.client.post(
            reverse("usuarios:rol_editar", args=[rol_admin.pk]),
            {"nombre_rol": "jefe-supremo", "descripcion": ""},
        )
        self.assertEqual(r.status_code, 200)
        rol_admin.refresh_from_db()
        self.assertEqual(rol_admin.nombre_rol, "administrador")

        r = self.client.post(reverse("usuarios:rol_eliminar", args=[rol_admin.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Rol.objects.filter(pk=rol_admin.pk).exists())


class ComandoUsuariosPruebaTests(TestCase):
    @override_settings(DEBUG=False)
    def test_se_niega_fuera_de_desarrollo(self):
        with self.assertRaises(CommandError):
            call_command("crear_usuarios_prueba")
        self.assertFalse(Usuario.objects.filter(username="administrador").exists())


class SesionInactividadTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario = _usuario("carlos_inactivo", "auxiliar", nombre_completo="Carlos Andrés Gómez")
        self.client.post("/login/", {"username": "carlos_inactivo", "password": "Clave-segura-123"})

    def test_sesion_configurada_a_una_hora(self):
        self.assertEqual(settings.SESSION_INACTIVITY_SECONDS, 3600)
        self.assertEqual(settings.SESSION_COOKIE_AGE, 3600)

    def test_sesion_sigue_activa_antes_de_una_hora(self):
        sesion = self.client.session
        sesion[SESION_ULTIMA_ACTIVIDAD] = time.time() - (59 * 60)
        sesion.save()

        r = self.client.get("/panel/")
        self.assertEqual(r.status_code, 200)

    def test_sesion_vence_tras_una_hora_de_inactividad_y_redirige_al_login(self):
        sesion = self.client.session
        sesion[SESION_ULTIMA_ACTIVIDAD] = time.time() - 3601
        sesion.save()

        r = self.client.get("/panel/", follow=True)
        self.assertRedirects(r, "/login/?next=/panel/")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertContains(r, "1 hora de inactividad")

    def test_peticion_ajax_con_sesion_vencida_recibe_401(self):
        sesion = self.client.session
        sesion[SESION_ULTIMA_ACTIVIDAD] = time.time() - 3605
        sesion.save()

        r = self.client.get("/notificaciones/", headers={"Sec-Fetch-Mode": "cors"})
        self.assertEqual(r.status_code, 401)
        self.assertIn("inactividad", r.json()["error"])

    def test_notificaciones_no_renuevan_la_ultima_actividad(self):
        marca = time.time() - 300
        sesion = self.client.session
        sesion[SESION_ULTIMA_ACTIVIDAD] = marca
        sesion.save()

        r = self.client.get("/notificaciones/")
        self.assertEqual(r.status_code, 200)
        self.assertAlmostEqual(self.client.session[SESION_ULTIMA_ACTIVIDAD], marca, delta=1)


class AvatarMascotaSesionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario = _usuario(
            "laura_perfil",
            "veterinario",
            nombre_completo="Laura Sofía Martínez Pérez",
        )

    def test_avatar_cambia_en_cada_inicio_de_sesion_y_muestra_nombre_y_rol(self):
        r1 = self.client.post("/login/", {"username": "laura_perfil", "password": "Clave-segura-123"})
        self.assertEqual(r1.status_code, 302)
        avatar_1 = self.client.session.get(CLAVE_SESION_AVATAR)
        self.assertIn(avatar_1, AVATAR_POR_CLAVE)

        # Dentro de la misma sesión el avatar se mantiene y se muestra nombre completo + rol
        panel = self.client.get("/panel/")
        self.assertEqual(panel.status_code, 200)
        self.assertContains(panel, f"pet-avatar--{avatar_1}")
        self.assertContains(panel, "Laura Sofía Martínez Pérez")
        self.assertContains(panel, "Veterinario")
        self.assertEqual(self.client.session.get(CLAVE_SESION_AVATAR), avatar_1)

        # Al cerrar e iniciar sesión de nuevo, el avatar cambia por otra mascota
        self.client.post("/logout/")
        r2 = self.client.post("/login/", {"username": "laura_perfil", "password": "Clave-segura-123"})
        self.assertEqual(r2.status_code, 302)
        avatar_2 = self.client.session.get(CLAVE_SESION_AVATAR)
        self.assertIn(avatar_2, AVATAR_POR_CLAVE)
        self.assertNotEqual(avatar_2, avatar_1)


class ClavesAdminPrincipalTests(TestCase):
    """Solo Omar (administrador principal / superusuario) ve y cambia contraseñas."""

    def setUp(self):
        cache.clear()
        self.omar = _usuario("OmarPradosPets", "administrador", is_superuser=True, nombre_completo="Omar")
        self.otro_admin = _usuario("otro_admin", "administrador", is_superuser=False, nombre_completo="Otro Admin")
        self.rol_vet = Rol.objects.get_or_create(nombre_rol="veterinario")[0]

    def test_omar_ve_y_cambia_contrasena_de_otros_usuarios(self):
        self.client.force_login(self.omar)
        r = self.client.post(
            reverse("usuarios:usuario_nuevo"),
            {
                "username": "vet_clave",
                "nombre_completo": "Dra. Clave",
                "telefono": "3001234567",
                "id_rol": self.rol_vet.pk,
                "estado": "activo",
                "password1": "VetSeguro#2026",
                "password2": "VetSeguro#2026",
            },
        )
        self.assertRedirects(r, reverse("usuarios:usuarios_lista"))
        vet = Usuario.objects.get(username="vet_clave")
        self.assertNotEqual(vet.clave_cifrada, "VetSeguro#2026")
        self.assertEqual(vet.obtener_clave_visible(), "VetSeguro#2026")

        lista = self.client.get(reverse("usuarios:usuarios_lista"))
        self.assertContains(lista, 'data-clave="VetSeguro#2026"')

        r_edit = self.client.post(
            reverse("usuarios:usuario_editar", args=[vet.pk]),
            {
                "id_rol": self.rol_vet.pk,
                "estado": "activo",
                "nueva_password1": "NuevaClave#9988",
                "nueva_password2": "NuevaClave#9988",
            },
        )
        self.assertRedirects(r_edit, reverse("usuarios:usuarios_lista"))
        vet.refresh_from_db()
        self.assertTrue(vet.check_password("NuevaClave#9988"))
        self.assertEqual(vet.obtener_clave_visible(), "NuevaClave#9988")

    def test_otro_administrador_no_ve_ni_puede_cambiar_contrasenas(self):
        vet = _usuario("vet_privado", "veterinario", password="ClaveInicial#123")
        vet.guardar_clave_visible("ClaveInicial#123")
        vet.save()

        self.client.force_login(self.otro_admin)
        lista = self.client.get(reverse("usuarios:usuarios_lista"))
        self.assertEqual(lista.status_code, 200)
        self.assertNotContains(lista, "ClaveInicial#123")
        self.assertNotContains(lista, "data-toggle-clave")

        form_get = self.client.get(reverse("usuarios:usuario_editar", args=[vet.pk]))
        self.assertEqual(form_get.status_code, 200)
        self.assertNotContains(form_get, "ClaveInicial#123")
        self.assertNotContains(form_get, "nueva_password1")

        # Aunque envíe los campos por POST manual, la contraseña no cambia
        self.client.post(
            reverse("usuarios:usuario_editar", args=[vet.pk]),
            {
                "id_rol": self.rol_vet.pk,
                "estado": "activo",
                "nueva_password1": "Hackeada#9999",
                "nueva_password2": "Hackeada#9999",
            },
        )
        vet.refresh_from_db()
        self.assertTrue(vet.check_password("ClaveInicial#123"))
        self.assertFalse(vet.check_password("Hackeada#9999"))
