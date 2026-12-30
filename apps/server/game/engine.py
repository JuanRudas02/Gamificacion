"""Motor de juego: el único lugar que mueve puntos y monedas.

Candados: cada operación toma TODOS sus `Member` de una vez y en orden de id, y después, si
aplica, el `Reward`. Así dos personas del mismo equipo que cierran una misión a la vez no se
bloquean entre sí. No envuelvas varias llamadas en una misma transacción.
"""

import logging
import re
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from functools import partial
from math import isfinite
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.db.models.functions import Lower, TruncDate
from django.utils import timezone
from ninja.errors import HttpError

from core.models import Member, Organization
from game import clock
from game.models import (
    Badge,
    Challenge,
    ChallengeCompletion,
    Event,
    LedgerEntry,
    MemberBadge,
    Metric,
    Redemption,
    Reward,
    Rule,
)
from game.progress import badge_values, challenge_values

logger = logging.getLogger(__name__)

EVENT_TYPE = re.compile(r"[a-z0-9_]+(\.[a-z0-9_]+)+")
MAX_AGE = timedelta(days=30)
CLOCK_SKEW = timedelta(minutes=5)
CLAIM_LIMIT, CLAIM_SECONDS = 500, 8  # por petición, al reconocer a alguien nuevo
MAX_AWARD = 1_000_000  # freno ante montos absurdos o reglas sin tope

LEVELS = [
    ("Novato", 0),
    ("Prospecto", 500),
    ("Cazador", 1_500),
    ("Negociador", 3_500),
    ("Cerrador", 7_000),
    ("Estratega", 12_000),
    ("Maestro", 20_000),
    ("Leyenda", 35_000),
]


class GameError(HttpError):
    """Error esperado del juego. Ambas APIs lo devuelven como {"detail": mensaje}."""


@dataclass
class EventResult:
    """`points` son los que dieron las reglas en ESTA llamada (0 si el evento ya existía)."""

    id: str
    status: str
    duplicate: bool = False
    points: int = 0
    badges: list[str] = field(default_factory=list)
    challenges: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Level:
    number: int
    name: str
    min_xp: int
    next_xp: int | None
    progress: float


def level_for(xp: int) -> Level:
    index = max(i for i, (_, floor) in enumerate(LEVELS) if xp >= floor or i == 0)
    name, floor = LEVELS[index]
    ceiling = LEVELS[index + 1][1] if index + 1 < len(LEVELS) else None
    progress = 1.0 if ceiling is None else max(0, xp - floor) / (ceiling - floor)
    return Level(index + 1, name, floor, ceiling, round(progress, 4))


def find_member(org: Organization, email: str) -> Member | None:
    """Persona activa con ese correo, sin distinguir mayúsculas (usa el índice de Lower(email))."""
    email = (email or "").strip().lower()
    if not email:
        return None
    return (
        Member.objects.alias(email_lower=Lower("email"))
        .filter(org=org, email_lower=email, is_active=True)
        .first()
    )


def rule_points(rule: Rule, amount: Decimal | None) -> int:
    """Puntos de una regla para un monto, sin mirar el tope diario."""
    amount = amount or Decimal(0)
    if rule.min_amount is not None and amount < rule.min_amount:
        return 0
    total = rule.points + amount * Decimal(rule.points_per_1000) / 1000
    points = int(total.quantize(Decimal(1), ROUND_HALF_UP))
    return min(points, MAX_AWARD if rule.max_points is None else rule.max_points)


# --- Eventos -----------------------------------------------------------------------------------


def ingest_event(
    org: Organization,
    *,
    type: str,
    source: str,
    external_id: str,
    player_email: str = "",
    member: Member | None = None,
    title: str = "",
    amount: Decimal | float | None = None,
    occurred_at: datetime | None = None,
    payload: dict | None = None,
) -> EventResult:
    """Registra un evento y reparte lo que corresponda. Repetirlo no suma otra vez."""
    external_id = _clean_text(external_id)
    if not EVENT_TYPE.fullmatch(type or "") or len(type) > 60:
        raise GameError(422, "El tipo de evento debe verse como «deal.won»: minúsculas y puntos.")
    if not external_id or len(external_id) > 200:
        raise GameError(422, "El external_id es obligatorio y admite hasta 200 caracteres.")
    if member is not None and member.org_id != org.id:
        raise GameError(404, "Esa persona no está en tu equipo.")
    key = {"org": org, "source": source, "external_id": external_id}
    if (seen := Event.objects.filter(**key).first()) is not None:
        return EventResult(id=str(seen.id), status=seen.status, duplicate=True)

    event = Event(
        **key,
        type=type,
        player_email=(member.email if member else _clean_text(player_email).lower())[:254],
        title=_clean_text(title)[:200],
        amount=_clean_amount(amount),
        occurred_at=_clean_moment(org, occurred_at),
        payload=_clean_json(payload or {}),
    )
    try:
        with transaction.atomic():
            player = member or find_member(org, event.player_email)
            if player is None or not player.is_active:
                event.status = Event.Status.UNMATCHED
                event.save(force_insert=True)
            else:
                return _score(event, player)
    except IntegrityError:
        # Otra petición guardó el mismo external_id mientras tanto: gana la primera.
        seen = Event.objects.filter(**key).first()
        if seen is None:
            raise
        return EventResult(id=str(seen.id), status=seen.status, duplicate=True)
    # Si la persona se creó mientras guardábamos, su propio repaso pudo no ver este evento.
    if member is None and (player := find_member(org, event.player_email)) is not None:
        if (result := _claim(event.pk, player)) is not None:
            return result
        event.refresh_from_db()
    return EventResult(id=str(event.id), status=event.status)


def claim_unmatched(member: Member) -> int:
    """Puntúa los eventos recientes que llegaron con el correo de `member` antes de que existiera.

    Llámala tras guardar a la persona y fuera de una transacción: cada evento va en la suya, así
    que cortar a la mitad es seguro. Si quedan pendientes por el límite, siguen la próxima vez que
    se guarde a la persona. Devuelve cuántos procesó y actualiza los saldos de `member`.
    """
    if not member.is_active:
        return 0
    deadline = time.monotonic() + CLAIM_SECONDS
    pending = list(
        Event.objects.filter(
            org_id=member.org_id,
            status=Event.Status.UNMATCHED,
            player_email=member.email.lower(),
            occurred_at__gte=timezone.now() - MAX_AGE,
        )
        .order_by("occurred_at", "id")
        .values_list("pk", flat=True)[:CLAIM_LIMIT]
    )
    claimed = 0
    for pk in pending:
        if time.monotonic() > deadline:
            break
        claimed += _claim(pk, member) is not None
    if pending:
        member.refresh_from_db(
            fields=["xp", "coins", "streak_days", "best_streak", "last_active_on"]
        )
    return claimed


def _claim(event_pk, member: Member) -> EventResult | None:
    """Puntúa un evento sin dueño, una sola vez. None si ya no estaba pendiente."""
    with transaction.atomic():
        event = (
            Event.objects.select_related("org")
            .filter(pk=event_pk, org_id=member.org_id, status=Event.Status.UNMATCHED)
            .first()
        )
        return None if event is None else _score(event, member, claiming=True)


def _score(event: Event, player: Member, *, claiming: bool = False) -> EventResult | None:
    turn = _Turn.begin(event.org, player, event.occurred_at)
    if claiming:
        # Ya con las personas bloqueadas (siempre van primero) se confirma que nadie se adelantó.
        still_pending = Event.objects.select_for_update(no_key=True).filter(
            pk=event.pk, status=Event.Status.UNMATCHED
        )
        mine = turn.me.is_active and turn.me.email.lower() == event.player_email
        if not mine or still_pending.first() is None:
            return None
    awards = _matching_rules(event, turn.me)
    event.member = turn.me
    event.status = Event.Status.SCORED if awards else Event.Status.NO_RULE
    if claiming:
        event.save(update_fields=["member", "status"])
    else:
        event.save(force_insert=True)
    turn.event = event

    for rule, points in awards:
        turn.credit(turn.me, LedgerEntry.Kind.RULE, points, rule.name, rule=rule)
    _advance_streak(turn.me, event)
    turn.touch(turn.me)
    turn.settle()
    points = sum(points for _, points in awards)
    if points:
        turn.notify(
            "points.awarded", {**_event_data(event), **turn.player_data(), "points": points}
        )
    turn.finish()
    return EventResult(
        id=str(event.id),
        status=event.status,
        points=points,
        badges=turn.badges,
        challenges=turn.challenges,
    )


def _matching_rules(event: Event, member: Member) -> list[tuple[Rule, int]]:
    rules = Rule.objects.filter(org=event.org, event_type=event.type, is_active=True)
    awards = [(rule, points) for rule in rules if (points := rule_points(rule, event.amount)) > 0]
    capped = [rule for rule, _ in awards if rule.daily_cap is not None]
    if capped:
        day = clock.local_date(event.org, event.occurred_at)
        used: dict[Any, int] = {}
        for rule_id in LedgerEntry.objects.filter(
            member=member,
            kind=LedgerEntry.Kind.RULE,
            rule__in=capped,
            occurred_at__gte=clock.day_start(event.org, day),
            occurred_at__lt=clock.day_start(event.org, day + timedelta(days=1)),
        ).values_list("rule_id", flat=True):
            used[rule_id] = used.get(rule_id, 0) + 1
        awards = [
            (rule, points)
            for rule, points in awards
            if rule.daily_cap is None or used.get(rule.id, 0) < rule.daily_cap
        ]
    return awards


def _advance_streak(member: Member, event: Event) -> None:
    day = clock.local_date(event.org, event.occurred_at)
    last = member.last_active_on
    if last is None or day >= last:
        member.streak_days = clock.next_streak(last, member.streak_days, day)
        member.last_active_on = day
    else:
        # Evento atrasado: puede rellenar un hueco y alargar la racha, nunca acortarla.
        days = (
            Event.objects.filter(member=member, occurred_at__lt=clock.day_start(event.org, last))
            .annotate(day=TruncDate("occurred_at", tzinfo=clock.org_tz(event.org)))
            .values_list("day", flat=True)
            .order_by("-day")
            .distinct()
        )
        member.streak_days = max(member.streak_days, clock.streak_from_days([last, *days]))
    member.best_streak = max(member.best_streak, member.streak_days)


# --- Puntos ------------------------------------------------------------------------------------


def award(
    member: Member,
    *,
    kind: str,
    points: int,
    reason: str,
    occurred_at: datetime | None = None,
    event: Event | None = None,
    rule: Rule | None = None,
) -> LedgerEntry:
    """Suma (o resta) puntos y monedas fuera de un evento, sin dejar ningún saldo bajo cero."""
    if abs(points) > MAX_AWARD:
        raise GameError(422, "Son demasiados puntos para un solo movimiento.")
    with transaction.atomic():
        turn = _Turn.begin(member.org, member, occurred_at or timezone.now())
        turn.event = event
        entry = turn.credit(turn.me, kind, points, _clean_text(reason)[:240], rule=rule)
        if points > 0:
            turn.settle()
        turn.notify("points.awarded", {**turn.player_data(), "points": entry.xp, "reason": reason})
        turn.finish()
    member.xp, member.coins = turn.me.xp, turn.me.coins
    return entry


class _Turn:
    """Una jugada: personas bloqueadas, asientos del libro mayor y avisos por enviar."""

    def __init__(self, org, me, teammates, missions, occurred_at):
        self.org = org
        self.me = me
        self.teammates = teammates
        self.missions = missions
        self.occurred_at = occurred_at
        self.event: Event | None = None
        self.badges: list[str] = []
        self.challenges: list[str] = []
        self._levels = {m.id: level_for(m.xp).number for m in [me, *teammates]}
        self._touched: dict[Any, Member] = {}
        self._notices: list[tuple[str, dict]] = []
        self._rewarded: set[tuple] = set()  # (misión, persona) que ya cobró
        self._badge_values: dict | None = None

    @classmethod
    def begin(cls, org, member: Member, occurred_at: datetime) -> "_Turn":
        missions = list(
            Challenge.objects.filter(org=org, starts_at__lte=occurred_at, ends_at__gt=occurred_at)
            .select_related("team")
            .order_by("ends_at", "id")
        )
        who = Q(pk=member.pk)
        team_id = member.team_id
        if team_id and any(m.scope == Challenge.Scope.TEAM for m in missions):
            who |= Q(team_id=team_id, is_active=True)
        locked = list(
            Member.objects.select_for_update(no_key=True).filter(who, org=org).order_by("pk")
        )
        me = next((m for m in locked if m.pk == member.pk), None)
        if me is None:
            raise GameError(404, "Esa persona ya no está en tu equipo.")
        if me.team_id != team_id:
            # Cambió de equipo mientras esperábamos: sus misiones de equipo se miran en la próxima.
            missions = [m for m in missions if m.scope != Challenge.Scope.TEAM]
        missions = [
            m
            for m in missions
            if m.team_id in (None, me.team_id)
            and (me.team_id or m.scope == Challenge.Scope.INDIVIDUAL)
        ]
        return cls(org, me, [m for m in locked if m.is_active], missions, occurred_at)

    def touch(self, member: Member) -> None:
        self._touched[member.id] = member

    def notify(self, topic: str, data: dict) -> None:
        self._notices.append((topic, data))

    def player_data(self, member: Member | None = None) -> dict:
        member = member or self.me
        return {"player": {"id": str(member.id), "name": member.name, "email": member.email}}

    def credit(self, member: Member, kind: str, points: int, reason: str, rule=None):
        xp, coins = max(points, -member.xp), max(points, -member.coins)
        member.xp += xp
        member.coins += coins
        self.touch(member)
        return LedgerEntry.objects.create(
            org=self.org,
            member=member,
            kind=kind,
            xp=xp,
            coins=coins,
            reason=reason,
            event=self.event,
            rule=rule,
            occurred_at=self.occurred_at,
        )

    def settle(self) -> None:
        """Láminas y luego misiones; se repite porque sus premios también son XP."""
        pending_badges = self._pending_badges()
        pending_missions = self._pending_missions()
        while self._earn_badges(pending_badges) or self._complete_missions(pending_missions):
            pass

    def _is_relevant(self, item) -> bool:
        """Sólo se mide lo que esta jugada pudo mover."""
        if item.metric in (Metric.XP, Metric.STREAK):
            return True
        return self.event is not None and item.event_type in ("", self.event.type)

    def _pending_badges(self) -> list[Badge]:
        badges = Badge.objects.filter(org=self.org, is_active=True).exclude(earned__member=self.me)
        return [b for b in badges.order_by("threshold", "id") if self._is_relevant(b)]

    def _pending_missions(self) -> list[Challenge]:
        missions = [m for m in self.missions if self._is_relevant(m)]
        if not missions:
            return []
        done = set()

        for completion in ChallengeCompletion.objects.filter(challenge__in=missions).filter(
            Q(member__in=self.teammates) | Q(team_id=self.me.team_id, team__isnull=False)
        ):
            self._rewarded.add((completion.challenge_id, completion.member_id))
            if completion.team_id == self.me.team_id or completion.member_id == self.me.id:
                done.add((completion.challenge_id, completion.team_id))
        return [
            m
            for m in missions
            if (m.id, self.me.team_id if m.scope == Challenge.Scope.TEAM else None) not in done
        ]

    def _earn_badges(self, pending: list[Badge]) -> bool:
        if not pending:
            return False
        if self._badge_values is None:
            self._badge_values = badge_values(self.me, pending)
        earned = []
        for badge in pending:
            if badge.metric == Metric.XP:
                value = self.me.xp
            else:
                value = self._badge_values[badge.id]
            if value >= badge.threshold:
                earned.append(badge)
        for badge in earned:
            pending.remove(badge)
            MemberBadge.objects.create(member=self.me, badge=badge)
            self.credit(
                self.me, LedgerEntry.Kind.BADGE, badge.bonus_points, f"Lámina: {badge.name}"
            )
            self.badges.append(badge.name)
            self.notify(
                "badge.earned",
                {
                    **self.player_data(),
                    "badge": {"id": str(badge.id), "name": badge.name, "rarity": badge.rarity},
                    "points": badge.bonus_points,
                },
            )
        return bool(earned)

    def _complete_missions(self, pending: list[Challenge]) -> bool:
        if not pending:
            return False
        values = challenge_values(self.me, pending)
        reached = [m for m in pending if values[m.id] >= m.target]
        for mission in reached:
            pending.remove(mission)
            is_team = mission.scope == Challenge.Scope.TEAM
            winners = [
                m
                for m in (self.teammates if is_team else [self.me])
                if (mission.id, m.id) not in self._rewarded
            ]
            ChallengeCompletion.objects.bulk_create(
                ChallengeCompletion(
                    challenge=mission, member=m, team_id=self.me.team_id if is_team else None
                )
                for m in winners
            )
            for winner in winners:
                self.credit(
                    winner,
                    LedgerEntry.Kind.CHALLENGE,
                    mission.reward_points,
                    f"Misión: {mission.title}",
                )
            self.challenges.append(mission.title)
            self.notify(
                "challenge.completed",
                {
                    "challenge": {
                        "id": str(mission.id),
                        "title": mission.title,
                        "scope": mission.scope,
                    },
                    "points": mission.reward_points,
                    "team_id": str(self.me.team_id) if is_team else None,
                    "players": [self.player_data(m)["player"] for m in winners],
                },
            )
        return bool(reached)

    def finish(self) -> None:
        for member in self._touched.values():
            member.save(
                update_fields=["xp", "coins", "streak_days", "best_streak", "last_active_on"]
            )
            level = level_for(member.xp)
            if level.number > self._levels[member.id]:
                self.notify(
                    "level.up",
                    {
                        **self.player_data(member),
                        "level": {"number": level.number, "name": level.name},
                        "xp": member.xp,
                    },
                )
        _announce_on_commit(self.org, self._notices, self.occurred_at)
        _dispatch_on_commit(self.org, self._notices)


# --- Canjes ------------------------------------------------------------------------------------


def redeem(member: Member, reward: Reward) -> Redemption:
    with transaction.atomic():
        me = _lock_member(member.pk)
        prize = Reward.objects.select_for_update(no_key=True).filter(pk=reward.pk, org_id=me.org_id)
        reward = prize.first()
        if reward is None or not me.is_active:
            raise GameError(404, "No encontramos ese premio.")
        if not reward.is_active:
            raise GameError(409, "Ese premio ya no está disponible.")
        if reward.stock == 0:
            raise GameError(409, "Ese premio se agotó. Elige otro o consulta con tu líder.")
        if me.coins < reward.cost:
            missing = reward.cost - me.coins
            raise GameError(409, f"Te faltan {missing} monedas para este premio.")
        if reward.stock is not None:
            reward.stock -= 1
            reward.save(update_fields=["stock"])
        redemption = Redemption.objects.create(reward=reward, member=me, cost=reward.cost)
        _move_coins(me, LedgerEntry.Kind.REDEMPTION, -reward.cost, f"Canje: {reward.name}")
        _dispatch_on_commit(
            me.org,
            [
                (
                    "reward.redeemed",
                    {
                        "redemption_id": str(redemption.id),
                        "player": {"id": str(me.id), "name": me.name, "email": me.email},
                        "reward": {"id": str(reward.id), "name": reward.name},
                        "cost": reward.cost,
                    },
                )
            ],
        )
    member.coins = me.coins
    return redemption


def resolve_redemption(redemption: Redemption, by: Member, status: str) -> Redemption:
    """Entrega o rechaza un canje pendiente. Rechazarlo devuelve monedas y existencias."""
    if status not in (Redemption.Status.DELIVERED, Redemption.Status.REJECTED):
        raise GameError(422, "Un canje sólo se puede entregar o rechazar.")
    with transaction.atomic():
        redemption = (
            Redemption.objects.select_for_update(no_key=True)
            .filter(pk=redemption.pk, member__org_id=by.org_id)
            .first()
        )
        if redemption is None:
            raise GameError(404, "No encontramos ese canje.")
        if redemption.status != Redemption.Status.PENDING:
            raise GameError(409, "Ese canje ya fue resuelto.")
        redemption.status = status
        redemption.resolved_at = timezone.now()
        redemption.resolved_by = by
        redemption.save(update_fields=["status", "resolved_at", "resolved_by"])
        if status == Redemption.Status.REJECTED:
            me = _lock_member(redemption.member_id)
            Reward.objects.filter(pk=redemption.reward_id, stock__isnull=False).update(
                stock=F("stock") + 1
            )
            reason = f"Devolución: {redemption.reward.name}"
            _move_coins(me, LedgerEntry.Kind.REFUND, redemption.cost, reason)
        data = {
            "player": {"id": str(redemption.member_id)},
            "reward": redemption.reward.name,
            "cost": redemption.cost,
            "status": status,
        }
        _announce_on_commit(by.org, [("reward.resolved", data)])
    return redemption


def _lock_member(pk) -> Member:
    member = Member.objects.select_for_update(no_key=True).filter(pk=pk).first()
    if member is None:
        raise GameError(404, "Esa persona ya no está en tu equipo.")
    return member


def _move_coins(member: Member, kind: str, coins: int, reason: str) -> None:
    member.coins += coins
    member.save(update_fields=["coins"])
    LedgerEntry.objects.create(
        org_id=member.org_id,
        member=member,
        kind=kind,
        coins=coins,
        reason=reason,
        occurred_at=timezone.now(),
    )


# --- Avisos y limpieza de datos ----------------------------------------------------------------


def _dispatch_on_commit(org: Organization, notices: Iterable[tuple[str, dict]]) -> None:
    for topic, data in notices:
        transaction.on_commit(partial(_dispatch, org, topic, data))


def _announce_on_commit(org, notices: list[tuple[str, dict]], occurred_at=None) -> None:
    """Avisos a la persona en su celular; los de `_dispatch` van a los sistemas del cliente."""
    transaction.on_commit(partial(_announce, org, notices, occurred_at))


def _announce(org: Organization, notices: list, occurred_at: datetime | None) -> None:
    try:
        from integrations.telegram import announce

        announce(org, notices, occurred_at)
    except Exception:
        logger.exception("No se pudo avisar por Telegram en la organización %s", org.id)


def _dispatch(org: Organization, topic: str, data: dict) -> None:
    try:
        from integrations.webhooks import dispatch

        dispatch(org, topic, data)
    except Exception:
        logger.exception("No se pudo avisar %s de la organización %s", topic, org.id)


def _event_data(event: Event) -> dict:
    return {
        "event": {
            "id": str(event.id),
            "type": event.type,
            "external_id": event.external_id,
            "title": event.title,
            "amount": None if event.amount is None else float(event.amount),
            "occurred_at": event.occurred_at.isoformat(),
        }
    }


def _clean_text(value: Any) -> str:
    return str(value or "").replace("\x00", "").strip()


def _clean_amount(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or not 0 <= amount < Decimal(10) ** 13:
            raise InvalidOperation
        return amount.quantize(Decimal("0.01"), ROUND_HALF_UP)
    except InvalidOperation:
        raise GameError(422, "El monto debe ser un número positivo.") from None


def _clean_moment(org: Organization, moment: datetime | None) -> datetime:
    now = timezone.now()
    if moment is None:
        return now
    if timezone.is_naive(moment):
        moment = moment.replace(tzinfo=clock.org_tz(org))
    if moment > now + CLOCK_SKEW:
        raise GameError(422, "La fecha del evento está en el futuro.")
    if moment < now - MAX_AGE:
        raise GameError(422, "El evento tiene más de 30 días y ya no suma.")
    return min(moment, now)


def _clean_json(value: Any) -> Any:
    """Deja sólo lo que Postgres acepta en jsonb (sin NUL ni NaN)."""
    if isinstance(value, dict):
        return {_clean_json(str(k)): _clean_json(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_clean_json(v) for v in value]
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, float) and not isfinite(value):
        return None
    if value is None or isinstance(value, bool | int | float):
        return value
    return str(value)
