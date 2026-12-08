from django.db import migrations


def habilitar_guia_en_roles_peluqueria(apps, schema_editor):
    Rol = apps.get_model("usuarios", "Rol")
    for rol in Rol.objects.all():
        modulos = list(rol.modulos or [])
        if "peluqueria" in modulos and "guia_peluqueria" not in modulos:
            modulos.append("guia_peluqueria")
            rol.modulos = modulos
            rol.save(update_fields=["modulos"])


class Migration(migrations.Migration):

    dependencies = [
        ("usuarios", "0007_usuario_clave_cifrada"),
    ]

    operations = [
        migrations.RunPython(habilitar_guia_en_roles_peluqueria, migrations.RunPython.noop),
    ]
