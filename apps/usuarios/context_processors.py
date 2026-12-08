from django.conf import settings

from .avatares import (
    CLAVE_SESION_AVATAR,
    COOKIE_ULTIMO_AVATAR,
    elegir_avatar_nuevo,
    obtener_avatar,
)


def sesion_y_avatar(request):
    """Expone el avatar animado de la sesión y el tiempo límite de inactividad."""
    datos = {
        "sesion_inactividad_segundos": getattr(settings, "SESSION_INACTIVITY_SECONDS", 3600),
        "avatar_mascota": None,
    }
    if getattr(request, "user", None) and request.user.is_authenticated:
        clave = request.session.get(CLAVE_SESION_AVATAR)
        if not clave:
            clave = elegir_avatar_nuevo(request.COOKIES.get(COOKIE_ULTIMO_AVATAR))
            request.session[CLAVE_SESION_AVATAR] = clave
        datos["avatar_mascota"] = obtener_avatar(clave)
    return datos
