"""Límite de intentos con la base como memoria común (en serverless no hay otra)."""

import hashlib
import ipaddress
import random
import time

from django.db import connection
from ninja.errors import HttpError

from core.models import RateLimit


def client_ip(request) -> str:
    """IP de quien llama; en IPv6, su red /64: una sola conexión dispone de toda ella.

    En Vercel, REMOTE_ADDR sale del `x-forwarded-for` que fija su borde. No leas HTTP_X_REAL_IP ni
    HTTP_X_FORWARDED_FOR: en WSGI, una cabecera `X_Real_IP` (con guion bajo) enviada por el cliente
    acaba con ese mismo nombre y pisa a la de Vercel. Con otro proxy delante, revisa esta función.
    """
    value = request.META.get("REMOTE_ADDR") or ""
    try:
        ip = ipaddress.ip_address(value.strip())
    except ValueError:
        return value
    if ip.version == 4:
        return str(ip)
    if ip.ipv4_mapped:
        return str(ip.ipv4_mapped)
    return str(ipaddress.ip_network((ip, 64), strict=False))


def _key(scope: str, subject: str) -> str:
    return hashlib.sha256(f"{scope}:{subject}".encode()).hexdigest()


def hit(scope: str, subject: str, *, limit: int, seconds: int) -> None:
    """Cuenta un intento de forma atómica y corta con 429 al pasar de `limit` en la ventana."""
    now = int(time.time())
    table = RateLimit._meta.db_table
    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            INSERT INTO {table} (key, hits, resets_at) VALUES (%s, 1, %s)
            ON CONFLICT (key) DO UPDATE SET
                hits = CASE WHEN {table}.resets_at <= %s THEN 1 ELSE {table}.hits + 1 END,
                resets_at = CASE WHEN {table}.resets_at <= %s THEN excluded.resets_at
                                 ELSE {table}.resets_at END
            RETURNING hits, resets_at
            """,
            [_key(scope, subject), now + seconds, now, now],
        )
        hits, resets_at = cursor.fetchone()
    if random.random() < 0.02:
        RateLimit.objects.filter(resets_at__lt=now).delete()
    if hits > limit:
        minutes = max(1, -(-(resets_at - now) // 60))
        wait = "un minuto" if minutes == 1 else f"{minutes} minutos"
        raise HttpError(429, f"Demasiados intentos. Espera {wait} y vuelve a probar.")


def reset(scope: str, subject: str) -> None:
    RateLimit.objects.filter(key=_key(scope, subject)).delete()
