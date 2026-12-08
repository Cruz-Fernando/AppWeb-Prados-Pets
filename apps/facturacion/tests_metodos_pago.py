"""
Pruebas de métodos de pago estandarizados (Transferencia, Nequi, Efectivo) en:
- Facturación, Caja y Gastos
- Recibos PDF de cliente y veterinaria (Facturación y Peluquería)
- Compras/reposiciones y ventas en mostrador de Inventario
- Análisis de métodos de pago más recibidos en Reportes (cálculo, IA, HTML y PDF)
"""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.directorio.models import Dueno, Mascota
from apps.inventario.models import MovimientoInventario, Producto
from apps.peluqueria import confirmacion
from apps.peluqueria.models import CitaPeluqueria
from apps.reportes import analista, calculos
from apps.reportes.periodos import DIA, Periodo
from apps.usuarios.models import Rol

from . import servicios
from .models import Factura, MovimientoCaja

Usuario = get_user_model()


def _usuario(username, nombre_rol):
    rol, _ = Rol.objects.get_or_create(nombre_rol=nombre_rol)
    return Usuario.objects.create_user(
        username=username,
        password="Clave#12345",
        nombre_completo=username.title(),
        id_rol=rol,
    )


class MetodosPagoIntegracionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = _usuario("admin_pagos", "administrador")
        cls.groomer = _usuario("groomer_pagos", "groomer")
        cls.dueno = Dueno.objects.create(
            nombre_completo="Laura Gómez",
            telefono="3101234567",
            direccion="Av. Prados 10",
        )
        cls.mascota = Mascota.objects.create(
            id_dueno=cls.dueno,
            nombre="Toby",
            especie="perro",
            raza="Poodle",
            tamano="pequeno",
        )

    def setUp(self):
        self.client.force_login(self.admin)
        self.producto = Producto.objects.create(
            codigo="PAGO-001",
            nombre="Collar Antipulgas",
            precio_compra=Decimal("18000"),
            precio_venta=Decimal("30000"),
            stock_actual=15,
            stock_minimo=2,
        )

    def test_solo_permite_transferencia_nequi_y_efectivo(self):
        claves = [c for c, _ in Factura.MEDIOS_PAGO]
        self.assertEqual(claves, ["TRANSFERENCIA", "NEQUI", "EFECTIVO"])
        self.assertEqual([c for c, _ in CitaPeluqueria.MEDIOS_PAGO], claves)
        self.assertEqual([c for c, _ in MovimientoInventario.MEDIOS_PAGO], claves)

        factura, _ = servicios.crear_borrador(self.dueno, self.admin)
        servicios.agregar_producto(factura, self.producto.pk, 1)
        with self.assertRaises(servicios.FacturaError):
            servicios.cobrar(factura, medio_pago="DAVIPLATA", usuario=self.admin)
        with self.assertRaises(servicios.FacturaError):
            servicios.cobrar(factura, medio_pago="TARJETA", usuario=self.admin)

    def test_factura_guarda_metodo_en_caja_inventario_y_recibos_cliente_y_veterinaria(self):
        factura, _ = servicios.crear_borrador(self.dueno, self.admin)
        servicios.agregar_producto(factura, self.producto.pk, 2)
        servicios.cobrar(factura, medio_pago="NEQUI", usuario=self.admin)

        mov_caja = factura.movimientos_caja.get()
        self.assertEqual(mov_caja.medio_pago, "NEQUI")

        mov_inv = factura.items.get().movimiento
        self.assertEqual(mov_inv.medio_pago, "NEQUI")

        # Detalle muestra ambos botones de recibo (cliente y veterinaria)
        resp_det = self.client.get(reverse("facturacion:factura_detalle", args=[factura.pk]))
        self.assertContains(resp_det, "?copia=cliente")
        self.assertContains(resp_det, "?copia=veterinaria")
        self.assertContains(resp_det, "Nequi")

        # Recibo cliente y recibo veterinaria generan PDF válido con método de pago y etiqueta de copia
        resp_cli = self.client.get(
            reverse("facturacion:factura_pdf", args=[factura.pk]) + "?copia=cliente"
        )
        self.assertEqual(resp_cli.status_code, 200)
        self.assertEqual(resp_cli["Content-Type"], "application/pdf")

        resp_vet = self.client.get(
            reverse("facturacion:factura_pdf", args=[factura.pk]) + "?copia=veterinaria"
        )
        self.assertEqual(resp_vet.status_code, 200)
        self.assertEqual(resp_vet["Content-Type"], "application/pdf")

        # Verificar HTML renderizado en ambos recibos
        capturado = {}

        def _fake_pdf(_request, template, contexto, _nombre, **_kwargs):
            from django.template.loader import render_to_string
            from django.http import HttpResponse
            html = render_to_string(template, contexto)
            capturado[contexto.get("copia_etiqueta")] = html
            return HttpResponse(html)

        with patch("apps.facturacion.views_facturas.render_pdf", side_effect=_fake_pdf):
            self.client.get(reverse("facturacion:factura_pdf", args=[factura.pk]) + "?copia=cliente")
            self.client.get(reverse("facturacion:factura_pdf", args=[factura.pk]) + "?copia=veterinaria")

        self.assertIn("Nequi", capturado["Copia cliente"])
        self.assertIn("Copia cliente", capturado["Copia cliente"])
        self.assertIn("Nequi", capturado["Copia veterinaria"])
        self.assertIn("Copia veterinaria", capturado["Copia veterinaria"])

    def test_gasto_en_caja_registra_y_muestra_metodo_de_pago(self):
        hoy = timezone.localdate().isoformat()
        resp = self.client.post(
            reverse("facturacion:gasto"),
            {
                "categoria": "COMPRAS",
                "monto": "85000",
                "medio_pago": "TRANSFERENCIA",
                "fecha": hoy,
                "descripcion": "Compra de guantes y gasas",
            },
        )
        self.assertEqual(resp.status_code, 302)
        gasto = MovimientoCaja.objects.get(descripcion="Compra de guantes y gasas")
        self.assertEqual(gasto.medio_pago, "TRANSFERENCIA")

        resp_caja = self.client.get(reverse("facturacion:caja"))
        self.assertContains(resp_caja, "Transferencia")

    def test_peluqueria_guarda_metodo_pago_y_lo_incluye_en_recibos_cliente_y_veterinaria(self):
        manana = (timezone.localtime() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        resp = self.client.post(
            reverse("peluqueria:guardar_cita"),
            {
                "mascota_id": self.mascota.pk,
                "servicio": "BANO",
                "condicion_pelaje": "Normal",
                "groomer_id": self.groomer.pk,
                "fecha_hora": manana.strftime("%Y-%m-%dT%H:%M"),
                "duracion_min": "60",
                "precio": "45000",
                "medio_pago": "TRANSFERENCIA",
                "observaciones": "Sin perfume fuerte",
            },
        )
        self.assertEqual(resp.status_code, 302)
        cita = CitaPeluqueria.objects.latest("pk")
        self.assertEqual(cita.medio_pago, "TRANSFERENCIA")

        # Mensaje de WhatsApp incluye el método de pago
        msg = confirmacion.mensaje_whatsapp(cita, "https://ejemplo.test/pdf", "$45.000 COP")
        self.assertIn("Transferencia", msg)

        # Ambos PDFs (veterinaria y cliente) renderizan correctamente y muestran Transferencia
        htmls = {}

        def _fake_pdf(_request, template, contexto, _nombre, **_kwargs):
            from django.template.loader import render_to_string
            from django.http import HttpResponse
            html = render_to_string(template, contexto)
            htmls[template] = html
            return HttpResponse(html)

        with patch("apps.peluqueria.views.render_pdf", side_effect=_fake_pdf):
            self.client.get(reverse("peluqueria:comprobante_pdf", args=[cita.pk]))
            token = confirmacion.token_para(cita)
            self.client.get(reverse("peluqueria:confirmacion_cliente", args=[token]))

        self.assertIn("Transferencia", htmls["peluqueria/pdf_cita.html"])
        self.assertIn("Transferencia", htmls["peluqueria/pdf_cliente.html"])

    def test_inventario_compra_y_venta_mostrador_guardan_metodo_pago_y_salen_en_kardex(self):
        resp_rep = self.client.post(
            reverse("inventario:reposicion"),
            {
                "producto": self.producto.pk,
                "cantidad": 5,
                "nuevo_precio_compra": "19000",
                "medio_pago": "TRANSFERENCIA",
                "observacion": "Compra proveedor",
            },
        )
        self.assertEqual(resp_rep.status_code, 302)
        entrada = MovimientoInventario.objects.filter(tipo="ENTRADA_COMPRA").latest("pk")
        self.assertEqual(entrada.medio_pago, "TRANSFERENCIA")

        resp_sal = self.client.post(
            reverse("inventario:salida") + f"?producto={self.producto.pk}",
            {
                "producto": self.producto.pk,
                "cantidad": 2,
                "motivo": "VENTA",
                "medio_pago": "NEQUI",
                "observacion": "Cliente mostrador",
            },
        )
        self.assertEqual(resp_sal.status_code, 302)
        salida = MovimientoInventario.objects.filter(tipo="SALIDA_VENTA").latest("pk")
        self.assertEqual(salida.medio_pago, "NEQUI")

        resp_kardex = self.client.get(reverse("inventario:kardex"))
        self.assertContains(resp_kardex, "Transferencia")
        self.assertContains(resp_kardex, "Nequi")

    def test_reportes_identifica_metodo_pago_mas_recibido_en_calculos_ia_html_y_pdf(self):
        # 3 cobros: 2 por Nequi ($120.000), 1 por Efectivo ($30.000), 1 por Transferencia ($60.000)
        for medio, cant in [("NEQUI", 2), ("NEQUI", 2), ("TRANSFERENCIA", 2), ("EFECTIVO", 1)]:
            f, _ = servicios.crear_borrador(self.dueno, self.admin)
            servicios.agregar_producto(f, self.producto.pk, cant)
            servicios.cobrar(f, medio_pago=medio, usuario=self.admin)

        periodo = Periodo.de(DIA, timezone.localdate())
        cifras = calculos.calcular(periodo)
        self.assertEqual(cifras["medio_pago_top"]["clave"], "NEQUI")
        self.assertEqual(cifras["medio_pago_top"]["monto"], Decimal("120000.00"))
        self.assertEqual(cifras["medio_pago_top"]["cantidad"], 2)
        self.assertEqual([m["clave"] for m in cifras["medios_pago"]], ["NEQUI", "TRANSFERENCIA", "EFECTIVO"])

        # El analista destaca el método más recibido
        serie = calculos.serie(periodo)
        res = analista.analizar(cifras, serie, {"ingresos": None, "atenciones": None}, periodo=periodo)
        resumen_txt = " ".join(res["resumen"])
        self.assertIn("Nequi", resumen_txt)

        # Vista HTML del reporte
        resp_html = self.client.get(reverse("reportes:semanal") + "?periodo=dia")
        self.assertEqual(resp_html.status_code, 200)
        self.assertContains(resp_html, "Métodos de pago más recibidos")
        self.assertContains(resp_html, "Más recibido")
        self.assertContains(resp_html, "Nequi")
        self.assertContains(resp_html, "Transferencia")
        self.assertContains(resp_html, "Efectivo")

        # Vista PDF del reporte
        resp_pdf = self.client.get(reverse("reportes:semanal_pdf") + "?periodo=dia")
        self.assertEqual(resp_pdf.status_code, 200)
        self.assertEqual(resp_pdf["Content-Type"], "application/pdf")
