"""Tarea periódica: CRM, avisos, resumen por Telegram y demos vencidas, con tiempo acotado."""

import logging
import time
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from core.models import Organization, User
from game.models import Event, LedgerEntry, Redemption
from integrations import sync, telegram, webhooks

logger = logging.getLogger(__name__)

TOTAL_BUDGET = 45.0
DEMO_LIFETIME = timedelta(hours=24)


def delete_demo(org_id) -> bool:
    """Borra una organización demo vencida y las cuentas que sólo existían para ella."""
    with transaction.atomic():
        # Las condiciones se repiten aquí a propósito: esta función nunca borra otra cosa.
        org = (
            Organization.objects.select_for_update()
            .filter(pk=org_id, is_demo=True, created_at__lt=timezone.now() - DEMO_LIFETIME)
            .first()
        )
        if org is None:
            return False
        user_ids = list(org.members.filter(user__isnull=False).values_list("user_id", flat=True))
        # Redemption.reward es PROTECT: los canjes salen antes que la organización.
        Redemption.objects.filter(Q(member__org=org) | Q(reward__org=org)).delete()
        LedgerEntry.objects.filter(org=org).delete()
        Event.objects.filter(org=org).delete()
        org.delete()
        User.objects.filter(
            pk__in=user_ids, memberships__isnull=True, is_staff=False, is_superuser=False
        ).delete()
    return True


def delete_expired_demos(deadline: float) -> int:
    expired = Organization.objects.filter(
        is_demo=True, created_at__lt=timezone.now() - DEMO_LIFETIME
    ).order_by("created_at")
    deleted = 0
    for org_id in list(expired.values_list("pk", flat=True)):
        if time.monotonic() >= deadline:
            break
        try:
            deleted += delete_demo(org_id)
        except Exception:
            logger.exception("No se pudo borrar la demo %s", org_id)
    return deleted


def tick() -> dict:
    start = time.monotonic()
    steps = [
        ("demos_deleted", lambda: delete_expired_demos(start + 8)),
        ("webhooks", lambda: webhooks.retry_pending(start + 18)),
        ("crm", lambda: sync.sync_all(start + 35)),
        ("telegram_summaries", lambda: telegram.queue_summaries(start + 38)),
        ("telegram", lambda: telegram.flush(start + 41)),
        # Lo que generó la sincronización sale en esta misma pasada.
        ("webhooks_after_crm", lambda: webhooks.retry_pending(start + TOTAL_BUDGET)),
    ]
    report = {}
    for name, step in steps:
        try:
            report[name] = step()
        except Exception:
            logger.exception("Falló el paso %s del cron", name)
            report[name] = "error"
    return report
