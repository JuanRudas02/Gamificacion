"""Piezas comunes a los conectores: cliente HTTP con reintentos acotados y registros normalizados.

Un conector entrega páginas de `Record` en orden ascendente de modificación. Quien sincroniza
(`integrations.sync`) decide qué ingresa y hasta dónde avanza el cursor.
"""

import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

import httpx
from django.utils.dateparse import parse_datetime

REQUEST_TIMEOUT = 10.0
MAX_TRIES = 3
MAX_AMOUNT = Decimal("1e13")  # el mismo tope que aplica el motor


class CrmError(Exception):
    """Falla del CRM. El mensaje se muestra tal cual a la persona: nunca incluye el token."""


class CrmAuthError(CrmError):
    """Token inválido o revocado."""


class CrmPermissionError(CrmError):
    """El token funciona, pero no puede leer este objeto."""


class CrmRateLimited(CrmError):
    """El CRM pidió esperar más de lo que cabe en esta ejecución."""


class BudgetExhausted(Exception):
    """Se acabó el tiempo de esta ejecución. No es un error: la próxima sigue desde el cursor."""


@dataclass
class CrmEvent:
    external_id: str
    type: str
    occurred_at: datetime
    title: str = ""
    amount: Decimal | None = None
    payload: dict = field(default_factory=dict)


@dataclass
class Record:
    """Un registro del CRM. `events` vacío = no da nada, pero igual deja avanzar el cursor."""

    modified: datetime
    owner_id: str
    events: list[CrmEvent] = field(default_factory=list)


Page = list[Record]


class CrmClient:
    name = ""
    base_url = ""
    min_interval = 0.0  # segundos entre peticiones, para no provocar el 429
    transport: httpx.BaseTransport | None = None  # las pruebas ponen aquí un CRM simulado

    def __init__(self, token: str, *, currency: str = "", deadline: float | None = None):
        self.currency = currency
        self.deadline = time.monotonic() + 20 if deadline is None else deadline
        self._last_request = 0.0
        self._emails: dict[str, str] | None = None
        self.http = httpx.Client(
            base_url=self.base_url,
            headers=self.auth_headers(token),
            timeout=REQUEST_TIMEOUT,
            transport=self.transport,
        )

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.http.close()

    # Lo que define cada CRM.
    def auth_headers(self, token: str) -> dict:
        raise NotImplementedError

    def check(self) -> None:
        """Comprueba token y permisos. Lanza CrmError."""
        raise NotImplementedError

    def streams(self, since: datetime) -> list[Iterator[Page]]:
        raise NotImplementedError

    def load_emails(self) -> dict[str, str]:
        raise NotImplementedError

    def retry_after(self, response: httpx.Response) -> float | None:
        """Segundos que pide esperar el CRM; None si no lo dice."""
        return to_float(response.headers.get("retry-after"))

    def quota_exhausted(self, response: httpx.Response) -> bool:
        """True si el 429 es por cupo diario: no sirve reintentar ahora."""
        return False

    def email_for(self, owner_id: str) -> str:
        if not owner_id:
            return ""
        if self._emails is None:
            self._emails = self.load_emails()
        return self._emails.get(owner_id, "")

    def remaining(self) -> float:
        return self.deadline - time.monotonic()

    def _pause(self, seconds: float) -> None:
        if seconds > 0:
            time.sleep(seconds)

    def request(self, method: str, path: str, **kwargs) -> dict:
        for attempt in range(1, MAX_TRIES + 1):
            self._pause(self._last_request + self.min_interval - time.monotonic())
            remaining = self.remaining()
            if remaining <= 0.3:
                raise BudgetExhausted
            backoff = 2.0 ** (attempt - 1)
            try:
                response = self.http.request(
                    method, path, timeout=min(REQUEST_TIMEOUT, remaining), **kwargs
                )
            except httpx.TransportError as exc:
                self._last_request = time.monotonic()
                if self.remaining() <= backoff:
                    if isinstance(exc, httpx.TimeoutException) and remaining < REQUEST_TIMEOUT:
                        raise BudgetExhausted from exc
                    raise CrmError(f"{self.name} no responde. Lo intentaremos de nuevo") from exc
                if attempt == MAX_TRIES:
                    raise CrmError(f"{self.name} no responde. Lo intentaremos de nuevo") from exc
                self._pause(backoff)
                continue
            self._last_request = time.monotonic()

            code = response.status_code
            if code == 401:
                raise CrmAuthError(f"{self.name} rechazó el token. Genera uno nuevo y conéctalo")
            if code == 403:
                raise CrmPermissionError(
                    f"Al token de {self.name} le faltan permisos de lectura. "
                    "Revisa la guía de conexión"
                )
            if code == 429 or code >= 500:
                delay = backoff
                if code == 429:
                    delay = self.retry_after(response) or backoff
                give_up = (
                    attempt == MAX_TRIES
                    or delay >= self.remaining()
                    or (code == 429 and self.quota_exhausted(response))
                )
                if give_up and code == 429:
                    raise CrmRateLimited(
                        f"{self.name} pidió esperar por límite de uso. Seguiremos más tarde"
                    )
                if give_up:
                    raise CrmError(f"{self.name} tiene problemas ahora ({code}). Reintentaremos")
                self._pause(delay)
                continue
            if code >= 400:
                raise CrmError(f"{self.name} no aceptó la consulta ({code})")
            try:
                data = response.json()
            except ValueError as exc:
                raise CrmError(f"{self.name} devolvió una respuesta que no entendemos") from exc
            if not isinstance(data, dict):
                raise CrmError(f"{self.name} devolvió una respuesta que no entendemos")
            return data
        raise CrmError(f"{self.name} no responde. Lo intentaremos de nuevo")  # inalcanzable


def to_float(value) -> float | None:
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return None


def to_datetime(value) -> datetime | None:
    """ISO 8601 (con o sin zona: sin zona es UTC) o epoch en milisegundos."""
    if value in (None, ""):
        return None
    text = str(value)
    try:
        if text.isdigit() and len(text) >= 12:
            return datetime.fromtimestamp(int(text) / 1000, UTC)
        parsed = parse_datetime(text)
    except (ValueError, OverflowError, OSError):
        return None
    if parsed and parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def to_amount(value) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0 or amount >= MAX_AMOUNT:
            return None
        return amount.quantize(Decimal("0.01"))
    except InvalidOperation:
        return None
