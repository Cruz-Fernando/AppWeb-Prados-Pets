"""
Reportes por día, semana y mes (PB-20 / RF14).

Lo del reporte semanal (semanas, analista, pronóstico, cálculos de una
semana) ya está en tests.py; aquí van los periodos nuevos: el día (desglose
por hora) y el mes (semana a semana y comisiones semanales por groomer).
"""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.agendamiento.models import Cita
from apps.directorio.models import Dueno, Mascota
from apps.facturacion.models import Factura, ItemFactura, MovimientoCaja
from apps.peluqueria.models import CitaPeluqueria
from apps.usuarios.models import Rol

from . import calculos, periodos, reporte
from .periodos import DIA, MES, SEMANA, Periodo

Usuario = get_user_model()

# Noviembre de 2026 empieza en domingo; el 5 es jueves.
JUEVES = date(2026, 11, 5)
NOVIEMBRE = Periodo.de(MES, JUEVES)


def usuario(nombre, rol):
    return Usuario.objects.create_user(
        username=nombre, password="Clave#12345", nombre_completo=nombre.title(),
        id_rol=Rol.objects.get_or_create(nombre_rol=rol)[0],
    )


def momento(dia, hora, minuto=0):
    """Datetime con la zona de la clínica (America/Bogota)."""
    return timezone.make_aware(datetime.combine(dia, time(hora, minuto)))


# ---------------------------------------------------------------------------
# Periodos (sin base de datos)
# ---------------------------------------------------------------------------

class PeriodoTests(SimpleTestCase):

    def test_dia(self):
        p = Periodo.de(DIA, JUEVES)
        self.assertEqual((p.desde, p.hasta, p.dias), (JUEVES, JUEVES, [JUEVES]))

    def test_semana_de_domingo_a_sabado(self):
        p = Periodo.de(SEMANA, date(2026, 11, 11))   # miércoles
        self.assertEqual((p.desde, p.hasta), (date(2026, 11, 8), date(2026, 11, 14)))
        self.assertEqual(p.sabado, date(2026, 11, 14))
        self.assertEqual(len(p.dias), 7)

    def test_mes_completo_incluso_en_bisiesto(self):
        self.assertEqual((NOVIEMBRE.desde, NOVIEMBRE.hasta), (date(2026, 11, 1), date(2026, 11, 30)))
        self.assertEqual(Periodo.de(MES, date(2028, 2, 10)).hasta, date(2028, 2, 29))
        self.assertEqual(Periodo.de(MES, date(2027, 2, 10)).hasta, date(2027, 2, 28))
        self.assertIsNone(NOVIEMBRE.sabado)

    def test_tipo_desconocido(self):
        with self.assertRaises(ValueError):
            Periodo.de("anio", JUEVES)

    def test_anterior_y_siguiente_cruzan_de_mes_y_de_anio(self):
        self.assertEqual(Periodo.de(DIA, date(2027, 1, 1)).anterior(), Periodo.de(DIA, date(2026, 12, 31)))
        self.assertEqual(Periodo.de(MES, date(2027, 1, 20)).anterior(), Periodo.de(MES, date(2026, 12, 1)))
        self.assertEqual(Periodo.de(MES, date(2026, 12, 5)).siguiente(), Periodo.de(MES, date(2027, 1, 1)))
        siguiente = Periodo.de(SEMANA, date(2026, 11, 28)).siguiente()
        self.assertEqual((siguiente.desde, siguiente.hasta), (date(2026, 11, 29), date(2026, 12, 5)))

    def test_que_se_puede_pedir(self):
        miercoles = date(2026, 11, 25)
        self.assertTrue(Periodo.de(DIA, miercoles).es_valido(miercoles))
        self.assertFalse(Periodo.de(DIA, miercoles + timedelta(days=1)).es_valido(miercoles))
        # La semana en curso no se publica antes de su sábado
        self.assertFalse(Periodo.de(SEMANA, miercoles).es_valido(miercoles))
        self.assertTrue(Periodo.de(SEMANA, date(2026, 11, 21)).es_valido(miercoles))
        self.assertTrue(Periodo.de(SEMANA, date(2026, 11, 28)).es_valido(date(2026, 11, 28)))
        # El mes en curso sí (parcial), el siguiente no
        self.assertTrue(NOVIEMBRE.es_valido(miercoles))
        self.assertFalse(Periodo.de(MES, date(2026, 12, 1)).es_valido(miercoles))

    def test_en_curso(self):
        miercoles = date(2026, 11, 25)
        self.assertTrue(NOVIEMBRE.en_curso(miercoles))
        self.assertFalse(Periodo.de(MES, date(2026, 10, 1)).en_curso(miercoles))

    def test_ultimo_valido(self):
        miercoles = date(2026, 11, 25)
        self.assertEqual(periodos.ultimo_valido(DIA, miercoles), Periodo.de(DIA, miercoles))
        self.assertEqual(periodos.ultimo_valido(MES, miercoles), NOVIEMBRE)
        self.assertEqual(periodos.ultimo_valido(SEMANA, miercoles).hasta, date(2026, 11, 21))

    def test_etiquetas(self):
        self.assertEqual(Periodo.de(DIA, date(2026, 11, 26)).etiqueta, "jueves 26 de noviembre")
        self.assertEqual(Periodo.de(SEMANA, date(2026, 11, 26)).etiqueta, "semana del 22 al 28 de noviembre")
        self.assertEqual(Periodo.de(SEMANA, date(2026, 12, 1)).etiqueta,
                         "semana del 29 de noviembre al 5 de diciembre")
        self.assertEqual(NOVIEMBRE.etiqueta, "noviembre de 2026")

    def test_etiqueta_corta_clave_y_archivo(self):
        dia, semana = Periodo.de(DIA, date(2026, 11, 26)), Periodo.de(SEMANA, date(2026, 11, 26))
        self.assertEqual((dia.corto, semana.corto, NOVIEMBRE.corto), ("26/11", "28/11", "nov"))
        self.assertEqual(NOVIEMBRE.clave, "mes:2026-11-01")
        self.assertEqual(dia.nombre_archivo, "reporte-diario-2026-11-26")
        self.assertEqual(semana.nombre_archivo, "reporte-semanal-2026-11-28")
        self.assertEqual(NOVIEMBRE.nombre_archivo, "reporte-mensual-2026-11")

    def test_textos_completos_para_los_tres_tipos(self):
        claves = set(periodos.TEXTOS[SEMANA])
        for tipo in periodos.TIPOS:
            self.assertEqual(set(periodos.TEXTOS[tipo]), claves, tipo)
            self.assertIn(tipo, periodos.TENDENCIA)

    def test_semanas_del_mes_recortadas_suman_el_mes(self):
        for fecha in (date(2026, 8, 1), date(2026, 10, 1), date(2026, 11, 1), date(2028, 2, 1)):
            mes = Periodo.de(MES, fecha)
            lista = mes.semanas()
            dias = sum((s["hasta"] - s["desde"]).days + 1 for s in lista)
            self.assertEqual(dias, len(mes.dias), fecha)
            self.assertEqual(lista[0]["desde"], mes.desde)
            self.assertEqual(lista[-1]["hasta"], mes.hasta)
            for s in lista:
                self.assertEqual(s["sabado"].weekday(), 5)

    def test_semanas_parciales_y_sus_etiquetas(self):
        octubre = Periodo.de(MES, date(2026, 10, 1)).semanas()   # 1 de octubre: jueves
        self.assertEqual(len(octubre), 5)
        self.assertEqual((octubre[0]["etiqueta"], octubre[0]["parcial"]), ("1–3 oct", True))
        self.assertEqual((octubre[-1]["etiqueta"], octubre[-1]["parcial"]), ("25–31 oct", False))

        noviembre = NOVIEMBRE.semanas()                          # 30 de noviembre: lunes
        self.assertEqual((noviembre[-1]["etiqueta"], noviembre[-1]["sabado"]), ("29–30 nov", date(2026, 12, 5)))
        self.assertFalse(noviembre[0]["parcial"])

        agosto = Periodo.de(MES, date(2026, 8, 1)).semanas()     # 1 de agosto: sábado
        self.assertEqual((agosto[0]["etiqueta"], agosto[0]["parcial"]), ("1 ago", True))

    def test_como_periodo(self):
        self.assertIs(periodos.como_periodo(NOVIEMBRE), NOVIEMBRE)
        self.assertEqual(periodos.como_periodo(date(2026, 11, 14)), Periodo.de(SEMANA, date(2026, 11, 14)))
        with self.assertRaises(TypeError):
            periodos.como_periodo("2026-11-14")


# ---------------------------------------------------------------------------
# Cálculos del día y del mes contra la base
# ---------------------------------------------------------------------------

class CalculosPeriodoTests(TestCase):
    """Noviembre de 2026 armado a mano, con movimientos en los bordes del día y del mes."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = usuario("admin_pb20", "administrador")
        vet = usuario("vet_pb20", "veterinario")
        cls.groomer = usuario("groomer_pb20", "groomer")
        dueno = Dueno.objects.create(nombre_completo="Ana Pérez", telefono="3002000001", direccion="Cúcuta")
        toby = Mascota.objects.create(id_dueno=dueno, nombre="Toby", especie="perro")

        Cita.objects.create(mascota=toby, veterinario=vet, fecha=JUEVES, hora_inicio=time(9), estado="atendida")
        Cita.objects.create(mascota=toby, veterinario=vet, fecha=JUEVES + timedelta(days=1), hora_inicio=time(9),
                            estado="programada")                                   # agenda del día siguiente

        def pelu(cuando, precio, estado="Realizada"):
            CitaPeluqueria.objects.create(mascota=toby, nombre_mascota="Toby", raza="Criollo", fecha_hora=cuando,
                                          precio=precio, groomer=cls.groomer, estado=estado)

        pelu(momento(JUEVES, 10), 50000)                       # semana 1: comisión 20.000
        pelu(momento(date(2026, 11, 20), 15), 30000)           # semana 3: comisión 12.000
        pelu(momento(date(2026, 11, 30), 9), 80000, "Programada")   # no ganada todavía

        numero = iter(range(1, 100))

        def factura(cuando, total):
            f = Factura.objects.create(numero=next(numero), dueno=dueno, estado=Factura.PAGADA, fecha=cuando,
                                       subtotal=Decimal(total), total=Decimal(total),
                                       creada_por=cls.admin, usuario=cls.admin)
            ItemFactura.objects.create(factura=f, tipo=ItemFactura.PRODUCTO, descripcion="Shampoo",
                                       precio_unitario=Decimal(total))

        factura(momento(JUEVES, 6, 30), 10000)        # antes de las 7 a. m. → primera hora
        factura(momento(JUEVES, 12), 20000)
        factura(momento(JUEVES, 21), 30000)           # después de las 7 p. m. → última hora
        factura(momento(date(2026, 11, 20), 11), 40000)
        factura(momento(date(2026, 11, 30), 23, 30), 50000)    # último minuto del mes: cuenta
        factura(momento(date(2026, 10, 31), 23, 30), 1000)     # octubre: no
        factura(momento(date(2026, 12, 1), 0, 30), 2000)       # diciembre: no

        MovimientoCaja.objects.create(tipo=MovimientoCaja.INGRESO, categoria="FACTURA", monto=Decimal("60000"),
                                      fecha=JUEVES, descripcion="Cobros del jueves")
        MovimientoCaja.objects.create(tipo=MovimientoCaja.EGRESO, categoria="ARRIENDO", monto=Decimal("25000"),
                                      fecha=date(2026, 11, 20), descripcion="Arriendo")

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ahora = momento(date(2026, 12, 2), 12)
        cls.dia = calculos.calcular(Periodo.de(DIA, JUEVES), ahora=ahora)
        cls.mes = calculos.calcular(NOVIEMBRE, ahora=ahora)

    # --- Día ---------------------------------------------------------------

    def test_dia_desglosado_por_hora(self):
        horas = [t["hora"] for t in self.dia["desglose"]]
        self.assertEqual(horas, list(range(7, 20)))
        self.assertEqual(self.dia["ingresos"], Decimal("60000"))
        self.assertEqual(self.dia["facturas"], 3)

    def test_lo_de_fuera_del_horario_va_a_la_primera_o_ultima_hora(self):
        por_hora = {t["hora"]: t["ingresos"] for t in self.dia["desglose"]}
        self.assertEqual(por_hora[7], Decimal("10000"))
        self.assertEqual(por_hora[12], Decimal("20000"))
        self.assertEqual(por_hora[19], Decimal("30000"))
        self.assertEqual(sum(por_hora.values()), self.dia["ingresos"])

    def test_dia_atenciones_y_agenda_siguiente(self):
        d = self.dia
        self.assertEqual((d["consultas"], d["peluquerias"], d["atenciones"]), (1, 1, 2))
        self.assertEqual(d["agenda_siguiente"], 1)

    def test_en_el_dia_no_hay_dia_con_mas_ni_mapa_ni_extras_del_mes(self):
        d = self.dia
        self.assertEqual(d["dias"], [])
        self.assertIsNone(d["dia_mas_ingresos"])
        self.assertIsNone(d["dia_mas_atenciones"])
        self.assertEqual(d["mapa_calor"], [])
        self.assertEqual(d["semanas_del_mes"], [])
        self.assertIsNone(d["comisiones_semanales"])

    # --- Mes ---------------------------------------------------------------

    def test_mes_solo_cuenta_lo_del_mes(self):
        self.assertEqual(self.mes["ingresos"], Decimal("150000"))
        self.assertEqual(self.mes["facturas"], 5)
        self.assertEqual(len(self.mes["desglose"]), 30)

    def test_semana_a_semana_suma_el_mes(self):
        semanas = self.mes["semanas_del_mes"]
        self.assertEqual(len(semanas), 5)
        self.assertEqual([s["ingresos"] for s in semanas],
                         [Decimal("60000"), 0, Decimal("40000"), 0, Decimal("50000")])
        self.assertEqual(sum(s["ingresos"] for s in semanas), self.mes["ingresos"])
        self.assertEqual(sum(s["atenciones"] for s in semanas), self.mes["atenciones"])

    def test_caja_por_semana(self):
        semanas = self.mes["semanas_del_mes"]
        self.assertEqual((semanas[0]["caja_ingresos"], semanas[0]["balance"]), (Decimal("60000"), Decimal("60000")))
        self.assertEqual((semanas[2]["caja_salidas"], semanas[2]["balance"]), (Decimal("25000"), Decimal("-25000")))
        self.assertEqual(self.mes["caja"]["balance"], Decimal("35000"))

    def test_comisiones_semanales_por_groomer(self):
        comisiones = self.mes["comisiones_semanales"]
        self.assertEqual(comisiones["totales"], [Decimal("20000"), 0, Decimal("12000"), 0, 0])
        self.assertEqual(comisiones["total"], Decimal("32000"))
        fila, = comisiones["filas"]
        self.assertEqual(fila["nombre"], self.groomer.nombre_completo)
        self.assertEqual(fila["servicios"], 2)
        self.assertEqual([s["comision"] for s in self.mes["semanas_del_mes"]], comisiones["totales"])

    def test_atenciones_por_dia_de_la_semana(self):
        por_dia = self.mes["por_dia_semana"]
        self.assertEqual([d["corto"] for d in por_dia], ["Dom", "Lun", "Mar", "Mié", "Jue", "Vie", "Sáb"])
        self.assertEqual({d["nombre"]: d["atenciones"] for d in por_dia if d["atenciones"]},
                         {"jueves": 2, "viernes": 1})
        self.assertEqual(len(self.mes["mapa_calor"]), 7)

    def test_por_cerrar_cuenta_lo_que_paso_sin_cerrarse(self):
        # La consulta programada del viernes 6 y la peluquería del 30 ya pasaron (ahora = 2 de diciembre)
        self.assertEqual(self.mes["por_cerrar"], 2)

    def test_semana_con_periodo_o_con_sabado_da_lo_mismo(self):
        sabado = date(2026, 11, 7)
        ahora = momento(date(2026, 12, 2), 12)
        con_fecha = calculos.calcular(sabado, ahora=ahora)
        con_periodo = calculos.calcular(Periodo.de(SEMANA, sabado), ahora=ahora)
        self.assertEqual(con_fecha["ingresos"], con_periodo["ingresos"])
        self.assertEqual(con_fecha["ingresos"], Decimal("60000"))

    # --- Tendencia -----------------------------------------------------------

    def test_serie_mensual_de_seis_meses(self):
        serie = calculos.serie(NOVIEMBRE)
        self.assertEqual([s["corto"] for s in serie], ["jun", "jul", "ago", "sep", "oct", "nov"])
        self.assertEqual([s["ingresos"] for s in serie[-2:]], [Decimal("1000"), Decimal("150000")])
        self.assertEqual(serie[-1]["atenciones"], self.mes["atenciones"])

    def test_serie_diaria_de_catorce_dias(self):
        serie = calculos.serie(Periodo.de(DIA, JUEVES))
        self.assertEqual(len(serie), 14)
        self.assertEqual((serie[0]["desde"], serie[-1]["desde"]), (date(2026, 10, 23), JUEVES))
        self.assertEqual((serie[-1]["ingresos"], serie[-1]["atenciones"]), (Decimal("60000"), 2))

    def test_reporte_del_dia_con_textos_del_dia(self):
        r = reporte.generar(Periodo.de(DIA, JUEVES), ahora=momento(date(2026, 12, 2), 12), usar_cache=False)
        self.assertTrue(r["analisis"]["resumen"][0].startswith("El jueves 5 de noviembre se cobraron $60.000"))
        self.assertEqual(len(r["serie"]), 14)
        self.assertIsNone(r["recordatorios_pendientes"])   # solo en el reporte más reciente


# ---------------------------------------------------------------------------
# Pantalla y PDF con ?periodo=
# ---------------------------------------------------------------------------

class VistasPeriodoTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.admin = usuario("admin_pb20v", "administrador")
        cls.otros = [usuario(f"{rol}_pb20v", rol) for rol in ("veterinario", "auxiliar", "groomer", "domiciliario")]

    def setUp(self):
        cache.clear()
        self.hoy = timezone.localdate()
        self.client.force_login(self.admin)

    def pedir(self, **params):
        return self.client.get(reverse("reportes:semanal"), params)

    def test_hoy(self):
        r = self.pedir(periodo="dia", fecha=self.hoy.isoformat())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["periodo"], Periodo.de(DIA, self.hoy))
        self.assertTrue(r.context["en_curso"])
        self.assertIsNone(r.context["siguiente"])          # mañana todavía no se puede ver
        self.assertContains(r, "Reporte diario")
        self.assertContains(r, "Parcial")

    def test_fecha_futura_muestra_el_mas_reciente(self):
        manana = (self.hoy + timedelta(days=1)).isoformat()
        self.assertEqual(self.pedir(periodo="dia", fecha=manana).context["periodo"], Periodo.de(DIA, self.hoy))
        en_un_mes = (self.hoy + timedelta(days=40)).isoformat()
        self.assertEqual(self.pedir(periodo="mes", fecha=en_un_mes).context["periodo"], Periodo.de(MES, self.hoy))
        self.assertEqual(self.pedir(periodo="semana", fecha=(self.hoy + timedelta(days=7)).isoformat())
                         .context["periodo"], periodos.ultimo_valido(SEMANA, self.hoy))

    def test_mes_pasado_navega_al_siguiente(self):
        r = self.pedir(periodo="mes", fecha="2026-10-15")
        self.assertEqual(r.context["periodo"], Periodo.de(MES, date(2026, 10, 1)))
        self.assertEqual(r.context["anterior"], Periodo.de(MES, date(2026, 9, 1)))
        self.assertEqual(r.context["siguiente"], Periodo.de(MES, date(2026, 11, 1)))
        self.assertFalse(r.context["en_curso"])
        self.assertContains(r, "Reporte mensual")
        self.assertContains(r, "octubre de 2026")

    def test_sin_fecha_o_con_basura(self):
        self.assertEqual(self.pedir(periodo="mes").context["periodo"], Periodo.de(MES, self.hoy))
        self.assertEqual(self.pedir(periodo="dia", fecha="ayer").context["periodo"], Periodo.de(DIA, self.hoy))
        # Un tipo que no existe muestra la semana, como antes de PB-20
        self.assertEqual(self.pedir(periodo="anio").context["periodo"], periodos.ultimo_valido(SEMANA, self.hoy))
        self.assertEqual(self.pedir().context["periodo"].tipo, SEMANA)

    def test_pestanas_marcan_la_activa(self):
        r = self.pedir(periodo="mes", fecha="2026-10-15")
        self.assertEqual([(p["tipo"], p["activa"]) for p in r.context["pestanas"]],
                         [("dia", False), ("semana", False), ("mes", True)])
        # Al cambiar de pestaña se queda en el último día del periodo que ya pasó
        self.assertEqual(r.context["referencia"], date(2026, 10, 31))
        self.assertContains(r, "?periodo=dia&amp;fecha=2026-10-31")

    def test_pdf_del_dia_y_del_mes(self):
        casos = {("dia", self.hoy.isoformat()): f"reporte-diario-{self.hoy.isoformat()}",
                 ("mes", "2026-10-15"): "reporte-mensual-2026-10"}
        for (tipo, fecha), archivo in casos.items():
            r = self.client.get(reverse("reportes:semanal_pdf"), {"periodo": tipo, "fecha": fecha})
            self.assertEqual(r.status_code, 200, tipo)
            # Si xhtml2pdf falla, render_pdf devuelve el HTML con 200: hay que mirar el contenido.
            self.assertEqual(r["Content-Type"], "application/pdf", tipo)
            self.assertTrue(r.content.startswith(b"%PDF"), tipo)
            self.assertIn(archivo, r["Content-Disposition"])

    def test_solo_el_administrador_ve_el_dia_y_el_mes(self):
        for otro in self.otros:
            self.client.force_login(otro)
            for nombre in ("reportes:semanal", "reportes:semanal_pdf"):
                for tipo in ("dia", "mes"):
                    r = self.client.get(reverse(nombre), {"periodo": tipo})
                    self.assertEqual(r.status_code, 403, f"{otro.username} {nombre} {tipo}")

    def test_sin_sesion_va_al_login(self):
        self.client.logout()
        r = self.pedir(periodo="mes")
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("usuarios:login"), r["Location"])
