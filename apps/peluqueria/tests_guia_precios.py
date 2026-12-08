"""Pruebas de la guía visual de precios y razas de peluquería y orden del menú lateral."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.peluqueria.models import GuiaPrecioPeluqueria
from apps.usuarios.models import Rol


class GuiaPreciosPeluqueriaTests(TestCase):
    def setUp(self):
        Usuario = get_user_model()
        rol_admin, _ = Rol.objects.get_or_create(nombre_rol="administrador")
        rol_groomer, _ = Rol.objects.get_or_create(nombre_rol="groomer")
        rol_vet, _ = Rol.objects.get_or_create(nombre_rol="veterinario")

        self.admin = Usuario.objects.create_user(
            username="admin_gp", password="Clave#12345", nombre_completo="Omar", id_rol=rol_admin
        )
        self.groomer = Usuario.objects.create_user(
            username="groomer_gp", password="Clave#12345", nombre_completo="Sofía", id_rol=rol_groomer
        )
        self.vet = Usuario.objects.create_user(
            username="vet_gp", password="Clave#12345", nombre_completo="Dr. Vet", id_rol=rol_vet
        )

    def test_guia_precargada_visible_para_admin_y_groomer_no_para_vet(self):
        self.assertGreaterEqual(GuiaPrecioPeluqueria.objects.count(), 10)

        self.client.force_login(self.admin)
        r = self.client.get(reverse("peluqueria:guia_precios"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Guía visual de precios y razas")
        self.assertContains(r, "Añadir raza / tarifa")

        # El menú lateral coloca la guía justo debajo de Agendar peluquería
        html = r.content.decode()
        self.assertLess(html.index('id="nav-peluqueria"'), html.index('id="nav-guia-peluqueria"'))

        self.client.force_login(self.groomer)
        r_g = self.client.get(reverse("peluqueria:guia_precios"))
        self.assertEqual(r_g.status_code, 200)
        self.assertNotContains(r_g, "Añadir raza / tarifa")

        self.client.force_login(self.vet)
        self.assertEqual(self.client.get(reverse("peluqueria:guia_precios")).status_code, 403)

    def test_solo_administrador_puede_crear_editar_y_eliminar_tarifas_guia(self):
        self.client.force_login(self.groomer)
        r_forb = self.client.post(
            reverse("peluqueria:guia_precios_guardar"),
            {"categoria": "PEQUENO", "raza": "Caniche Toy", "precio_bano": "35000"},
        )
        self.assertEqual(r_forb.status_code, 403)

        self.client.force_login(self.admin)
        r_new = self.client.post(
            reverse("peluqueria:guia_precios_guardar"),
            {
                "categoria": "PEQUENO",
                "raza": "Caniche Toy",
                "avatar": "perro_05",
                "precio_bano": "35000",
                "precio_despuntado": "45000",
                "precio_completo": "55000",
                "duracion_min": "75",
                "notas_pelaje": "Rizos suaves",
            },
        )
        self.assertRedirects(r_new, reverse("peluqueria:guia_precios"))
        creada = GuiaPrecioPeluqueria.objects.get(raza="Caniche Toy")
        self.assertEqual(creada.precio_completo, 55000)
        self.assertEqual(creada.comision_completo, 22000)

        r_del = self.client.post(reverse("peluqueria:guia_precios_eliminar", args=[creada.pk]))
        self.assertRedirects(r_del, reverse("peluqueria:guia_precios"))
        self.assertFalse(GuiaPrecioPeluqueria.objects.filter(pk=creada.pk).exists())
