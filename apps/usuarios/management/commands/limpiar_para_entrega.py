"""
Deja la base vacía para entregar la app a una clínica: borra TODOS los datos
(dueños, mascotas, citas, historias clínicas, facturas, caja, inventario,
usuarios, roles, sesiones...) y crea solo el rol «administrador» con un
usuario administrador.

No toca la estructura: las tablas, las migraciones aplicadas
(django_migrations) y los tipos de contenido y permisos de Django se quedan.
Borra todas las demás tablas de public, también las sobrantes que no son de
ningún modelo, y reinicia los contadores de id (el primer dueño vuelve a ser
el 1). Todo va en una sola transacción: si algo falla, no se borra nada.

    python manage.py limpiar_para_entrega                 # solo muestra qué borraría
    python manage.py limpiar_para_entrega --confirmar     # borra (pide confirmación y contraseña)

La contraseña no va en el código (el repositorio se comparte): se pide por
teclado sin mostrarla o se toma de la variable de entorno
ENTREGA_ADMIN_PASSWORD. Haz una copia de seguridad antes de correrlo.
"""

import getpass
import os

from django.apps import apps
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction

from apps.usuarios.models import Rol, Usuario

# Tablas que se conservan: no son datos de la clínica sino de Django.
TABLAS_CONSERVADAS = frozenset({"django_migrations", "django_content_type", "auth_permission"})

USUARIO_POR_DEFECTO = "OmarPradosPets"
ROL_ADMINISTRADOR = "administrador"
DESCRIPCION_ADMINISTRADOR = "Acceso total al sistema, incluida la gestión de usuarios y roles."
FRASE_CONFIRMACION = "BORRAR TODO"
VARIABLE_PASSWORD = "ENTREGA_ADMIN_PASSWORD"


def tablas_a_vaciar(connection):
    """Tablas de public que se vacían, en orden alfabético."""
    with connection.cursor() as cursor:
        tablas = connection.introspection.table_names(cursor)
    return sorted(t for t in tablas if t not in TABLAS_CONSERVADAS)


def tablas_de_modelos():
    """Tablas que pertenecen a algún modelo instalado (incluidas las intermedias de ManyToMany)."""
    return {m._meta.db_table for m in apps.get_models(include_auto_created=True)}


def contar_filas(connection, tablas):
    q = connection.ops.quote_name
    conteo = {}
    with connection.cursor() as cursor:
        for tabla in tablas:
            cursor.execute(f"SELECT COUNT(*) FROM {q(tabla)}")
            conteo[tabla] = cursor.fetchone()[0]
    return conteo


def vaciar(connection, tablas):
    """TRUNCATE de todas juntas: rápido, respeta las llaves foráneas y reinicia los id."""
    q = connection.ops.quote_name
    with connection.cursor() as cursor:
        # Si la transacción ya escribió algo (por ejemplo, en las pruebas), sus
        # revisiones de llaves foráneas diferidas impiden el TRUNCATE: se hacen ya.
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cursor.execute(f"TRUNCATE TABLE {', '.join(q(t) for t in tablas)} RESTART IDENTITY CASCADE")


def crear_administrador(username, password, nombre_completo, using):
    rol = Rol.objects.using(using).create(nombre_rol=ROL_ADMINISTRADOR, descripcion=DESCRIPCION_ADMINISTRADOR)
    usuario = Usuario(username=username, nombre_completo=nombre_completo, id_rol=rol,
                      is_superuser=True, estado="activo")
    usuario.set_password(password)
    usuario.save(using=using)
    return usuario


class Command(BaseCommand):
    help = "Borra todos los datos y deja solo el rol administrador con un usuario (entrega a la clínica)."

    def add_arguments(self, parser):
        parser.add_argument("--confirmar", action="store_true",
                            help="Borra de verdad. Sin esto solo muestra lo que se borraría.")
        parser.add_argument("--usuario", default=USUARIO_POR_DEFECTO,
                            help=f"Nombre de usuario del administrador (por defecto {USUARIO_POR_DEFECTO}).")
        parser.add_argument("--nombre", default="Administrador",
                            help="Nombre completo que se muestra en la app.")
        parser.add_argument("--no-input", action="store_true", dest="sin_preguntas",
                            help=f"No pregunta nada: la contraseña sale de {VARIABLE_PASSWORD}.")
        parser.add_argument("--database", default="default")

    def handle(self, *args, confirmar=False, usuario=USUARIO_POR_DEFECTO, nombre="Administrador",
               sin_preguntas=False, database="default", **opciones):
        connection = connections[database]
        if connection.vendor != "postgresql":
            raise CommandError("Este comando es solo para PostgreSQL.")

        tablas = tablas_a_vaciar(connection)
        conteo = contar_filas(connection, tablas)
        self._mostrar(connection, tablas, conteo)

        if not confirmar:
            self.stdout.write(self.style.WARNING(
                "\nSimulación: no se borró nada. Para borrar, vuelve a correrlo con --confirmar."))
            return

        password = self._pedir_password(usuario, sin_preguntas)
        if not sin_preguntas:
            respuesta = input(f'\nSe borrarán TODOS los datos de «{connection.settings_dict["NAME"]}» en '
                              f'{connection.settings_dict["HOST"] or "localhost"}. '
                              f'Escribe {FRASE_CONFIRMACION} para seguir: ')
            if respuesta.strip() != FRASE_CONFIRMACION:
                raise CommandError("Cancelado: no se borró nada.")

        with transaction.atomic(using=database):
            vaciar(connection, tablas)
            admin = crear_administrador(usuario, password, nombre, database)
            sobrante = {t: n for t, n in contar_filas(connection, tablas).items() if n}
            esperado = {Rol._meta.db_table: 1, Usuario._meta.db_table: 1}
            if sobrante != esperado:
                raise CommandError(f"La verificación falló, se deshizo todo: {sobrante}")

        self.stdout.write(self.style.SUCCESS(
            f"\nListo: {sum(conteo.values())} filas borradas de {len(tablas)} tablas. "
            f"Queda el rol «{ROL_ADMINISTRADOR}» con el usuario «{admin.username}»."))
        self.stdout.write("Reinicia la app para vaciar la caché de los reportes. Los archivos "
                          "subidos (carpeta media/) no se tocan: bórralos aparte si hace falta.")

    def _mostrar(self, connection, tablas, conteo):
        servidor = connection.settings_dict["HOST"] or "localhost"
        self.stdout.write(f'Base: «{connection.settings_dict["NAME"]}» en {servidor}')
        self.stdout.write(f"Se vaciarían {len(tablas)} tablas ({sum(conteo.values())} filas):")
        for tabla in tablas:
            if conteo[tabla]:
                self.stdout.write(f"  · {tabla}: {conteo[tabla]}")
        vacias = sum(1 for t in tablas if not conteo[t])
        if vacias:
            self.stdout.write(f"  (y {vacias} tablas que ya están vacías)")
        ajenas = sorted(set(tablas) - tablas_de_modelos())
        if ajenas:
            self.stdout.write(self.style.WARNING(
                "Tablas sobrantes que no son de ningún modelo (también se vacían): " + ", ".join(ajenas)))
        self.stdout.write("Se conservan: " + ", ".join(sorted(TABLAS_CONSERVADAS)))

    def _pedir_password(self, username, sin_preguntas):
        password = os.environ.get(VARIABLE_PASSWORD, "")
        if not password:
            if sin_preguntas:
                raise CommandError(f"Con --no-input la contraseña debe venir en {VARIABLE_PASSWORD}.")
            password = getpass.getpass(f"Contraseña para {username}: ")
            if password != getpass.getpass("Repítela: "):
                raise CommandError("Las contraseñas no coinciden: no se borró nada.")
        if not password:
            raise CommandError("La contraseña no puede quedar vacía.")
        try:
            validate_password(password, Usuario(username=username))
        except ValidationError as error:
            # No se bloquea (la contraseña la eligió el dueño), pero se avisa.
            self.stdout.write(self.style.WARNING("Aviso sobre la contraseña: " + " ".join(error.messages)))
        return password
