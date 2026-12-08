"""Cada rol entra solo a los módulos que el administrador le habilitó."""

from django.test import TestCase
from django.urls import reverse

from apps.usuarios.models import Rol, Usuario
from apps.usuarios.modulos import TODAS_LAS_CLAVES
from apps.usuarios.permissions import filtro_groomers, filtro_veterinarios

INVENTARIO = ["/inventario/", "/inventario/nuevo/", "/inventario/reposicion/",
              "/inventario/kardex/", "/inventario/exportar-excel/", "/inventario/cargar-excel/"]
CLINICO = ["/clinico/historial/", "/clinico/hospitalizacion/"]
PELUQUERIA = ["/peluqueria/", "/peluqueria/agendar/"]


class PermisosPorModuloTests(TestCase):
    def entrar(self, nombre_rol):
        rol, _ = Rol.objects.get_or_create(nombre_rol=nombre_rol)
        usuario = Usuario.objects.create_user(
            username=f"permiso_{nombre_rol}", password="Clave#12345",
            nombre_completo=nombre_rol.title(), id_rol=rol,
        )
        self.client.force_login(usuario)

    def assert_estado(self, urls, esperado):
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, esperado)

    def test_domiciliario_no_entra_a_inventario_clinico_ni_peluqueria(self):
        self.entrar("domiciliario")
        self.assert_estado(INVENTARIO + CLINICO + PELUQUERIA + ["/clinico/recordatorios/"], 403)

    def test_groomer_solo_peluqueria_y_recordatorios(self):
        self.entrar("groomer")
        self.assert_estado(INVENTARIO + CLINICO, 403)
        self.assert_estado(PELUQUERIA + ["/clinico/recordatorios/"], 200)

    def test_auxiliar_entra_a_todo_lo_operativo(self):
        self.entrar("auxiliar")
        self.assert_estado(INVENTARIO + CLINICO + PELUQUERIA + ["/clinico/recordatorios/"], 200)

    def test_veterinario_no_entra_a_peluqueria(self):
        self.entrar("veterinario")
        self.assert_estado(INVENTARIO + CLINICO, 200)
        self.assert_estado(PELUQUERIA, 403)


class RolesYModulosDinamicosTests(TestCase):
    """El administrador crea roles/usuarios y habilita módulo por módulo."""

    def setUp(self):
        self.rol_admin, _ = Rol.objects.get_or_create(nombre_rol="administrador")
        self.admin = Usuario.objects.create_user(
            username="admin_modulos",
            password="Clave#12345",
            nombre_completo="Admin Clínica",
            id_rol=self.rol_admin,
        )
        self.client.force_login(self.admin)

    def test_navegacion_entre_usuarios_y_roles(self):
        r_usuarios = self.client.get(reverse("usuarios:usuarios_lista"))
        self.assertEqual(r_usuarios.status_code, 200)
        self.assertContains(r_usuarios, reverse("usuarios:roles_lista"))

        r_roles = self.client.get(reverse("usuarios:roles_lista"))
        self.assertEqual(r_roles.status_code, 200)
        self.assertContains(r_roles, reverse("usuarios:usuarios_lista"))
        self.assertContains(r_roles, "Módulos habilitados")

    def test_admin_crea_rol_con_modulos_especificos_y_usuario_solo_entra_a_esos(self):
        resp = self.client.post(
            reverse("usuarios:rol_nuevo"),
            {
                "nombre_rol": "Asistente de Agenda",
                "descripcion": "Solo ve calendario, agenda citas y hospitalización.",
                "modulos": ["calendario", "agendar_cita", "hospitalizacion"],
            },
        )
        self.assertRedirects(resp, reverse("usuarios:roles_lista"))

        rol = Rol.objects.get(nombre_rol="Asistente de Agenda")
        self.assertEqual(rol.modulos, ["calendario", "agendar_cita", "hospitalizacion"])

        empleado = Usuario.objects.create_user(
            username="emp_agenda",
            password="Clave#12345",
            nombre_completo="Laura Agenda",
            id_rol=rol,
        )
        self.client.force_login(empleado)

        # Permitidos
        for url in (
            reverse("agendamiento:calendario"),
            reverse("agendamiento:agendar_cita"),
            reverse("clinico:hospitalizacion"),
        ):
            with self.subTest(permitida=url):
                self.assertEqual(self.client.get(url).status_code, 200)

        # Denegados (incluyendo Historia clínica separada de Hospitalización)
        for url in (
            "/directorio/buscar/",
            reverse("clinico:seleccionar_mascota_historial"),
            reverse("clinico:recordatorios"),
            reverse("peluqueria:agendar"),
            reverse("inventario:lista"),
            reverse("facturacion:facturas"),
            reverse("facturacion:panel"),
            reverse("reportes:semanal"),
            reverse("usuarios:usuarios_lista"),
        ):
            with self.subTest(denegada=url):
                self.assertEqual(self.client.get(url).status_code, 403)

        # El menú lateral y el panel solo muestran los módulos habilitados
        panel = self.client.get(reverse("usuarios:dashboard"))
        self.assertContains(panel, 'id="nav-calendario"')
        self.assertContains(panel, 'id="nav-citas"')
        self.assertContains(panel, 'id="nav-hospitalizacion"')
        self.assertNotContains(panel, 'id="nav-historia-clinica"')
        self.assertNotContains(panel, 'id="nav-peluqueria"')
        self.assertNotContains(panel, 'id="nav-inventario"')
        self.assertNotContains(panel, 'id="nav-facturacion"')
        self.assertNotContains(panel, 'id="nav-reportes"')
        self.assertNotContains(panel, 'id="nav-usuarios"')

    def test_editar_modulos_de_rol_actualiza_acceso_inmediatamente(self):
        rol = Rol.objects.create(nombre_rol="Operador", modulos=["calendario"])
        empleado = Usuario.objects.create_user(
            username="operador1", password="Clave#12345", nombre_completo="Operador", id_rol=rol
        )

        # Al principio entra a calendario pero no a reportes ni peluquería
        self.client.force_login(empleado)
        self.assertEqual(self.client.get(reverse("agendamiento:calendario")).status_code, 200)
        self.assertEqual(self.client.get(reverse("reportes:semanal")).status_code, 403)
        self.assertEqual(self.client.get(reverse("peluqueria:agendar")).status_code, 403)

        # El administrador edita el rol: quita calendario y habilita peluquería y reportes
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("usuarios:rol_editar", args=[rol.pk]),
            {
                "nombre_rol": "Operador",
                "descripcion": "Actualizado",
                "modulos": ["peluqueria", "reportes"],
            },
        )
        self.assertRedirects(resp, reverse("usuarios:roles_lista"))

        # Ahora el empleado entra a peluquería y reportes, pero ya no a calendario
        self.client.force_login(empleado)
        self.assertEqual(self.client.get(reverse("agendamiento:calendario")).status_code, 403)
        self.assertEqual(self.client.get(reverse("peluqueria:agendar")).status_code, 200)
        self.assertEqual(self.client.get(reverse("reportes:semanal")).status_code, 200)

    def test_rol_sin_modulos_no_hereda_permisos_ni_muestra_accesos(self):
        # Incluso si el administrador crea un rol llamado «veterinario» sin marcar módulos,
        # debe respetar exactamente los 0 módulos seleccionados (lista vacía).
        Rol.objects.filter(nombre_rol__iexact="veterinario").delete()
        resp = self.client.post(
            reverse("usuarios:rol_nuevo"),
            {"nombre_rol": "Veterinario", "descripcion": "Sin permisos aún"},
        )
        self.assertRedirects(resp, reverse("usuarios:roles_lista"))

        rol = Rol.objects.get(nombre_rol="Veterinario")
        self.assertEqual(rol.modulos, [])

        vet = Usuario.objects.create_user(
            username="vet_cero", password="Clave#12345", nombre_completo="Vet Cero", id_rol=rol
        )
        self.client.force_login(vet)
        self.assertEqual(self.client.get(reverse("agendamiento:calendario")).status_code, 403)
        self.assertEqual(self.client.get(reverse("clinico:hospitalizacion")).status_code, 403)
        panel = self.client.get(reverse("usuarios:dashboard"))
        self.assertContains(panel, "todavía no tiene módulos habilitados")

    def test_roles_personalizados_aparecen_en_selectores_de_veterinario_y_groomer(self):
        rol_medico = Rol.objects.create(
            nombre_rol="Médico Clínico",
            modulos=["calendario", "agendar_cita", "historia_clinica", "hospitalizacion"],
        )
        rol_estilista = Rol.objects.create(
            nombre_rol="Estilista Canino",
            modulos=["calendario", "peluqueria", "ganancias_peluqueria"],
        )
        medico = Usuario.objects.create_user(
            username="doc_custom", password="Clave#12345", nombre_completo="Dr. Custom", id_rol=rol_medico
        )
        estilista = Usuario.objects.create_user(
            username="estilista_custom", password="Clave#12345", nombre_completo="Sofía Estilista", id_rol=rol_estilista
        )

        self.assertIn(medico, Usuario.objects.filter(filtro_veterinarios()))
        self.assertNotIn(estilista, Usuario.objects.filter(filtro_veterinarios()))

        self.assertIn(estilista, Usuario.objects.filter(filtro_groomers()))
        self.assertNotIn(medico, Usuario.objects.filter(filtro_groomers()))

        # El médico puede entrar a ingresar paciente en hospitalización (puede_registrar)
        self.client.force_login(medico)
        self.assertEqual(self.client.get(reverse("clinico:ingresar_paciente")).status_code, 200)

        # La estilista solo ve sus propias ganancias (sin pestañas de facturación)
        self.client.force_login(estilista)
        r = self.client.get(reverse("facturacion:panel"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Mis ganancias")
        self.assertEqual(self.client.get(reverse("facturacion:facturas")).status_code, 403)

    def test_nombre_rol_unico_sin_importar_mayusculas(self):
        Rol.objects.get_or_create(nombre_rol="groomer")
        resp = self.client.post(
            reverse("usuarios:rol_nuevo"),
            {"nombre_rol": "Groomer", "descripcion": "", "modulos": ["peluqueria"]},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Ya existe un rol con ese nombre.")

    def test_administrador_siempre_conserva_todos_los_modulos(self):
        resp = self.client.post(
            reverse("usuarios:rol_editar", args=[self.rol_admin.pk]),
            {"nombre_rol": "administrador", "descripcion": "Admin principal"},
        )
        self.assertRedirects(resp, reverse("usuarios:roles_lista"))
        self.rol_admin.refresh_from_db()
        self.assertEqual(set(self.rol_admin.modulos_activos), set(TODAS_LAS_CLAVES))
