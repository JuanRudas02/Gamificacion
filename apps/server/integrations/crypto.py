"""Cifrado de credenciales en reposo (tokens de CRM y secretos de webhook)."""

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


class DecryptError(Exception):
    """El valor no se cifró con la ENCRYPTION_KEY actual."""


def encrypt(value: str) -> str:
    return Fernet(settings.ENCRYPTION_KEY).encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    try:
        return Fernet(settings.ENCRYPTION_KEY).decrypt(value.encode()).decode()
    except InvalidToken as exc:
        raise DecryptError("No se pudo descifrar la credencial guardada") from exc
