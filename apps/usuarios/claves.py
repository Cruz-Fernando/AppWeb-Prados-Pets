"""
Cifrado simétrico autenticado (stdlib) para que el administrador principal (Omar)
pueda consultar las contraseñas de las cuentas del personal.

Django sigue autenticando exclusivamente con el hash estándar en Usuario.password;
esto solo cifra una copia reversible en Usuario.clave_cifrada usando una clave
derivada de settings.SECRET_KEY (PBKDF2-HMAC-SHA256 + flujo SHA-256 + HMAC-SHA256).
"""

import base64
import hashlib
import hmac
import secrets

from django.conf import settings

PREFIJO = "v1:"
LONGITUD_NONCE = 16
LONGITUD_MAC = 32


def _derivar_claves(nonce):
    maestra = (settings.SECRET_KEY or "").encode("utf-8")
    material = hashlib.pbkdf2_hmac("sha256", maestra, b"pradospets-claves:" + nonce, 10000, dklen=64)
    return material[:32], material[32:]


def _flujo(clave_enc, nonce, longitud):
    salida = bytearray()
    bloque = 0
    while len(salida) < longitud:
        salida.extend(
            hashlib.sha256(clave_enc + nonce + bloque.to_bytes(4, "big")).digest()
        )
        bloque += 1
    return bytes(salida[:longitud])


def cifrar_clave(texto_plano):
    if not texto_plano:
        return ""
    datos = texto_plano.encode("utf-8")
    nonce = secrets.token_bytes(LONGITUD_NONCE)
    clave_enc, clave_mac = _derivar_claves(nonce)
    mascara = _flujo(clave_enc, nonce, len(datos))
    cifrado = bytes(a ^ b for a, b in zip(datos, mascara))
    mac = hmac.new(clave_mac, nonce + cifrado, hashlib.sha256).digest()
    token = base64.urlsafe_b64encode(nonce + mac + cifrado).decode("ascii")
    return PREFIJO + token


def descifrar_clave(token):
    if not token or not str(token).startswith(PREFIJO):
        return ""
    try:
        crudo = base64.urlsafe_b64decode(token[len(PREFIJO):].encode("ascii"))
    except Exception:
        return ""
    if len(crudo) < LONGITUD_NONCE + LONGITUD_MAC:
        return ""
    nonce = crudo[:LONGITUD_NONCE]
    mac_recibido = crudo[LONGITUD_NONCE : LONGITUD_NONCE + LONGITUD_MAC]
    cifrado = crudo[LONGITUD_NONCE + LONGITUD_MAC :]
    clave_enc, clave_mac = _derivar_claves(nonce)
    mac_esperado = hmac.new(clave_mac, nonce + cifrado, hashlib.sha256).digest()
    if not hmac.compare_digest(mac_recibido, mac_esperado):
        return ""
    mascara = _flujo(clave_enc, nonce, len(cifrado))
    try:
        return bytes(a ^ b for a, b in zip(cifrado, mascara)).decode("utf-8")
    except UnicodeDecodeError:
        return ""
