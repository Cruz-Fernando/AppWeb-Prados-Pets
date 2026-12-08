"""Pruebas de los 20 avatares de perro, 20 de gato y asignación automática por especie."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.directorio.avatares_mascotas import (
    AVATARES_GATO,
    AVATARES_PERRO,
    CLAVES_GATO,
    CLAVES_PERRO,
    avatar_svg,
)
from apps.directorio.models import Dueno, Mascota
from apps.usuarios.models import Rol


class AvataresMascotasTests(TestCase):
    def setUp(self):
        Usuario = get_user_model()
        rol_vet, _ = Rol.objects.get_or_create(nombre_rol="veterinario")
        self.vet = Usuario.objects.create_user(
            username="vet_avatares",
            password="Clave#12345",
            nombre_completo="Dra. Avatares",
            id_rol=rol_vet,
        )
        self.dueno = Dueno.objects.create(
            nombre_completo="Laura Ríos",
            telefono="3009876543",
            direccion="Av 1 # 2-3",
        )

    def test_existen_20_avatares_distintos_para_perro_y_20_para_gato(self):
        self.assertEqual(len(AVATARES_PERRO), 20)
        self.assertEqual(len(AVATARES_GATO), 20)
        self.assertEqual(len(set(CLAVES_PERRO)), 20)
        self.assertEqual(len(set(CLAVES_GATO)), 20)

        svgs_perro = {avatar_svg(c, "perro") for c in CLAVES_PERRO}
        svgs_gato = {avatar_svg(c, "gato") for c in CLAVES_GATO}
        self.assertEqual(len(svgs_perro), 20)
        self.assertEqual(len(svgs_gato), 20)

    def test_asigna_avatar_segun_especie_y_cambia_si_cambia_especie(self):
        perro = Mascota.objects.create(id_dueno=self.dueno, nombre="Max", especie="perro")
        gato = Mascota.objects.create(id_dueno=self.dueno, nombre="Mishi", especie="gato")
        ave = Mascota.objects.create(id_dueno=self.dueno, nombre="Piolín", especie="ave")

        self.assertIn(perro.avatar, CLAVES_PERRO)
        self.assertIn(gato.avatar, CLAVES_GATO)
        self.assertEqual(ave.avatar, "ave")
        self.assertTrue(perro.avatar_url.startswith("data:image/svg+xml;base64,"))
        self.assertTrue(gato.avatar_url.startswith("data:image/svg+xml;base64,"))

        # Si cambia la especie, el avatar se reasigna automáticamente a la nueva especie
        perro.especie = "gato"
        perro.save()
        self.assertIn(perro.avatar, CLAVES_GATO)

    def test_buscar_y_historia_clinica_muestran_avatar_de_mascota(self):
        perro = Mascota.objects.create(id_dueno=self.dueno, nombre="Thor", especie="perro")
        self.client.force_login(self.vet)

        r_ajax = self.client.get(
            reverse("buscar_directorio"),
            {"q": "Thor"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(r_ajax.status_code, 200)
        self.assertEqual(r_ajax.json()["mascotas"][0]["avatar_url"], perro.avatar_url)

        r_hist = self.client.get(reverse("clinico:historial_clinico", args=[perro.id_mascota]))
        self.assertEqual(r_hist.status_code, 200)
        self.assertContains(r_hist, perro.avatar_url)
