"""Avisos por Telegram: un solo bot para todo Racha, configurado con TELEGRAM_BOT_TOKEN.

La persona abre un enlace de un solo uso y toca «Iniciar»: así el bot conoce su chat. Cada jugada
genera como máximo un mensaje por persona. Se encola en la base y se intenta enviar en el acto; lo
que no sale queda para el siguiente aviso de la organización o para el cron.
"""

import hashlib
import logging
import secrets
import time
from datetime import datetime, timedelta

import httpx
from django.conf import settings
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.utils import timezone

from core.models import Member
from game import clock, selectors
from game.models import LedgerEntry
from game.schemas import LeaderboardRow
from integrations import webhooks
from integrations.models import TelegramChat, TelegramCode, TelegramMessage

logger = logging.getLogger(__name__)

CODE_LIFETIME = timedelta(minutes=30)
FRESH = timedelta(hours=48)  # al importar historia no se avisa de lo viejo
KEEP = timedelta(hours=24)  # un aviso más tardío que esto ya no interesa
MAX_ATTEMPTS = 5
LEASE = timedelta(minutes=2)
SEND_BUDGET = 2.5  # segundos dentro de una petición
SUMMARY_HOURS = range(7, 21)  # hora local en que se puede enviar el resumen

HELP = (
    "Te aviso cuando ganas una venta, una lámina, un nivel o una misión, y cada mañana te cuento "
    "cómo te fue el día anterior.\n\n/puntos: cómo vas\n/parar: dejar de recibir avisos"
)
NOT_LINKED = "Todavía no sé quién eres. Entra a Racha y, en Inicio, toca «Conectar Telegram»."


class TelegramError(Exception):
    """Telegram no respondió o rechazó la llamada. Nunca incluye el token."""

    def __init__(self, status: int | None, description: str = "", retry_after: float = 0):
        super().__init__(f"{status or 'sin respuesta'} {description}".strip())
        self.status = status
        self.retry_after = retry_after


# --- Cliente -------------------------------------------------------------------------------


def enabled() -> bool:
    return bool(settings.TELEGRAM_BOT_TOKEN)


def webhook_secret() -> str:
    """Se deriva del token: una variable menos que copiar y sólo la conoce quien ya lo tiene."""
    return hashlib.sha256(f"racha-webhook:{settings.TELEGRAM_BOT_TOKEN}".encode()).hexdigest()


def _client(timeout: float) -> httpx.Client:
    return httpx.Client(timeout=timeout)


def call(method: str, data: dict | None = None, *, timeout: float = 5.0):
    url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/{method}"
    try:
        with _client(timeout) as client:
            response = client.post(url, json=data or {})
        body = response.json()
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
        # `from None`: la URL de la excepción original lleva el token.
        raise TelegramError(None, type(exc).__name__) from None
    if not isinstance(body, dict) or not body.get("ok"):
        body = body if isinstance(body, dict) else {}
        wait = (body.get("parameters") or {}).get("retry_after") or 0
        raise TelegramError(response.status_code, str(body.get("description", "")), wait)
    return body.get("result")


_usernames: dict[str, str] = {}


def bot_username() -> str:
    token = settings.TELEGRAM_BOT_TOKEN
    if token not in _usernames:
        _usernames[token] = call("getMe")["username"]
    return _usernames[token]


# --- Vincular ------------------------------------------------------------------------------


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def create_link(member: Member) -> tuple[str, datetime]:
    username = bot_username()
    code = secrets.token_urlsafe(24)  # Telegram admite hasta 64 caracteres
    expires_at = timezone.now() + CODE_LIFETIME
    TelegramCode.objects.update_or_create(
        member=member, defaults={"code_hash": _hash(code), "expires_at": expires_at}
    )
    return f"https://t.me/{username}?start={code}", expires_at


def handle_update(update: dict) -> dict | None:
    """Atiende un mensaje al bot. Devuelve la respuesta como llamada a `sendMessage`."""
    message = update.get("message")
    if not isinstance(message, dict) or not isinstance(message.get("text"), str):
        return None
    chat = message.get("chat") or {}
    if chat.get("type") != "private":  # en un grupo, los avisos de una persona los verían todos
        return None
    command, _, argument = message["text"].strip().partition(" ")
    command = command.split("@")[0].lower()
    chat_id = chat["id"]
    if command == "/start":
        text = _start(chat_id, argument.strip())
    elif command in ("/parar", "/stop"):
        deleted, _ = TelegramChat.objects.filter(chat_id=chat_id).delete()
        text = "Listo, no te escribo más. Puedes volver desde Racha cuando quieras."
        text = text if deleted else NOT_LINKED
    elif command == "/puntos":
        chats = _linked(chat_id)
        text = "\n\n".join(_status(chat.member, many=len(chats) > 1) for chat in chats)
        text = text or NOT_LINKED
    else:
        text = HELP if _linked(chat_id) else NOT_LINKED
    return {"method": "sendMessage", "chat_id": chat_id, "text": text}


def _linked(chat_id: int) -> list[TelegramChat]:
    chats = TelegramChat.objects.filter(chat_id=chat_id, member__is_active=True)
    return list(chats.select_related("member__org").order_by("created_at"))


def _start(chat_id: int, code: str) -> str:
    with transaction.atomic():
        row = (
            TelegramCode.objects.select_for_update(of=("self",))
            .select_related("member__org")
            .filter(code_hash=_hash(code), expires_at__gt=timezone.now(), member__is_active=True)
            .first()
        )
        if row is None:
            if _linked(chat_id):
                return HELP
            return "Ese enlace ya venció. Pide uno nuevo en Racha." if code else NOT_LINKED
        member = row.member
        TelegramChat.objects.filter(member=member).delete()  # cambió de teléfono o de cuenta
        TelegramChat.objects.create(
            member=member, chat_id=chat_id, summary_on=clock.local_date(member.org)
        )
        row.delete()
    first_name = member.name.split()[0] if member.name.split() else ""
    return f"Hola, {first_name}. Ya estás conectado con {member.org.name}.\n\n{HELP}"


def number(value) -> str:
    return f"{value:,.0f}".replace(",", ".")


def plural(count: int, one: str, many: str) -> str:
    return f"{number(count)} {one if count == 1 else many}"


def _status(member: Member, *, many: bool = False) -> str:
    streak = clock.live_streak(member, clock.local_date(member.org))
    lines = [f"{member.org.name}:"] if many else []
    lines.append(f"Tienes {plural(member.xp, 'punto', 'puntos')} y {number(member.coins)} monedas.")
    lines.append(f"Racha: {plural(streak, 'día', 'días')}.")
    if standing := _standings(member.org).get(member.pk):
        lines.append(standing)
    return "\n".join(lines)


def _standings(org) -> dict:
    rows = [LeaderboardRow.model_validate(row) for row in selectors.leaderboard(org, "week")]
    return {
        row.player.id: f"Esta semana vas de {row.rank}.º con {plural(row.xp, 'punto', 'puntos')}."
        for row in rows
        if row.xp > 0
    }


# --- Avisos --------------------------------------------------------------------------------


def _lines(org, topic: str, data: dict) -> tuple[str, list[dict]] | None:
    """Texto y destinatarios de un hecho, o None si no amerita interrumpir a nadie."""
    points = number(data.get("points") or 0)
    if topic == "points.awarded":
        event = data.get("event")
        if event is None:  # ajuste manual de su líder
            if data["points"] <= 0:
                return None
            return f"Te sumaron {points} puntos: {data['reason']}.", [data["player"]]
        if event["type"] != "deal.won":  # lo cotidiano va en el resumen de la mañana
            return None
        title = f": {event['title']}" if event["title"] else ""
        money = f" por {org.currency} {number(event['amount'])}" if event["amount"] else ""
        return f"¡Ganaste un negocio{title}{money}! +{points} puntos.", [data["player"]]
    if topic == "badge.earned":
        return f"Lámina nueva: {data['badge']['name']}. +{points} puntos.", [data["player"]]
    if topic == "level.up":
        level = data["level"]
        return f"Subiste al nivel {level['number']}: {level['name']}.", [data["player"]]
    if topic == "challenge.completed":
        who = "Tu equipo cumplió la misión" if data["team_id"] else "Misión cumplida:"
        title = data["challenge"]["title"]
        return f"{who} {title}. +{points} puntos.", data["players"]
    if topic == "reward.resolved":
        if data["status"] == "delivered":
            return f"Tu premio está entregado: {data['reward']}.", [data["player"]]
        return (
            f"Tu canje de {data['reward']} no se aprobó. "
            f"Te devolvimos {number(data['cost'])} monedas.",
            [data["player"]],
        )
    return None


def announce(org, notices: list[tuple[str, dict]], occurred_at: datetime | None = None) -> None:
    """Un mensaje por persona con todo lo que ganó en la jugada. Nunca lanza excepción."""
    try:
        if not enabled() or (occurred_at and occurred_at < timezone.now() - FRESH):
            return
        lines: dict[str, list[str]] = {}
        # Primero lo que hizo la persona y después lo que eso le dio.
        for topic, data in sorted(notices, key=lambda notice: notice[0] != "points.awarded"):
            if found := _lines(org, topic, data):
                for player in found[1]:
                    lines.setdefault(player["id"], []).append(found[0])
        if not lines:
            return
        now = timezone.now()
        with transaction.atomic():
            chats = TelegramChat.objects.filter(
                member__in=list(lines), member__org=org, member__is_active=True
            )
            messages = [
                TelegramMessage(
                    chat=chat, text="\n".join(lines[str(chat.member_id)]), next_attempt_at=now
                )
                for chat in chats
            ]
            TelegramMessage.objects.bulk_create(messages)
        if messages:
            with webhooks.spend(SEND_BUDGET) as budget:
                if budget >= 0.2:
                    flush(time.monotonic() + budget, org=org)
    except Exception:
        logger.exception("Falló el aviso por Telegram")


def flush(deadline: float, org=None) -> dict:
    """Envía lo que está en cola, en orden de llegada, hasta `deadline` (reloj monotónico)."""
    result = {"sent": 0, "failed": 0}
    if not enabled():
        return result
    TelegramMessage.objects.filter(created_at__lt=timezone.now() - KEEP).delete()
    queue = TelegramMessage.objects.select_related("chat").order_by("created_at", "pk")
    if org is not None:
        queue = queue.filter(chat__member__org=org)
    while (remaining := deadline - time.monotonic()) > 0.1:
        message = queue.filter(next_attempt_at__lte=timezone.now()).first()
        if message is None:
            break
        # Reserva: si dos procesos coinciden, sólo uno se queda con el mensaje.
        claimed = TelegramMessage.objects.filter(
            pk=message.pk, next_attempt_at=message.next_attempt_at
        ).update(next_attempt_at=timezone.now() + LEASE, attempts=F("attempts") + 1)
        if not claimed:
            continue
        try:
            call(
                "sendMessage",
                {"chat_id": message.chat.chat_id, "text": message.text[:4000]},
                timeout=min(remaining, SEND_BUDGET),
            )
        except TelegramError as exc:
            result["failed"] += 1
            if _give_up(message, exc):
                break
        else:
            result["sent"] += 1
            TelegramMessage.objects.filter(pk=message.pk).delete()
    return result


def _give_up(message: TelegramMessage, error: TelegramError) -> bool:
    """Decide qué hacer con un envío fallido. True = Telegram no está para más envíos ahora."""
    if error.status == 403:  # bloqueó el bot o borró su cuenta
        TelegramChat.objects.filter(pk=message.chat_id).delete()
        return False
    row = TelegramMessage.objects.filter(pk=message.pk)
    general = error.status in (None, 401, 404, 429) or error.status >= 500
    if not general or message.attempts + 1 >= MAX_ATTEMPTS:
        logger.warning("Aviso de Telegram descartado: %s", error)
        row.delete()
        return general
    pause = max(error.retry_after, 30 * 2**message.attempts)
    row.update(next_attempt_at=timezone.now() + timedelta(seconds=pause))
    logger.info("Telegram no recibió el aviso: %s", error)
    return True


# --- Resumen de la mañana ------------------------------------------------------------------


def queue_summaries(deadline: float) -> int:
    """Encola lo que cada quien ganó ayer. Como máximo una vez al día por persona."""
    if not enabled():
        return 0
    queued = 0
    standings: dict = {}
    now = timezone.now()
    # Ninguna zona horaria va más de un día por delante de UTC.
    chats = TelegramChat.objects.filter(
        summary_on__lt=now.date() + timedelta(days=1), member__is_active=True
    ).select_related("member__org")
    for chat in chats.order_by("summary_on", "pk").iterator():
        if time.monotonic() > deadline:
            break
        member, org = chat.member, chat.member.org
        today = clock.local_date(org, now)
        hour = now.astimezone(clock.org_tz(org)).hour
        if chat.summary_on >= today or hour not in SUMMARY_HOURS:
            continue
        with transaction.atomic():
            if not TelegramChat.objects.filter(pk=chat.pk, summary_on=chat.summary_on).update(
                summary_on=today
            ):
                continue
            yesterday = today - timedelta(days=1)
            won = LedgerEntry.objects.filter(
                member=member,
                occurred_at__gte=clock.day_start(org, yesterday),
                occurred_at__lt=clock.day_start(org, today),
            ).aggregate(
                xp=Sum("xp"),
                events=Count("event", distinct=True, filter=Q(kind=LedgerEntry.Kind.RULE)),
            )
            if (won["xp"] or 0) <= 0:  # sin actividad no se escribe: nadie quiere un regaño
                continue
            if org.pk not in standings:
                standings[org.pk] = _standings(org)
            streak = clock.live_streak(member, today)
            lines = [f"Ayer sumaste {plural(won['xp'], 'punto', 'puntos')}"]
            if won["events"]:
                lines[0] += f" con {plural(won['events'], 'actividad', 'actividades')}"
            lines[0] += "."
            if streak > 1:
                lines.append(f"Llevas {streak} días de racha.")
            if standing := standings[org.pk].get(member.pk):
                lines.append(standing)
            TelegramMessage.objects.create(
                chat=chat, text="\n".join(lines), next_attempt_at=timezone.now()
            )
            queued += 1
    return queued
