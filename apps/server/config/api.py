"""Monta las dos APIs: la interna (sesión + CSRF) y la pública (X-API-Key)."""

from functools import partial
from pathlib import Path

from ninja import NinjaAPI
from ninja.errors import HttpError, ValidationError
from ninja.openapi.docs import Swagger

from core.api import router as core_router
from core.auth import session_auth
from game.api import admin_router, game_router
from integrations.api import cron_router, integrations_router, telegram_router
from integrations.public_api import router as public_router

internal_api = NinjaAPI(
    title="Racha · interna",
    urls_namespace="internal",
    auth=session_auth,
    docs_url=None,
    openapi_url=None,
)
internal_api.add_router("", core_router)
internal_api.add_router("/game", game_router)
internal_api.add_router("/admin", admin_router)
internal_api.add_router("/integrations", integrations_router)
internal_api.add_router("/cron", cron_router)
internal_api.add_router("/telegram", telegram_router)


class PinnedSwagger(Swagger):
    """La página comparte origen con la sesión: el CDN sólo sirve archivos verificados."""

    template_cdn = str(Path(__file__).parent / "swagger.html")


public_api = NinjaAPI(
    title="API de Racha", version="1.0.0", urls_namespace="public", docs=PinnedSwagger()
)
public_api.add_router("", public_router)


# Mensajes de pydantic más comunes, para personas. El resto cae en "no es válido".
MESSAGES = {
    "missing": "es obligatorio",
    "string_too_short": "es demasiado corto",
    "string_too_long": "es demasiado largo",
    "greater_than": "debe ser mayor que {gt}",
    "greater_than_equal": "debe ser mínimo {ge}",
    "less_than": "debe ser menor que {lt}",
    "less_than_equal": "debe ser máximo {le}",
}

LABELS = {
    "company": "Empresa",
    "name": "Nombre",
    "email": "Correo",
    "password": "Contraseña",
    "title": "Título",
    "points": "Puntos",
    "target": "Meta",
    "cost": "Costo",
    "amount": "Monto",
    "reason": "Motivo",
    "url": "URL",
}


def readable(value):
    """Los límites, como se escriben aquí: 1.000.000 y no 1000000.0."""
    is_number = isinstance(value, int | float) and value == int(value)
    return f"{int(value):,}".replace(",", ".") if is_number else value


def validation_detail(errors: list[dict]) -> str:
    parts = []
    for error in errors[:3]:
        # Los mensajes escritos por nosotros (ValueError en un validador) ya están en español.
        if error.get("type") == "value_error" and "error" in (error.get("ctx") or {}):
            parts.append(str(error["ctx"]["error"]))
            continue
        # loc es ("body", "<argumento>", "campo"); a la persona sólo le sirve el campo.
        names = [p for p in error.get("loc", ())[1:] if isinstance(p, str)]
        name = names[-1] if names else ""
        text = MESSAGES.get(error.get("type", ""), "no es válido")
        limits = {k: readable(v) for k, v in (error.get("ctx") or {}).items()}
        text = text.format(**limits)
        parts.append(f"{LABELS.get(name, name) or 'La solicitud'}: {text}")
    return ". ".join(parts)


def on_validation_error(request, exc, api):
    return api.create_response(request, {"detail": validation_detail(exc.errors)}, status=422)


def on_http_error(request, exc, api):
    detail = str(exc)
    if exc.status_code == 400 and detail.startswith("Cannot parse request body"):
        detail = "El cuerpo no es un JSON válido"
    return api.create_response(request, {"detail": detail}, status=exc.status_code)


for _api in (internal_api, public_api):
    _api.add_exception_handler(HttpError, partial(on_http_error, api=_api))
    _api.add_exception_handler(ValidationError, partial(on_validation_error, api=_api))
