from django.db import migrations

from apps.usuarios.modulos import modulos_por_defecto_para


ROLES_INICIALES = (
    ("veterinario", "Atiende consultas médicas, historia clínica y hospitalización."),
    ("groomer", "Presta el servicio de baño y peluquería."),
)


def asegurar_roles(apps, schema_editor):
    Rol = apps.get_model("usuarios", "Rol")
    for nombre, descripcion in ROLES_INICIALES:
        if not Rol.objects.filter(nombre_rol__iexact=nombre).exists():
            Rol.objects.create(
                nombre_rol=nombre,
                descripcion=descripcion,
                modulos=modulos_por_defecto_para(nombre),
            )


class Migration(migrations.Migration):

    dependencies = [
        ("usuarios", "0005_rol_modulos"),
    ]

    operations = [
        migrations.RunPython(asegurar_roles, migrations.RunPython.noop),
    ]
