"""Sincronización de CRM: reclamo exclusivo, cursor e ingreso de eventos.

El cursor es "todo lo modificado antes de esta fecha ya se procesó". Cada flujo (negocios,
llamadas…) avanza por su cuenta y el cursor queda en el más atrasado. Volver a leer es inofensivo:
lo que ya existe se salta por `external_id`.
"""

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db import DataError
from django.db.models import F, Q
from django.utils import timezone

from game.engine import GameError, ingest_event
from game.models import Event
from integrations import telegram, webhooks
from integrations.crm import PROVIDERS
from integrations.crm.base import (
    BudgetExhausted,
    CrmAuthError,
    CrmError,
    CrmPermissionError,
    CrmRateLimited,
)
from integrations.crypto import DecryptError, decrypt, encrypt
from integrations.models import CrmConnection

logger = logging.getLogger(__name__)

FIRST_SYNC = timedelta(days=7)
# Los CRM tardan unos momentos en indexar lo recién guardado: siempre releemos los últimos minutos.
OVERLAP = timedelta(minutes=5)
MAX_NEW_EVENTS = 500  # por ejecución
MANUAL_BUDGET = 25.0
REFRESH_BUDGET = 10.0
REFRESH_EVERY = timedelta(seconds=60)
RETRY_ERROR_EVERY = timedelta(minutes=5)
CLAIM_LEASE = timedelta(seconds=90)  # mayor que cualquier presupuesto de sincronización


@dataclass
class SyncResult:
    imported: int = 0
    scored: int = 0
    unmatched: int = 0
    error: str = ""


# --- Reclamo -------------------------------------------------------------------------------


def due_filter(now: datetime) -> Q:
    """Conexiones a las que ya les toca. Las que fallaron esperan más."""
    ok, error = CrmConnection.Status.OK, CrmConnection.Status.ERROR
    return (
        Q(last_attempt_at__isnull=True)
        | Q(status=ok, last_attempt_at__lt=now - REFRESH_EVERY)
        | Q(status=error, last_attempt_at__lt=now - RETRY_ERROR_EVERY)
    )


def claim(connection_id, *, only_if_due: bool = False) -> datetime | None:
    """Reserva la conexión con un solo UPDATE: si dos procesos coinciden, uno recibe None.

    El valor devuelto identifica al dueño del reclamo y sirve para soltarlo.
    """
    now = timezone.now()
    until = now + CLAIM_LEASE
    rows = CrmConnection.objects.filter(pk=connection_id).filter(
        Q(claimed_until__isnull=True) | Q(claimed_until__lt=now)
    )
    if only_if_due:
        rows = rows.filter(due_filter(now))
    return until if rows.update(claimed_until=until, last_attempt_at=now) else None


def sync_claimed(connection_id, claimed: datetime, deadline: float) -> SyncResult:
    """Sincroniza una conexión ya reclamada y suelta el reclamo. Las fallas van en `error`."""
    result = SyncResult(error="No pudimos terminar la sincronización. Lo intentaremos de nuevo")
    try:
        connection = CrmConnection.objects.select_related("org").filter(pk=connection_id).first()
        if connection is None:
            return SyncResult(error="La conexión ya no existe")
        result = _run(connection, deadline)
    except Exception:
        logger.exception("Falló la sincronización de la conexión %s", connection_id)
    finally:
        status = CrmConnection.Status.ERROR if result.error else CrmConnection.Status.OK
        changes = {"claimed_until": None, "status": status, "last_error": result.error[:300]}
        if not result.error:
            changes["last_synced_at"] = timezone.now()
        # Sólo si el reclamo sigue siendo nuestro: pudo vencer, o reconectaron con otro token.
        CrmConnection.objects.filter(pk=connection_id, claimed_until=claimed).update(**changes)
    return result


# --- Sincronización ------------------------------------------------------------------------


class _LimitReached(Exception):
    """Ya se ingresaron suficientes eventos en esta ejecución."""


def _run(connection: CrmConnection, deadline: float) -> SyncResult:
    result = SyncResult()
    started = timezone.now()
    oldest = connection.created_at - FIRST_SYNC
    try:
        token = decrypt(connection.token_encrypted)
    except DecryptError:
        result.error = "No pudimos leer el token guardado. Conecta el CRM de nuevo"
        return result

    marks = []
    stopped = False
    provider = PROVIDERS[connection.provider]
    with provider(token, currency=connection.org.currency, deadline=deadline) as crm:
        for pages in crm.streams(connection.cursor):
            mark = connection.cursor
            if not stopped:
                try:
                    for page in pages:
                        known = _known_ids(connection, page)
                        for record in page:
                            _ingest(connection, crm, record, known, oldest, result)
                            mark = max(mark, record.modified)
                    mark = max(mark, started)
                except (BudgetExhausted, _LimitReached):
                    stopped = True
                except CrmPermissionError as exc:
                    result.error = result.error or str(exc)  # los demás objetos sí se pueden leer
                except (CrmAuthError, CrmRateLimited, CrmError) as exc:
                    result.error = result.error or str(exc)
                    stopped = True
                except Exception:
                    logger.exception("Error al ingresar eventos de %s", connection.pk)
                    result.error = "No pudimos procesar un registro. Lo intentaremos de nuevo"
                    stopped = True
            marks.append(mark)

    cursor = min([*marks, started - OVERLAP])
    # Nunca retrocede, aunque otro proceso lo haya adelantado.
    CrmConnection.objects.filter(pk=connection.pk, cursor__lt=cursor).update(cursor=cursor)
    return result


def _known_ids(connection, page) -> set[str]:
    ids = [event.external_id for record in page for event in record.events]
    if not ids:
        return set()
    return set(
        Event.objects.filter(
            org=connection.org, source=connection.provider, external_id__in=ids
        ).values_list("external_id", flat=True)
    )


def _ingest(connection, crm, record, known, oldest, result: SyncResult) -> None:
    for event in record.events:
        if event.external_id in known or event.occurred_at < oldest:
            continue
        if crm.remaining() <= 0:
            raise BudgetExhausted
        if result.imported >= MAX_NEW_EVENTS:
            raise _LimitReached
        try:
            outcome = ingest_event(
                connection.org,
                type=event.type,
                source=connection.provider,
                external_id=event.external_id,
                player_email=crm.email_for(record.owner_id),
                title=event.title,
                amount=event.amount,
                occurred_at=event.occurred_at,
                payload=event.payload,
            )
        except (GameError, DataError) as exc:
            # Un registro que el motor no admite (p. ej. de hace más de 30 días) no frena al resto.
            logger.info("Se omitió %s de %s: %s", event.external_id, connection.pk, exc)
            continue
        known.add(event.external_id)
        if outcome.duplicate:
            continue
        result.imported += 1
        result.scored += outcome.status == Event.Status.SCORED
        result.unmatched += outcome.status == Event.Status.UNMATCHED


# --- Entradas ------------------------------------------------------------------------------


def connect(org, provider: str, token: str) -> CrmConnection:
    """Valida el token contra el CRM y lo guarda cifrado. Lanza CrmError si no sirve."""
    with PROVIDERS[provider](token, currency=org.currency) as crm:
        try:
            crm.check()
        except BudgetExhausted as exc:
            raise CrmError(f"{crm.name} tardó demasiado en responder. Intenta de nuevo") from exc
    connection, _ = CrmConnection.objects.update_or_create(
        org=org,
        provider=provider,
        # Al cambiar el token se conserva el cursor: no se pierde lo ocurrido entretanto.
        defaults={
            "token_encrypted": encrypt(token),
            "status": CrmConnection.Status.OK,
            "last_error": "",
            "last_attempt_at": None,
            "claimed_until": None,
        },
        create_defaults={
            "token_encrypted": encrypt(token),
            "cursor": timezone.now() - FIRST_SYNC,
        },
    )
    return connection


def refresh(org) -> bool:
    """Trae lo nuevo si ya toca. Lo llama la Arena cada minuto desde varios navegadores."""
    started = time.monotonic()
    ids = list(
        CrmConnection.objects.filter(due_filter(timezone.now()), org=org).values_list(
            "pk", flat=True
        )
    )
    synced = False
    for connection_id in ids:
        # Se reservan dos segundos para los webhooks que genere la sincronización.
        deadline = started + REFRESH_BUDGET - 2
        if deadline - time.monotonic() < 1:
            break
        claimed = claim(connection_id, only_if_due=True)
        if claimed is None:
            continue
        with webhooks.queue_only():
            synced |= not sync_claimed(connection_id, claimed, deadline).error
    if synced:
        telegram.flush(started + REFRESH_BUDGET, org=org)
        webhooks.retry_pending(started + REFRESH_BUDGET, org=org)
    return synced


def sync_all(deadline: float, per_connection: float = 12.0) -> dict:
    """Desde el cron: las que llevan más tiempo sin intentarse van primero."""
    totals = {"connections": 0, "errors": 0, "imported": 0}
    ids = CrmConnection.objects.order_by(F("last_attempt_at").asc(nulls_first=True)).values_list(
        "pk", flat=True
    )
    for connection_id in list(ids):
        if deadline - time.monotonic() < 2:
            break
        claimed = claim(connection_id)
        if claimed is None:
            continue
        limit = min(deadline, time.monotonic() + per_connection)
        with webhooks.queue_only():
            result = sync_claimed(connection_id, claimed, limit)
        totals["connections"] += 1
        totals["errors"] += bool(result.error)
        totals["imported"] += result.imported
    return totals
