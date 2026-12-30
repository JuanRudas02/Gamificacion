"""Cuánto lleva alguien en cada lámina y misión, en un número fijo de consultas."""

from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from django.db.models import Count, Q, Sum

from game.models import Badge, Challenge, Event, LedgerEntry, Metric


def badge_values(member, badges: Iterable[Badge]) -> dict[Any, Decimal | int]:
    """Valor actual por lámina. A lo sumo una consulta."""
    badges = list(badges)
    by_type: dict[str, tuple[int, Decimal]] = {}
    if any(b.metric in (Metric.EVENT_COUNT, Metric.EVENT_AMOUNT) for b in badges):
        rows = Event.objects.filter(member=member).values_list("type")
        for type_, count, total in rows.annotate(Count("id"), Sum("amount")).order_by():
            by_type[type_] = (count, total or Decimal(0))

    def value(badge: Badge):
        if badge.metric == Metric.XP:
            return member.xp
        if badge.metric == Metric.STREAK:
            return member.best_streak
        position = 0 if badge.metric == Metric.EVENT_COUNT else 1
        if badge.event_type:
            return by_type.get(badge.event_type, (0, Decimal(0)))[position]
        return sum(row[position] for row in by_type.values())

    return {b.id: value(b) for b in badges}


def challenge_values(member, challenges: Iterable[Challenge]) -> dict[Any, Decimal | int]:
    """Avance por misión (mío o del equipo que la juega). A lo sumo dos consultas."""
    challenges = list(challenges)
    values: dict[Any, Decimal | int] = {c.id: 0 for c in challenges}
    plans: dict[Any, dict[str, Any]] = {LedgerEntry: {}, Event: {}}
    aliases = {}
    teams = set()
    for index, challenge in enumerate(challenges):
        if challenge.scope == Challenge.Scope.TEAM:
            team_id = challenge.team_id or member.team_id
            if team_id is None:
                continue
            teams.add(team_id)
            who = Q(member__team_id=team_id)
        else:
            who = Q(member_id=member.id)
        window = Q(occurred_at__gte=challenge.starts_at, occurred_at__lt=challenge.ends_at)
        alias = f"c{index}"
        aliases[alias] = challenge.id
        if challenge.metric == Metric.XP:
            plans[LedgerEntry][alias] = Sum("xp", filter=who & window)
            continue
        if challenge.event_type:
            window &= Q(type=challenge.event_type)
        measure = Count("id", filter=who & window)
        if challenge.metric == Metric.EVENT_AMOUNT:
            measure = Sum("amount", filter=who & window)
        plans[Event][alias] = measure

    people = Q(member_id=member.id)
    if teams:
        people |= Q(member__team_id__in=teams)
    since = min((c.starts_at for c in challenges), default=None)
    for model, aggregates in plans.items():
        if not aggregates:
            continue
        rows = model.objects.filter(people, org_id=member.org_id, occurred_at__gte=since)
        for alias, total in rows.aggregate(**aggregates).items():
            values[aliases[alias]] = total or 0
    return values
