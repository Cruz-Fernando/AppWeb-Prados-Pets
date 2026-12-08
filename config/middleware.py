"""
Middleware de seguridad de AppWeb Prados Pets.

LoginRequeridoMiddleware cumple dos funciones:
1. Obliga a iniciar sesión para acceder a CUALQUIER ruta del sitio (salvo login,
   estáticos, admin y la confirmación firmada de peluquería).
2. Vence la sesión tras 1 hora de inactividad (settings.SESSION_INACTIVITY_SECONDS):
   si pasó ese tiempo sin actividad real, cierra la sesión y envía al login con
   un aviso claro (o responde 401 JSON en peticiones AJAX/fetch).
"""

import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import redirect_to_login
from django.http import JsonResponse
from django.shortcuts import resolve_url

SESION_ULTIMA_ACTIVIDAD = "_ultima_actividad"
# Refresca el sello en la sesión como máximo una vez por minuto para no
# escribir en Supabase en cada petición individual.
INTERVALO_REFRESCO_SEG = 60


def _es_peticion_ajax(request):
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return True
    if "application/json" in request.headers.get("Accept", ""):
        return True
    # Los navegadores marcan las navegaciones normales como "navigate";
    # un fetch() llega como "cors"/"same-origin".
    return request.headers.get("Sec-Fetch-Mode", "navigate") in ("cors", "same-origin")


class LoginRequeridoMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        ruta = request.path_info
        login_url = resolve_url(settings.LOGIN_URL)

        if request.user.is_authenticated:
            limite = getattr(settings, "SESSION_INACTIVITY_SECONDS", 3600)
            ahora = time.time()
            ultima = request.session.get(SESION_ULTIMA_ACTIVIDAD)

            if ultima is not None and (ahora - float(ultima)) >= limite:
                logout(request)
                if _es_peticion_ajax(request):
                    return JsonResponse(
                        {
                            "error": "Tu sesión venció tras 1 hora de inactividad. Inicia sesión de nuevo.",
                            "login": login_url,
                        },
                        status=401,
                    )
                messages.info(
                    request,
                    "Tu sesión venció tras 1 hora de inactividad. Inicia sesión nuevamente.",
                )
                if ruta == login_url:
                    return self.get_response(request)
                return redirect_to_login(request.get_full_path(), login_url)

            # Evita que una consulta en segundo plano de la campana extienda una sesión inactiva.
            if not ruta.startswith("/notificaciones/"):
                if ultima is None or (ahora - float(ultima)) >= INTERVALO_REFRESCO_SEG:
                    request.session[SESION_ULTIMA_ACTIVIDAD] = ahora
                    request.session.set_expiry(limite)

            return self.get_response(request)

        rutas_libres = (
            login_url,
            "/admin/",  # el admin de Django gestiona su propio login
            "/" + settings.STATIC_URL.lstrip("/"),
            # PDF que recibe el dueño por WhatsApp. La vista valida la firma del
            # enlace, así que sin un enlace válido no se ve ninguna cita.
            "/peluqueria/confirmacion/",
        )
        if ruta.startswith(rutas_libres):
            return self.get_response(request)

        if _es_peticion_ajax(request):
            return JsonResponse(
                {"error": "Sesión expirada. Inicia sesión de nuevo.", "login": login_url},
                status=401,
            )

        return redirect_to_login(request.get_full_path(), login_url)
