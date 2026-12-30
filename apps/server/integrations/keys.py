"""Llaves de la API pública. Sólo se guarda el SHA-256; la llave completa se muestra una vez."""

import hashlib
import hmac
import secrets
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from integrations.models import ApiKey

KEY_PREFIX = "rk_live_"
VISIBLE_CHARS = len(KEY_PREFIX) + 4
TOUCH_EVERY = timedelta(minutes=1)


def hash_key(key: str) -> str:
    # 256 bits aleatorios: basta un hash rápido, no hace falta uno lento como en contraseñas.
    return hashlib.sha256(key.encode()).hexdigest()


def create_key(org, name: str) -> tuple[ApiKey, str]:
    key = KEY_PREFIX + secrets.token_urlsafe(32)
    row = ApiKey.objects.create(
        org=org, name=name, prefix=key[:VISIBLE_CHARS], key_hash=hash_key(key)
    )
    return row, key


def authenticate_key(key: str | None) -> ApiKey | None:
    if not key or not key.startswith(KEY_PREFIX) or len(key) > 200:
        return None
    digest = hash_key(key)
    row = (
        ApiKey.objects.select_related("org")
        .filter(key_hash=digest, revoked_at__isnull=True)
        .first()
    )
    if row is None or not hmac.compare_digest(row.key_hash, digest):
        return None
    now = timezone.now()
    ApiKey.objects.filter(
        Q(last_used_at__isnull=True) | Q(last_used_at__lt=now - TOUCH_EVERY), pk=row.pk
    ).update(last_used_at=now)
    return row
