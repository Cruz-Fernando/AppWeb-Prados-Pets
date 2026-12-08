"""
Avatares animados de mascotas para el perfil en la barra lateral.

Cada vez que una persona inicia sesión se elige una mascota distinta a la de su
inicio de sesión anterior y se conserva durante toda esa sesión.
"""

import random
from typing import NamedTuple

CLAVE_SESION_AVATAR = "avatar_mascota"
COOKIE_ULTIMO_AVATAR = "pp_ultimo_avatar"


class AvatarMascota(NamedTuple):
    clave: str
    nombre: str
    fondo: str


AVATARES_MASCOTAS = (
    AvatarMascota("perro", "Perrito", "linear-gradient(145deg, #FDE68A, #F59E0B)"),
    AvatarMascota("gato", "Gatito", "linear-gradient(145deg, #FBCFE8, #EC4899)"),
    AvatarMascota("ave", "Lorito", "linear-gradient(145deg, #BAE6FD, #0EA5E9)"),
    AvatarMascota("conejo", "Conejito", "linear-gradient(145deg, #DDD6FE, #8B5CF6)"),
    AvatarMascota("hamster", "Hámster", "linear-gradient(145deg, #FED7AA, #F97316)"),
    AvatarMascota("tortuga", "Tortuguita", "linear-gradient(145deg, #BBF7D0, #10B981)"),
)

AVATAR_POR_CLAVE = {a.clave: a for a in AVATARES_MASCOTAS}


def elegir_avatar_nuevo(anterior=None):
    """Elige un avatar al azar garantizando que sea distinto al anterior."""
    opciones = [a.clave for a in AVATARES_MASCOTAS if a.clave != anterior]
    return random.choice(opciones or [AVATARES_MASCOTAS[0].clave])


def obtener_avatar(clave):
    return AVATAR_POR_CLAVE.get(clave) or AVATARES_MASCOTAS[0]
