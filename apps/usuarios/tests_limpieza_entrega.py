"""
Comando limpiar_para_entrega: deja la base vacía con solo el rol
administrador y su usuario, para entregar la app a una clínica.
"""

import os
from datetime import time
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.agendamiento.models import Cita
from apps.directorio.models import Dueno, Mascota
from apps.facturacion.models import MovimientoCaja
from apps.inventario.models import Producto

from .models import Rol, Usuario

COMANDO = "limpiar_para_entrega"
CLAVE = "Clave-de-entrega-123*"


def con_clave(clave=CLAVE):
    return mock.patch.dict(os.environ, {"ENTREGA_ADMIN_PASSWORD": clave})


class LimpiezaEntregaTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        vet = Usuario.objects.create_user(
            username="vet_limpieza", password="Clave#12345", nombre_completo="Vet",
            id_rol=Rol.objects.get_or_create(nombre_rol="veterinario")[0])
        dueno = Dueno.objects.create(nombre_completo="Ana Pérez", telefono="3009990001", direccion="Cúcuta")
        mascota = Mascota.objects.create(id_dueno=dueno, nombre="Toby", especie="perro")
        Cita.objects.create(mascota=mascota, veterinario=vet, fecha=timezone.localdate(), hora_inicio=time(9))
        Producto.objects.create(codigo="P1", nombre="Champú", precio_venta=Decimal("15000"), stock_actual=3)
        MovimientoCaja.objects.create(tipo=MovimientoCaja.EGRESO, categoria="ARRIENDO", monto=Decimal("1000"),
                                      fecha=timezone.localdate(), descripcion="Arriendo")

    def correr(self, *args):
        salida = StringIO()
        call_command(COMANDO, *args, stdout=salida)
        return salida.getvalue()

    def assertNadaBorrado(self):
        self.assertEqual(Dueno.objects.count(), 1)
        self.assertTrue(Usuario.objects.filter(username="vet_limpieza").exists())

    # --- Sin --confirmar solo muestra -----------------------------------------

    def test_sin_confirmar_no_borra_nada(self):
        salida = self.correr()
        self.assertIn("directorio_dueno: 1", salida)
        self.assertIn("directorio_mascota: 1", salida)
        self.assertIn("Simulación: no se borró nada", salida)
        self.assertNadaBorrado()

    # --- Borrado ---------------------------------------------------------------

    def test_borra_todo_y_deja_solo_al_administrador(self):
        self.client.login(username="vet_limpieza", password="Clave#12345")   # deja una sesión guardada
        with con_clave():
            salida = self.correr("--confirmar", "--no-input")

        self.assertIn("Listo:", salida)
        for modelo in (Dueno, Mascota, Cita, Producto, MovimientoCaja):
            self.assertFalse(modelo.objects.exists(), modelo.__name__)
        self.assertEqual(list(Rol.objects.values_list("nombre_rol", flat=True)), ["administrador"])
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM django_session")
            self.assertEqual(cursor.fetchone()[0], 0)

        admin = Usuario.objects.get()
        self.assertEqual(admin.username, "OmarPradosPets")
        self.assertTrue(admin.check_password(CLAVE))
        self.assertTrue(admin.is_superuser and admin.is_staff and admin.is_active)
        self.assertTrue(admin.es_administrador)

    def test_el_administrador_entra_a_la_app(self):
        with con_clave():
            self.correr("--confirmar", "--no-input")
        self.assertTrue(self.client.login(username="OmarPradosPets", password=CLAVE))
        self.assertEqual(self.client.get(reverse("usuarios:usuarios_lista")).status_code, 200)

    def test_conserva_lo_de_django_y_reinicia_los_id(self):
        permisos, tipos = Permission.objects.count(), ContentType.objects.count()
        with con_clave():
            self.correr("--confirmar", "--no-input")
        self.assertEqual((Permission.objects.count(), ContentType.objects.count()), (permisos, tipos))
        self.assertEqual(Rol.objects.get().pk, 1)
        self.assertEqual(Usuario.objects.get().pk, 1)
        dueno = Dueno.objects.create(nombre_completo="Primer cliente", telefono="3009990002", direccion="Cúcuta")
        self.assertEqual(dueno.pk, 1)

    def test_usuario_y_nombre_propios(self):
        with con_clave():
            self.correr("--confirmar", "--no-input", "--usuario", "gerente", "--nombre", "Gerente Clínica")
        admin = Usuario.objects.get()
        self.assertEqual((admin.username, admin.nombre_completo), ("gerente", "Gerente Clínica"))

    def test_vacia_tambien_las_tablas_sobrantes(self):
        with connection.cursor() as cursor:
            cursor.execute("CREATE TABLE tabla_vieja_de_otra_rama (id serial PRIMARY KEY, dato text)")
            cursor.execute("INSERT INTO tabla_vieja_de_otra_rama (dato) VALUES ('x'), ('y')")
        self.assertIn("tabla_vieja_de_otra_rama", self.correr())
        with con_clave():
            self.correr("--confirmar", "--no-input")
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM tabla_vieja_de_otra_rama")
            self.assertEqual(cursor.fetchone()[0], 0)

    def test_avisa_si_la_contrasena_se_parece_al_usuario(self):
        with con_clave("OmarPradosPets9#"):
            salida = self.correr("--confirmar", "--no-input")
        self.assertIn("Aviso sobre la contraseña", salida)
        self.assertTrue(Usuario.objects.get().check_password("OmarPradosPets9#"))

    # --- Confirmación interactiva ---------------------------------------------

    def test_pide_la_frase_y_la_contrasena(self):
        with mock.patch("getpass.getpass", side_effect=[CLAVE, CLAVE]), \
             mock.patch("builtins.input", return_value="BORRAR TODO"):
            self.correr("--confirmar")
        self.assertTrue(Usuario.objects.get().check_password(CLAVE))
        self.assertFalse(Dueno.objects.exists())

    def test_frase_equivocada_cancela(self):
        with mock.patch("getpass.getpass", side_effect=[CLAVE, CLAVE]), \
             mock.patch("builtins.input", return_value="si"):
            with self.assertRaisesMessage(CommandError, "Cancelado"):
                self.correr("--confirmar")
        self.assertNadaBorrado()

    def test_contrasenas_distintas_cancela(self):
        with mock.patch("getpass.getpass", side_effect=[CLAVE, "otra"]):
            with self.assertRaisesMessage(CommandError, "no coinciden"):
                self.correr("--confirmar")
        self.assertNadaBorrado()

    def test_sin_preguntas_exige_la_variable(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ENTREGA_ADMIN_PASSWORD", None)
            with self.assertRaisesMessage(CommandError, "ENTREGA_ADMIN_PASSWORD"):
                self.correr("--confirmar", "--no-input")
        self.assertNadaBorrado()

    def test_si_algo_falla_no_se_borra_nada(self):
        with con_clave(), mock.patch(
                "apps.usuarios.management.commands.limpiar_para_entrega.crear_administrador",
                side_effect=RuntimeError("falla a propósito")):
            with self.assertRaises(RuntimeError):
                self.correr("--confirmar", "--no-input")
        self.assertNadaBorrado()
