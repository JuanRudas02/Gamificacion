"""Enlaces de entrada: traducen lo que envía una herramienta sin código a un evento de Racha.

El `email` suelto NUNCA se toma como el del vendedor: en GoHighLevel, y en casi cualquier
formulario, es el del cliente.
"""

import hashlib
import json
import re
import secrets
from decimal import Decimal, InvalidOperation
from typing import Any

from django.utils import timezone
from ninja.errors import HttpError

from game import clock
from integrations import crypto
from integrations.models import InboundHook

TOKEN_PREFIX = "rh_"

SELLER = ("player_email", "vendedor", "vendedor_email", "correo_vendedor", "owner_email")
KIND = ("type", "evento", "tipo")
TITLE = ("title", "titulo", "título", "opportunity_name")
AMOUNT = ("amount", "monto", "valor", "lead_value")
MOMENT = ("occurred_at", "fecha")
EXPLICIT_ID = ("external_id", "opportunity_id")


# --- Enlaces -------------------------------------------------------------------------------


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_hook(org, provider: str) -> InboundHook:
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    row, _ = InboundHook.objects.update_or_create(
        org=org,
        provider=provider,
        defaults={
            "token_hash": _hash(token),
            "token_encrypted": crypto.encrypt(token),
            "last_received_at": None,
            "last_error": "",
        },
    )
    return row


def path_of(hook: InboundHook) -> str | None:
    """None si cambió ENCRYPTION_KEY: el enlace sigue sirviendo, pero ya no se puede mostrar."""
    try:
        return f"/api/v1/hooks/{crypto.decrypt(hook.token_encrypted)}"
    except crypto.DecryptError:
        return None


def find_hook(token: str) -> InboundHook | None:
    if not token.startswith(TOKEN_PREFIX) or len(token) > 100:
        return None
    return InboundHook.objects.select_related("org").filter(token_hash=_hash(token)).first()


def record(hook: InboundHook, error: str = "") -> None:
    """Deja a la vista qué pasó con lo último que llegó."""
    InboundHook.objects.filter(pk=hook.pk, token_hash=hook.token_hash).update(
        last_received_at=timezone.now(), last_error=error[:300]
    )


# --- Traducción ----------------------------------------------------------------------------


def read_body(request) -> dict[str, Any]:
    if request.content_type in ("application/x-www-form-urlencoded", "multipart/form-data"):
        return request.POST.dict()
    try:
        body = json.loads(request.body)
    except (ValueError, RecursionError) as exc:
        raise HttpError(422, "No llegaron datos en formato JSON") from exc
    if isinstance(body, list) and len(body) == 1:  # n8n puede envolver el ítem en una lista
        body = body[0]
    if not isinstance(body, dict):
        raise HttpError(422, "Envía una sola actividad por mensaje, como objeto JSON")
    return body


def _section(body: dict, name: str) -> dict:
    value = body.get(name)
    return value if isinstance(value, dict) else {}


def _pick(names: tuple[str, ...], *places: dict) -> Any:
    """El primer valor con contenido; lo que la persona configuró a mano va en el primer lugar."""
    for place in places:
        for name in names:
            value = place.get(name)
            if isinstance(value, str):
                value = value.strip()
            if isinstance(value, str | int | float) and not isinstance(value, bool) and value != "":
                return value
    return None


def translate(hook: InboundHook, body: dict[str, Any], event_type: str = "") -> dict[str, Any]:
    """Campos de `EventIn`. Lanza HttpError 422 con lo que falta y cómo corregirlo."""
    custom = _section(body, "customData")  # «Custom Data» de GoHighLevel
    places = (custom, body)
    kind = event_type or _pick(KIND, *places)
    if not kind:
        raise HttpError(422, "Falta el tipo de actividad. Usa el enlace que ya lo trae al final")
    kind = str(kind)

    is_opportunity = any(body.get(k) for k in ("opportunity_name", "pipeline_id", "pipeline_name"))
    state = str(body.get("status") or "").strip().lower()
    if kind == "deal.won" and is_opportunity and state and state != "won":
        raise HttpError(
            422, f"La oportunidad no está ganada (estado: {state}). Filtra el flujo por «Won»"
        )

    seller = _pick(SELLER, *places) or _pick(("email",), _section(body, "user"))
    if not seller:
        raise HttpError(
            422,
            "No llegó el correo del vendedor. Asigna un responsable en tu CRM o envíalo en el "
            "campo «vendedor»",
        )

    fields = {
        "type": kind,
        "player_email": str(seller),
        "title": str(_pick(TITLE, *places) or _pick(("title",), _section(body, "calendar")) or ""),
        "external_id": _external_id(hook, kind, body, places),
    }
    fields["title"] = fields["title"][:200]
    if (amount := _pick(AMOUNT, *places)) is not None:
        fields["amount"] = parse_amount(amount)
    if (moment := _pick(MOMENT, *places)) is not None:
        fields["occurred_at"] = moment
    return fields


def _external_id(hook: InboundHook, kind: str, body: dict, places: tuple[dict, ...]) -> str:
    found = _pick(EXPLICIT_ID, *places) or _pick(("id",), places[0])
    if found is None and kind.startswith("meeting."):
        found = _pick(("appointmentId",), _section(body, "calendar"))
    if found is None and kind == "lead.created":
        found = _pick(("contact_id",), body)
    if found is None:
        found = _pick(("id",), body)
        # Un id de cliente no identifica la venta: la segunda compra no contaría.
        if found is not None and found == body.get("contact_id") and kind != "lead.created":
            found = None
    if found is not None:
        # El mismo negocio da un evento por tipo: propuesta enviada y luego ganada.
        plain = f"{kind}:{found}"
        return plain if len(plain) <= 200 else f"{kind}:{_hash(str(found))}"
    if kind == "deal.won":
        raise HttpError(
            422, "Falta el id del negocio. Envíalo en el campo «id» para no sumarlo dos veces"
        )
    # Sin id, el mismo contenido cuenta una vez al día: un reintento no puede duplicar puntos.
    day = clock.local_date(hook.org)
    content = json.dumps(body, sort_keys=True, default=str)
    return f"{kind}:{day}:{_hash(content)}"


def parse_amount(value: Any) -> Decimal | float | int:
    """Entiende «$ 12.500.000», «12,500,000.50» y «1500.5». Tres cifras finales = miles."""
    if not isinstance(value, str):
        return value
    digits = re.sub(r"[^\d.,-]", "", value).strip(".,")
    if "." in digits and "," in digits:
        decimal = max(".", ",", key=digits.rfind)
        thousands = "," if decimal == "." else "."
        digits = digits.replace(thousands, "").replace(decimal, ".")
    elif separators := re.findall(r"[.,]", digits):
        tail = len(digits) - max(digits.rfind("."), digits.rfind(",")) - 1
        if len(separators) > 1 or tail == 3:
            digits = re.sub(r"[.,]", "", digits)
        else:
            digits = digits.replace(",", ".")
    try:
        return Decimal(digits)
    except InvalidOperation as exc:
        raise HttpError(
            422, f"No entendemos el monto «{value[:40]}». Envía sólo el número"
        ) from exc
