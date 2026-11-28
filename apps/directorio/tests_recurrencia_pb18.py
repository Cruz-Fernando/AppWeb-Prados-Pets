"""
PB-18 / RF15 · Clasificación por colores de los clientes recurrentes.

Criterio de aceptación: cada dueño muestra su nivel (Nuevo, Ocasional,
Frecuente, VIP) según sus visitas de los últimos 12 meses; una visita es una
consulta atendida o una peluquería realizada, y el contador se mantiene al día
solo (señales, comando y pantallas).

Ojo: TestCase envuelve cada prueba en una transacción que nunca se confirma,
así que el recálculo de las señales (transaction.on_commit) solo corre dentro
de captureOnCommitCallbacks(execute=True).
"""

from datetime import date, datetime, time, timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.agendamiento.models import Cita
from apps.facturacion import servicios
from apps.peluqueria.models import CitaPeluqueria
from apps.usuarios.models import Rol

from . import recurrencia
from .models import Dueno, Mascota
from .recurrencia import (actualizar_visitas, contar_visitas, es_recurrente, inicio_ventana, nivel_de,
                          refrescar_duenos, vincular_peluquerias_sin_mascota)

Usuario = get_user_model()

# Día fijo para las pruebas de conteo que reciben `hoy`.
HOY = date(2026, 11, 28)


def crear_usuario(username, rol):
    return Usuario.objects.create_user(
        username=username, password="Clave#12345", nombre_completo=username.title(),
        id_rol=Rol.objects.get_or_create(nombre_rol=rol)[0],
    )


def momento(dia, hora, minuto=0):
    """Datetime con la zona de la clínica (America/Bogota)."""
    return timezone.make_aware(datetime.combine(dia, time(hora, minuto)))


class Fabrica:
    """Atajos para crear citas sin repetir los campos obligatorios."""

    _hora = 6

    @classmethod
    def consulta(cls, mascota, fecha, estado="atendida"):
        # Cada consulta en una hora distinta: la restricción única es veterinario + fecha + hora.
        cls._hora = cls._hora % 17 + 1
        return Cita.objects.create(mascota=mascota, veterinario=cls.vet, fecha=fecha,
                                   hora_inicio=time(cls._hora, 0), estado=estado)

    @staticmethod
    def peluqueria(mascota, cuando, estado="Realizada", nombre=None, raza="Criollo"):
        return CitaPeluqueria.objects.create(
            mascota=mascota, nombre_mascota=nombre or (mascota.nombre if mascota else "Sin nombre"),
            raza=raza, fecha_hora=cuando, estado=estado, precio=40000)


# ---------------------------------------------------------------------------
# Niveles y ventana (sin base de datos)
# ---------------------------------------------------------------------------

class NivelesTests(SimpleTestCase):

    def test_limites_entre_niveles(self):
        casos = {0: "nuevo", 1: "nuevo", 2: "ocasional", 3: "ocasional",
                 4: "frecuente", 7: "frecuente", 8: "vip", 50: "vip"}
        for visitas, clave in casos.items():
            self.assertEqual(nivel_de(visitas).clave, clave, visitas)

    def test_sin_dato_es_nuevo(self):
        self.assertEqual(nivel_de(None).clave, "nuevo")
        self.assertFalse(es_recurrente(None))

    def test_recurrente_desde_frecuente(self):
        self.assertFalse(es_recurrente(3))
        self.assertTrue(es_recurrente(4))
        self.assertTrue(es_recurrente(8))

    def test_rangos_y_descripcion(self):
        rangos = [n.rango for n in recurrencia.TODOS_LOS_NIVELES]
        self.assertEqual(rangos, ["0 a 1 visitas", "2 a 3 visitas", "4 a 7 visitas", "8 o más visitas"])
        self.assertEqual(nivel_de(9).descripcion, "VIP: 8 o más visitas en los últimos 12 meses")

    def test_colores_para_la_pantalla(self):
        self.assertEqual([n.color for n in recurrencia.TODOS_LOS_NIVELES], ["gris", "azul", "verde", "dorado"])
        self.assertEqual(nivel_de(5).como_dict(), {
            "clave": "frecuente", "etiqueta": "Frecuente", "color": "verde",
            "descripcion": "Frecuente: 4 a 7 visitas en los últimos 12 meses"})

    def test_inicio_de_la_ventana(self):
        self.assertEqual(inicio_ventana(HOY), date(2025, 11, 28))
        self.assertEqual(inicio_ventana(date(2026, 1, 15)), date(2025, 1, 15))
        # 29 de febrero → 28 de febrero del año anterior
        self.assertEqual(inicio_ventana(date(2028, 2, 29)), date(2027, 2, 28))

    def test_normalizar_nombres(self):
        self.assertEqual(recurrencia._normalizar("  Pepín  Ñoño "), "pepin nono")
        self.assertEqual(recurrencia._normalizar(None), "")


# ---------------------------------------------------------------------------
# Conteo de visitas
# ---------------------------------------------------------------------------

class ConteoTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        Fabrica.vet = crear_usuario("vet_pb18", "veterinario")
        cls.ana = Dueno.objects.create(nombre_completo="Ana Ruiz", telefono="3001800001", direccion="Calle 1")
        cls.toby = Mascota.objects.create(id_dueno=cls.ana, nombre="Toby", especie="perro")
        cls.mia = Mascota.objects.create(id_dueno=cls.ana, nombre="Mía", especie="gato")
        cls.luis = Dueno.objects.create(nombre_completo="Luis Mora", telefono="3001800002", direccion="Calle 2")
        cls.rex = Mascota.objects.create(id_dueno=cls.luis, nombre="Rex", especie="perro")

    def test_solo_cuentan_consultas_atendidas(self):
        Fabrica.consulta(self.toby, HOY - timedelta(days=3), "atendida")
        Fabrica.consulta(self.toby, HOY - timedelta(days=4), "programada")
        Fabrica.consulta(self.toby, HOY - timedelta(days=5), "cancelada")
        self.assertEqual(contar_visitas(hoy=HOY), {self.ana.pk: 1})

    def test_solo_cuentan_peluquerias_realizadas_con_mascota(self):
        Fabrica.peluqueria(self.toby, momento(HOY, 9), "Realizada")
        Fabrica.peluqueria(self.toby, momento(HOY, 10), "Programada")
        Fabrica.peluqueria(self.toby, momento(HOY, 11), "Cancelada")
        Fabrica.peluqueria(None, momento(HOY, 12), "Realizada", nombre="Toby")   # antigua, sin vincular
        self.assertEqual(contar_visitas(hoy=HOY), {self.ana.pk: 1})

    def test_bordes_de_la_ventana_de_consultas(self):
        Fabrica.consulta(self.toby, inicio_ventana(HOY))                       # primer día: cuenta
        Fabrica.consulta(self.toby, inicio_ventana(HOY) - timedelta(days=1))   # un día antes: no
        Fabrica.consulta(self.toby, HOY)                                       # hoy: cuenta
        Fabrica.consulta(self.toby, HOY + timedelta(days=1))   # cobrada por adelantado: aún no
        self.assertEqual(contar_visitas(hoy=HOY), {self.ana.pk: 2})

    def test_bordes_de_la_ventana_de_peluqueria(self):
        Fabrica.peluqueria(self.toby, momento(inicio_ventana(HOY), 0, 5))
        Fabrica.peluqueria(self.toby, momento(inicio_ventana(HOY) - timedelta(days=1), 23, 55))
        Fabrica.peluqueria(self.toby, momento(HOY, 23, 30))
        Fabrica.peluqueria(self.toby, momento(HOY + timedelta(days=1), 0, 30))
        self.assertEqual(contar_visitas(hoy=HOY), {self.ana.pk: 2})

    def test_cada_cita_cuenta_aunque_sea_el_mismo_dia(self):
        Fabrica.consulta(self.toby, HOY)
        Fabrica.peluqueria(self.toby, momento(HOY, 15))
        self.assertEqual(contar_visitas(hoy=HOY), {self.ana.pk: 2})

    def test_suma_las_visitas_de_todas_las_mascotas_del_dueno(self):
        Fabrica.consulta(self.toby, HOY - timedelta(days=10))
        Fabrica.consulta(self.mia, HOY - timedelta(days=20))
        Fabrica.peluqueria(self.mia, momento(HOY - timedelta(days=30), 10))
        Fabrica.consulta(self.rex, HOY - timedelta(days=2))
        self.assertEqual(contar_visitas(hoy=HOY), {self.ana.pk: 3, self.luis.pk: 1})

    def test_filtrar_por_duenos(self):
        Fabrica.consulta(self.toby, HOY)
        Fabrica.consulta(self.rex, HOY)
        self.assertEqual(contar_visitas([self.luis.pk], hoy=HOY), {self.luis.pk: 1})
        self.assertEqual(contar_visitas([], hoy=HOY), {})

    def test_es_una_sola_consulta(self):
        for dias in range(5):
            Fabrica.consulta(self.toby, HOY - timedelta(days=dias))
            Fabrica.peluqueria(self.rex, momento(HOY - timedelta(days=dias), 8))
        with self.assertNumQueries(1):
            contar_visitas(hoy=HOY)

    def test_actualizar_guarda_solo_lo_que_cambio(self):
        for dias in range(4):
            Fabrica.consulta(self.toby, HOY - timedelta(days=dias))
        cambiados = actualizar_visitas(hoy=HOY)
        self.assertEqual([d.pk for d in cambiados], [self.ana.pk])
        self.ana.refresh_from_db()
        self.assertEqual((self.ana.numero_visitas, self.ana.es_recurrente), (4, True))
        self.assertEqual(actualizar_visitas(hoy=HOY), [])   # nada nuevo: no guarda nada

    def test_actualizar_un_queryset(self):
        Fabrica.consulta(self.toby, HOY)
        Fabrica.consulta(self.rex, HOY)
        actualizar_visitas(Dueno.objects.filter(pk=self.luis.pk), hoy=HOY)
        self.ana.refresh_from_db()
        self.luis.refresh_from_db()
        self.assertEqual((self.ana.numero_visitas, self.luis.numero_visitas), (0, 1))

    def test_refrescar_corrige_lo_guardado_cuando_la_ventana_avanza(self):
        # Una visita justo en el primer día de la ventana: mañana ya no cuenta,
        # aunque ninguna cita cambie.
        Fabrica.consulta(self.toby, inicio_ventana(HOY))
        refrescar_duenos([self.ana], hoy=HOY)
        self.assertEqual(Dueno.objects.get(pk=self.ana.pk).numero_visitas, 1)

        dueno = Dueno.objects.get(pk=self.ana.pk)
        refrescar_duenos([dueno], hoy=HOY + timedelta(days=1))
        self.assertEqual(dueno.numero_visitas, 0)                                   # el objeto en pantalla
        self.assertEqual(Dueno.objects.get(pk=self.ana.pk).numero_visitas, 0)       # y la base

    def test_refrescar_sin_cambios_cuesta_una_consulta(self):
        duenos = list(Dueno.objects.all())
        with self.assertNumQueries(1):
            refrescar_duenos(duenos, todos=True, hoy=HOY)
        with self.assertNumQueries(0):
            refrescar_duenos([], hoy=HOY)


# ---------------------------------------------------------------------------
# Señales: el contador se mantiene solo
# ---------------------------------------------------------------------------

class SenalesTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        Fabrica.vet = crear_usuario("vet_pb18s", "veterinario")
        cls.auxiliar = crear_usuario("aux_pb18s", "auxiliar")
        cls.ana = Dueno.objects.create(nombre_completo="Ana Ruiz", telefono="3001800011", direccion="Calle 1")
        cls.toby = Mascota.objects.create(id_dueno=cls.ana, nombre="Toby", especie="perro")
        cls.luis = Dueno.objects.create(nombre_completo="Luis Mora", telefono="3001800012", direccion="Calle 2")
        cls.rex = Mascota.objects.create(id_dueno=cls.luis, nombre="Rex", especie="perro")

    def setUp(self):
        self.hoy = timezone.localdate()

    def visitas(self, dueno):
        dueno.refresh_from_db()
        return dueno.numero_visitas

    def test_atender_una_consulta_suma_la_visita(self):
        cita = Fabrica.consulta(self.toby, self.hoy, "programada")
        with self.captureOnCommitCallbacks(execute=True):
            cita.estado = "atendida"
            cita.save()
        self.assertEqual(self.visitas(self.ana), 1)

    def test_cancelar_una_consulta_atendida_la_resta(self):
        with self.captureOnCommitCallbacks(execute=True):
            cita = Fabrica.consulta(self.toby, self.hoy, "atendida")
        self.assertEqual(self.visitas(self.ana), 1)
        cita = Cita.objects.get(pk=cita.pk)
        with self.captureOnCommitCallbacks(execute=True):
            cita.estado = "cancelada"
            cita.save()
        self.assertEqual(self.visitas(self.ana), 0)

    def test_crear_o_reprogramar_una_cita_programada_no_recalcula(self):
        with self.captureOnCommitCallbacks() as avisos:
            cita = Fabrica.consulta(self.toby, self.hoy + timedelta(days=3), "programada")
            cita.fecha = self.hoy + timedelta(days=4)
            cita.save()
            Fabrica.peluqueria(self.toby, momento(self.hoy + timedelta(days=5), 10), "Programada")
        self.assertEqual(avisos, [])

    def test_peluqueria_realizada_y_borrada(self):
        with self.captureOnCommitCallbacks(execute=True):
            pelu = Fabrica.peluqueria(self.toby, momento(self.hoy, 0, 1), "Realizada")
        self.assertEqual(self.visitas(self.ana), 1)
        with self.captureOnCommitCallbacks(execute=True):
            CitaPeluqueria.objects.get(pk=pelu.pk).delete()
        self.assertEqual(self.visitas(self.ana), 0)

    def test_cambiar_la_mascota_recalcula_a_los_dos_duenos(self):
        with self.captureOnCommitCallbacks(execute=True):
            cita = Fabrica.consulta(self.toby, self.hoy, "atendida")
        cita = Cita.objects.get(pk=cita.pk)
        with self.captureOnCommitCallbacks(execute=True):
            cita.mascota = self.rex
            cita.save()
        self.assertEqual((self.visitas(self.ana), self.visitas(self.luis)), (0, 1))

    def test_cuatro_visitas_lo_vuelven_recurrente(self):
        with self.captureOnCommitCallbacks(execute=True):
            for dias in range(3):
                Fabrica.consulta(self.toby, self.hoy - timedelta(days=dias))
        self.ana.refresh_from_db()
        self.assertEqual((self.ana.numero_visitas, self.ana.es_recurrente, self.ana.nivel_recurrencia.clave),
                         (3, False, "ocasional"))
        with self.captureOnCommitCallbacks(execute=True):
            Fabrica.consulta(self.toby, self.hoy - timedelta(days=3))
        self.ana.refresh_from_db()
        self.assertEqual((self.ana.numero_visitas, self.ana.es_recurrente, self.ana.nivel_recurrencia.clave),
                         (4, True, "frecuente"))

    def test_varias_citas_en_una_transaccion_recalculan_una_vez(self):
        with self.captureOnCommitCallbacks(execute=False) as avisos:
            for dias in range(3):
                Fabrica.consulta(self.toby, self.hoy - timedelta(days=dias))
        with self.assertNumQueries(3):   # cargar a los dueños + contar + guardar
            for aviso in avisos:
                aviso()
        self.assertEqual(self.visitas(self.ana), 3)

    def test_borrar_la_mascota_recalcula_al_dueno(self):
        mia = Mascota.objects.create(id_dueno=self.ana, nombre="Mía", especie="gato")
        with self.captureOnCommitCallbacks(execute=True):
            Fabrica.consulta(self.toby, self.hoy)
            Fabrica.consulta(mia, self.hoy)
        self.assertEqual(self.visitas(self.ana), 2)
        with self.captureOnCommitCallbacks(execute=True):
            mia.delete()
        self.assertEqual(self.visitas(self.ana), 1)

    def test_las_senales_no_vinculan_peluquerias_sin_mascota(self):
        with self.captureOnCommitCallbacks(execute=True):
            pelu = Fabrica.peluqueria(None, momento(self.hoy, 0, 1), "Realizada", nombre="Toby")
        pelu.refresh_from_db()
        self.assertIsNone(pelu.mascota_id)
        self.assertEqual(self.visitas(self.ana), 0)

    # --- Facturación ---------------------------------------------------------

    def _factura_con_dos_consultas(self):
        self.client.force_login(self.auxiliar)
        citas = [Fabrica.consulta(self.toby, self.hoy, "programada") for _ in range(2)]
        factura = servicios.crear_borrador(self.ana, self.auxiliar)[0]
        for cita in citas:
            self.client.post(reverse("facturacion:factura_agregar", args=[factura.pk]),
                             {"tipo": "consulta", "cita": cita.pk, "precio": "50.000"})
        self.assertEqual(factura.items.count(), 2)
        return factura

    def test_cobrar_la_factura_suma_las_visitas(self):
        factura = self._factura_con_dos_consultas()
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("facturacion:factura_cobrar", args=[factura.pk]), {"medio_pago": "EFECTIVO"})
        self.assertEqual(self.visitas(self.ana), 2)

    def test_anular_la_factura_no_resta_las_visitas(self):
        factura = self._factura_con_dos_consultas()
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("facturacion:factura_cobrar", args=[factura.pk]), {"medio_pago": "EFECTIVO"})
        factura.refresh_from_db()
        with self.captureOnCommitCallbacks(execute=True):
            servicios.anular(factura, motivo="Error de digitación", usuario=self.auxiliar)
        self.assertEqual(self.visitas(self.ana), 2)


# ---------------------------------------------------------------------------
# Peluquerías antiguas sin mascota y comando recalcular_visitas
# ---------------------------------------------------------------------------

class VincularTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        Fabrica.vet = crear_usuario("vet_pb18v", "veterinario")
        cls.ana = Dueno.objects.create(nombre_completo="Ana Ruiz", telefono="3001800021", direccion="Calle 1")
        cls.luis = Dueno.objects.create(nombre_completo="Luis Mora", telefono="3001800022", direccion="Calle 2")
        cls.pepin = Mascota.objects.create(id_dueno=cls.ana, nombre="Pepín", especie="perro", raza="Poodle")
        # Dos «Max»: solo la raza los distingue
        cls.max_ana = Mascota.objects.create(id_dueno=cls.ana, nombre="Max", especie="perro", raza="Pug")
        cls.max_luis = Mascota.objects.create(id_dueno=cls.luis, nombre="Max", especie="perro", raza="Beagle")
        # Dos «Kira» de la misma raza: imposible saber de quién es
        Mascota.objects.create(id_dueno=cls.ana, nombre="Kira", especie="gato", raza="Criollo")
        Mascota.objects.create(id_dueno=cls.luis, nombre="Kira", especie="gato", raza="Criollo")

    def antigua(self, nombre, raza, estado="Realizada", creada=date(2026, 10, 20)):
        cita = Fabrica.peluqueria(None, momento(timezone.localdate() - timedelta(days=40), 10), estado,
                                  nombre=nombre, raza=raza)
        CitaPeluqueria.objects.filter(pk=cita.pk).update(creado_en=momento(creada, 9))
        return cita

    def test_vincula_por_nombre_y_raza(self):
        pepin = self.antigua("  pepin ", "POODLE")        # sin tildes ni mayúsculas
        max_luis = self.antigua("Max", "beagle")          # la raza decide entre los dos Max
        sin_raza = self.antigua("Pepín", "")              # sin raza: basta el nombre si es uno solo

        vinculadas, sin_resolver, huerfanas = vincular_peluquerias_sin_mascota()

        self.assertEqual({c.pk: m.pk for c, m in vinculadas},
                         {pepin.pk: self.pepin.pk, max_luis.pk: self.max_luis.pk, sin_raza.pk: self.pepin.pk})
        self.assertEqual((sin_resolver, huerfanas), ([], []))
        self.assertEqual(CitaPeluqueria.objects.get(pk=max_luis.pk).mascota_id, self.max_luis.pk)

    def test_deja_igual_las_dudosas(self):
        ambigua = self.antigua("Kira", "Criollo")      # dos candidatas
        sin_raza = self.antigua("Max", "")             # dos Max y la cita no dice la raza
        otra_raza = self.antigua("Pepín", "Labrador")  # raza que no corresponde
        desconocida = self.antigua("Firulais", "Criollo")

        vinculadas, sin_resolver, _ = vincular_peluquerias_sin_mascota()

        self.assertEqual(vinculadas, [])
        self.assertEqual({c.pk for c in sin_resolver}, {ambigua.pk, sin_raza.pk, otra_raza.pk, desconocida.pk})
        self.assertFalse(CitaPeluqueria.objects.filter(mascota__isnull=False).exists())

    def test_no_toca_las_que_perdieron_la_mascota_despues_del_corte(self):
        huerfana = self.antigua("Pepín", "Poodle", creada=recurrencia.VINCULO_MASCOTA_DESDE)
        vinculadas, sin_resolver, huerfanas = vincular_peluquerias_sin_mascota()
        self.assertEqual((vinculadas, sin_resolver), ([], []))
        self.assertEqual([c.pk for c in huerfanas], [huerfana.pk])
        self.assertIsNone(CitaPeluqueria.objects.get(pk=huerfana.pk).mascota_id)

    def correr(self, *args):
        salida = StringIO()
        call_command("recalcular_visitas", *args, stdout=salida)
        return salida.getvalue()

    def test_comando_vincula_y_recalcula(self):
        self.antigua("Pepín", "Poodle")
        Fabrica.consulta(self.max_luis, timezone.localdate() - timedelta(days=2))

        salida = self.correr()

        self.assertIn("Peluquerías antiguas sin mascota vinculadas: 1", salida)
        self.assertIn("Dueños actualizados: 2", salida)
        self.assertIn("Listo. Nuevo: 2, Ocasional: 0, Frecuente: 0, VIP: 0", salida)
        self.ana.refresh_from_db()
        self.luis.refresh_from_db()
        self.assertEqual((self.ana.numero_visitas, self.luis.numero_visitas), (1, 1))
        # Se puede volver a correr: ya no queda nada por hacer.
        self.assertIn("Dueños actualizados: 0", self.correr())

    def test_simular_no_guarda_nada(self):
        cita = self.antigua("Pepín", "Poodle")
        Dueno.objects.filter(pk=self.luis.pk).update(numero_visitas=9, es_recurrente=True)   # atrasado

        salida = self.correr("--simular")

        self.assertIn("Peluquerías antiguas sin mascota se vincularían: 1", salida)
        self.assertIn("Dueños cambiarían: 2", salida)
        self.assertIn("Simulación: no se guardó nada", salida)
        self.assertIsNone(CitaPeluqueria.objects.get(pk=cita.pk).mascota_id)
        self.assertEqual(Dueno.objects.get(pk=self.ana.pk).numero_visitas, 0)
        self.assertEqual(Dueno.objects.get(pk=self.luis.pk).numero_visitas, 9)

    def test_sin_vincular(self):
        cita = self.antigua("Pepín", "Poodle")
        salida = self.correr("--sin-vincular")
        self.assertNotIn("Peluquerías antiguas", salida)
        self.assertIsNone(CitaPeluqueria.objects.get(pk=cita.pk).mascota_id)

    def test_comando_avisa_las_dudosas_y_las_huerfanas(self):
        self.antigua("Kira", "Criollo")
        self.antigua("Pepín", "Poodle", creada=date(2026, 11, 2))
        salida = self.correr("--simular")
        self.assertIn("Sin resolver (ninguna o varias mascotas con ese nombre y raza), quedan igual: 1", salida)
        self.assertIn("Sin mascota porque se borró la mascota, no se tocan: 1", salida)


# ---------------------------------------------------------------------------
# Pantallas
# ---------------------------------------------------------------------------

class PantallasTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        Fabrica.vet = crear_usuario("vet_pb18p", "veterinario")
        cls.admin = crear_usuario("admin_pb18p", "administrador")
        cls.auxiliar = crear_usuario("aux_pb18p", "auxiliar")
        cls.groomer = crear_usuario("groomer_pb18p", "groomer")
        hoy = timezone.localdate()
        cls.vip = Dueno.objects.create(nombre_completo="Valeria Ibáñez", telefono="3001800031", direccion="Calle 1")
        cls.nuevo = Dueno.objects.create(nombre_completo="Nicolás Vega", telefono="3001800032", direccion="Calle 2")
        luna = Mascota.objects.create(id_dueno=cls.vip, nombre="Luna", especie="perro")
        for dias in range(8):
            Fabrica.consulta(luna, hoy - timedelta(days=dias))
        # Lo guardado no está al día (como si nunca se hubiera corrido el comando)
        # y el «nuevo» tiene un valor viejo que ya no corresponde.
        Dueno.objects.filter(pk=cls.nuevo.pk).update(numero_visitas=5, es_recurrente=True)

    def setUp(self):
        self.client.force_login(self.admin)

    def test_lista_muestra_niveles_y_corrige_lo_guardado(self):
        respuesta = self.client.get(reverse("lista_duenos"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'pp-nivel pp-nivel--vip')
        self.assertContains(respuesta, 'pp-nivel pp-nivel--nuevo')
        totales = {f["nivel"].clave: f["total"] for f in respuesta.context["leyenda"]}
        self.assertEqual(totales, {"nuevo": 1, "ocasional": 0, "frecuente": 0, "vip": 1})
        self.assertEqual(Dueno.objects.get(pk=self.vip.pk).numero_visitas, 8)
        nuevo = Dueno.objects.get(pk=self.nuevo.pk)
        self.assertEqual((nuevo.numero_visitas, nuevo.es_recurrente), (0, False))

    def test_lista_filtra_por_nivel(self):
        respuesta = self.client.get(reverse("lista_duenos"), {"nivel": "vip"})
        self.assertEqual([d.pk for d in respuesta.context["duenos"]], [self.vip.pk])
        self.assertEqual(respuesta.context["nivel_activo"].clave, "vip")
        # Un nivel que no existe muestra a todos
        respuesta = self.client.get(reverse("lista_duenos"), {"nivel": "platino"})
        self.assertEqual(len(respuesta.context["duenos"]), 2)
        self.assertIsNone(respuesta.context["nivel_activo"])

    def test_busqueda_en_tiempo_real_trae_el_nivel(self):
        respuesta = self.client.get(reverse("buscar_directorio"), {"q": "Valeria"},
                                    HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        dueno = respuesta.json()["duenos"][0]
        self.assertEqual(dueno["numero_visitas"], 8)
        self.assertEqual(dueno["nivel"]["clave"], "vip")
        self.assertEqual(dueno["nivel"]["color"], "dorado")

    def test_busqueda_normal_muestra_la_insignia(self):
        respuesta = self.client.get(reverse("buscar_directorio"), {"q": "Nicolás"})
        self.assertContains(respuesta, 'pp-nivel pp-nivel--nuevo')

    def test_ficha_del_dueno_muestra_sus_visitas(self):
        respuesta = self.client.get(reverse("editar_dueno", args=[self.vip.pk]))
        self.assertContains(respuesta, "8 visitas en los últimos 12 meses")
        self.assertContains(respuesta, 'pp-nivel pp-nivel--vip')

    def test_nueva_factura_muestra_la_insignia(self):
        self.client.force_login(self.auxiliar)
        respuesta = self.client.get(reverse("facturacion:factura_nueva"), {"q": "Valeria"})
        self.assertContains(respuesta, 'pp-nivel pp-nivel--vip')

    def test_groomer_no_ve_el_directorio(self):
        self.client.force_login(self.groomer)
        self.assertEqual(self.client.get(reverse("lista_duenos")).status_code, 403)
