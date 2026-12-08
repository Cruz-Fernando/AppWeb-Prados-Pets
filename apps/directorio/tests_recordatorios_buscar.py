"""Pruebas de añadir y quitar recordatorios periódicos desde Directorio › Buscar."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.clinico.models import RecordatorioMascota
from apps.clinico.recordatorios import calcular_recordatorios
from apps.directorio.models import Dueno, Mascota
from apps.usuarios.models import Rol


class RecordatoriosMascotaBuscarTests(TestCase):
    def setUp(self):
        Usuario = get_user_model()
        rol_vet, _ = Rol.objects.get_or_create(nombre_rol="veterinario")
        self.vet = Usuario.objects.create_user(
            username="vet_rec_buscar",
            password="Clave#12345",
            nombre_completo="Dra. Recordatorio",
            id_rol=rol_vet,
        )
        self.client.force_login(self.vet)
        self.dueno = Dueno.objects.create(
            nombre_completo="Natalia Gómez",
            telefono="3013537942",
            direccion="Calle 10 # 5-20",
        )
        self.mascota = Mascota.objects.create(
            id_dueno=self.dueno,
            nombre="SKYE",
            especie="perro",
            raza="Husky",
        )

    def test_buscar_muestra_botones_y_permite_anadir_y_quitar_recordatorios(self):
        hoy = timezone.localdate()
        url_add = reverse("agregar_recordatorio_mascota", args=[self.mascota.id_mascota])
        url_del = reverse("quitar_recordatorios_mascota", args=[self.mascota.id_mascota])

        # Buscar muestra los dos botones para la mascota
        r_html = self.client.get(reverse("buscar_directorio"), {"q": "sk"})
        self.assertEqual(r_html.status_code, 200)
        self.assertContains(r_html, "Añadir recordatorio")
        self.assertContains(r_html, "Quitar recordatorios")
        self.assertContains(r_html, "Cada día")
        self.assertContains(r_html, "Cada 7 días")
        self.assertContains(r_html, "Cada 15 días")
        self.assertContains(r_html, "Cada mes")

        # Añadir recordatorio (Cada 7 días)
        resp_add = self.client.post(
            url_add,
            {
                "periodicidad_dias": "7",
                "fecha_inicio": hoy.isoformat(),
                "observacion": "Aplicar gotas óticas y revisar oído derecho",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp_add.status_code, 200)
        self.assertTrue(resp_add.json()["ok"])
        rec = RecordatorioMascota.objects.get(mascota=self.mascota)
        self.assertEqual(rec.periodicidad_dias, 7)
        self.assertEqual(rec.fecha_inicio, hoy)
        self.assertEqual(rec.observacion, "Aplicar gotas óticas y revisar oído derecho")

        # Aparece en la búsqueda AJAX y en el motor de recordatorios de hoy
        r_ajax = self.client.get(
            reverse("buscar_directorio"),
            {"q": "sk"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        datos_mascota = r_ajax.json()["mascotas"][0]
        self.assertEqual(len(datos_mascota["recordatorios"]), 1)
        self.assertEqual(datos_mascota["recordatorios"][0]["periodicidad_texto"], "Cada 7 días")

        calculados = calcular_recordatorios(hoy)
        self.assertEqual(len(calculados["personalizados"]), 1)
        self.assertEqual(calculados["personalizados"][0]["observacion"], rec.observacion)
        self.assertTrue(calculados["personalizados"][0]["pendiente"])

        # Se puede marcar como avisado desde Clínico › Recordatorios
        r_aviso = self.client.post(
            reverse("clinico:recordatorio_avisado"),
            {
                "tipo_recordatorio": "personalizado",
                "cita_id": str(rec.pk),
                "fecha": hoy.isoformat(),
            },
        )
        self.assertEqual(r_aviso.status_code, 302)
        self.assertFalse(calcular_recordatorios(hoy)["personalizados"][0]["pendiente"])

        # Añadir un segundo recordatorio (Cada mes) y luego quitar uno y después todos
        self.client.post(
            url_add,
            {
                "periodicidad_dias": "30",
                "fecha_inicio": (hoy + timedelta(days=2)).isoformat(),
                "observacion": "Desparasitación mensual",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(RecordatorioMascota.objects.filter(mascota=self.mascota, activo=True).count(), 2)

        # Quitar uno específico
        r_del_uno = self.client.post(
            url_del,
            {"recordatorio_id": str(rec.pk)},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(r_del_uno.status_code, 200)
        self.assertEqual(RecordatorioMascota.objects.filter(mascota=self.mascota, activo=True).count(), 1)

        # Quitar todos los restantes
        r_del_todos = self.client.post(url_del, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(r_del_todos.status_code, 200)
        self.assertEqual(RecordatorioMascota.objects.filter(mascota=self.mascota, activo=True).count(), 0)
        self.assertEqual(len(calcular_recordatorios(hoy)["personalizados"]), 0)

    def test_valida_periodicidad_y_observacion_obligatoria(self):
        url_add = reverse("agregar_recordatorio_mascota", args=[self.mascota.id_mascota])
        r_bad_p = self.client.post(
            url_add,
            {"periodicidad_dias": "99", "observacion": "Algo"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(r_bad_p.status_code, 400)

        r_bad_o = self.client.post(
            url_add,
            {"periodicidad_dias": "1", "observacion": "   "},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(r_bad_o.status_code, 400)
        self.assertEqual(RecordatorioMascota.objects.count(), 0)
