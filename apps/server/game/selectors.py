"""Consultas de lectura. Cada función hace un número fijo de consultas, sin importar el tamaño."""

from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db.models import Count, OuterRef, Q, Subquery, Sum
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from core.models import Member, Organization, Team
from game import clock
from game.engine import level_for
from game.models import (
    Badge,
    Challenge,
    ChallengeCompletion,
    Event,
    LedgerEntry,
    MemberBadge,
    Redemption,
)
from game.progress import badge_values, challenge_values

DEAL_WON = "deal.won"
AT_RISK_DAYS = 3
ACTIVE_WINDOW_DAYS = 7
ENDED_CHALLENGES_DAYS = 60

# Juega quien es vendedor o ya sumó algo: un líder que no compite no aparece último con 0 puntos.
PLAYS = Q(is_active=True) & (Q(role=Member.Role.PLAYER) | Q(xp__gt=0))


def player_ref(member: Member) -> dict:
    team = member.team
    return {
        "id": member.id,
        "name": member.name,
        "team_id": member.team_id,
        "team_name": team.name if team else None,
        "team_color": team.color if team else None,
        "level": level_for(member.xp).number,
    }


def member_row(member: Member, today: date) -> dict:
    return {
        "id": member.id,
        "name": member.name,
        "email": member.email,
        "role": member.role,
        "team_id": member.team_id,
        "is_active": member.is_active,
        "has_account": member.user_id is not None,
        "xp": member.xp,
        "coins": member.coins,
        "level": level_for(member.xp).number,
        "streak_days": clock.live_streak(member, today),
        "last_active_on": member.last_active_on,
    }


def teams(org: Organization):
    active = Count("members", filter=Q(members__is_active=True))
    return Team.objects.filter(org=org).annotate(member_count=active).order_by("name")


# --- Ranking -----------------------------------------------------------------------------------


def _period_xp(org: Organization, members: list[Member], since: datetime | None) -> dict:
    if since is None:
        return {m.id: m.xp for m in members}
    rows = LedgerEntry.objects.filter(org=org, occurred_at__gte=since).values_list("member_id")
    return dict(rows.annotate(Sum("xp")).order_by())


def _ranked(rows: list[dict]) -> list[dict]:
    """Ordena por XP; los empates comparten puesto (1, 1, 3)."""
    rows.sort(key=lambda r: -r["xp"])
    for index, row in enumerate(rows):
        tied = index and rows[index - 1]["xp"] == row["xp"]
        row["rank"] = rows[index - 1]["rank"] if tied else index + 1
    return rows


def leaderboard(org: Organization, period: str, *, team_id=None, me: Member | None = None):
    since = clock.period_start(org, period)
    today = clock.local_date(org)
    members = Member.objects.filter(PLAYS, org=org).select_related("team").order_by("name", "id")
    if team_id:
        members = members.filter(team_id=team_id)
    members = list(members)
    xp = _period_xp(org, members, since)

    deals = Event.objects.filter(org=org, type=DEAL_WON, member__isnull=False)
    if since:
        deals = deals.filter(occurred_at__gte=since)
    won = {
        member_id: (count, amount or 0)
        for member_id, count, amount in deals.values_list("member_id")
        .annotate(Count("id"), Sum("amount"))
        .order_by()
    }
    return _ranked(
        [
            {
                "player": player_ref(m),
                "xp": xp.get(m.id, 0),
                "streak_days": clock.live_streak(m, today),
                "deals_won": won.get(m.id, (0, 0))[0],
                "amount_won": won.get(m.id, (0, 0))[1],
                "is_me": me is not None and m.id == me.id,
            }
            for m in members
        ]
    )


def team_leaderboard(org: Organization, period: str) -> list[dict]:
    members = list(Member.objects.filter(org=org, is_active=True, team__isnull=False))
    xp = _period_xp(org, members, clock.period_start(org, period))
    totals: dict = {}
    for member in members:
        totals[member.team_id] = totals.get(member.team_id, 0) + xp.get(member.id, 0)
    return _ranked(
        [
            {
                "team": team,
                "xp": totals.get(team.id, 0),
                "xp_per_member": round(totals.get(team.id, 0) / team.member_count, 1)
                if team.member_count
                else 0,
            }
            for team in teams(org)
        ]
    )


# --- Láminas y misiones ------------------------------------------------------------------------


def _ratio(value, goal) -> float:
    return round(min(1.0, float(value) / float(goal)), 4) if goal else 1.0


def _badge_row(badge: Badge, earned_at, value) -> dict:
    return {
        "id": badge.id,
        "name": badge.name,
        "description": badge.description,
        "icon": badge.icon,
        "rarity": badge.rarity,
        "metric": badge.metric,
        "event_type": badge.event_type,
        "threshold": badge.threshold,
        "bonus_points": badge.bonus_points,
        "is_active": badge.is_active,
        "earned_at": earned_at,
        "progress": 1.0 if earned_at else _ratio(value, badge.threshold),
        "earned_count": badge.earned_count,
    }


def badges(member: Member, *, include_inactive: bool = False, ids=None) -> list[dict]:
    """Álbum de `member`. Las láminas retiradas sólo las ve quien las ganó o quien administra."""
    mine = MemberBadge.objects.filter(member=member, badge=OuterRef("pk")).values("created_at")
    rows = Badge.objects.filter(org_id=member.org_id).annotate(
        earned_count=Count("earned"), earned_at=Subquery(mine[:1])
    )
    if not include_inactive:
        rows = rows.filter(Q(is_active=True) | Q(earned_at__isnull=False))
    if ids is not None:
        rows = rows.filter(pk__in=ids)
    rows = list(rows.order_by("created_at", "threshold", "id"))
    values = badge_values(member, [b for b in rows if not b.earned_at])
    return [_badge_row(b, b.earned_at, values.get(b.id, 0)) for b in rows]


def recent_badges(member: Member, limit: int = 4) -> list[dict]:
    earned = Subquery(
        MemberBadge.objects.filter(badge=OuterRef("badge_id"))
        .order_by()
        .values("badge")
        .annotate(n=Count("id"))
        .values("n")
    )
    rows = MemberBadge.objects.filter(member=member).select_related("badge")
    result = []
    for row in rows.annotate(earned_count=earned).order_by("-created_at")[:limit]:
        row.badge.earned_count = row.earned_count
        result.append(_badge_row(row.badge, row.created_at, 0))
    return result


def challenges(
    member: Member, *, active_only: bool = False, all_teams: bool = False, ids=None
) -> list[dict]:
    """Misiones con mi avance o el del equipo que las juega."""
    now = timezone.now()
    completions = ChallengeCompletion.objects.filter(challenge=OuterRef("pk"))
    mine = Q(member=member)
    if member.team_id:
        mine |= Q(team_id=member.team_id)
    count = completions.order_by().values("challenge").annotate(n=Count("id")).values("n")
    rows = (
        Challenge.objects.filter(org_id=member.org_id)
        .select_related("team")
        .annotate(
            completed_count=Coalesce(Subquery(count), 0),
            completion=Subquery(completions.filter(mine).values("id")[:1]),
        )
    )
    if ids is not None:
        rows = rows.filter(pk__in=ids)
    else:
        rows = rows.filter(ends_at__gt=now - timedelta(days=ENDED_CHALLENGES_DAYS))
        if active_only:
            rows = rows.filter(starts_at__lte=now, ends_at__gt=now)
        if not all_teams:
            rows = rows.filter(Q(team=None) | Q(team_id=member.team_id))
    rows = list(rows)
    values = challenge_values(member, rows)

    result = []
    for c in rows:
        status = "upcoming" if c.starts_at > now else "active" if c.ends_at > now else "ended"
        result.append(
            {
                "id": c.id,
                "title": c.title,
                "description": c.description,
                "scope": c.scope,
                "team_id": c.team_id,
                "team_name": c.team.name if c.team else None,
                "metric": c.metric,
                "event_type": c.event_type,
                "target": c.target,
                "reward_points": c.reward_points,
                "starts_at": c.starts_at,
                "ends_at": c.ends_at,
                "status": status,
                "current": values[c.id],
                "progress": 1.0 if c.completion else _ratio(values[c.id], c.target),
                "completed": c.completion is not None,
                "completed_count": c.completed_count,
            }
        )
    order = {"active": 0, "upcoming": 1, "ended": 2}

    def position(row):
        moment = row["ends_at"].timestamp()
        ended = row["status"] == "ended"
        return order[row["status"]], row["completed"], -moment if ended else moment, str(row["id"])

    return sorted(result, key=position)


# --- Tablero, muro e indicadores ---------------------------------------------------------------


def _daily_xp(entries, org: Organization) -> dict[date, int]:
    day = TruncDate("occurred_at", tzinfo=clock.org_tz(org))
    return dict(entries.annotate(day=day).values_list("day").annotate(Sum("xp")).order_by())


def _last_days(today: date, count: int) -> list[date]:
    return [today - timedelta(days=i) for i in range(count - 1, -1, -1)]


def dashboard(member: Member) -> dict:
    org = member.org
    today = clock.local_date(org)
    week = clock.period_start(org, "week")
    players = list(Member.objects.filter(PLAYS, org=org).only("id", "xp"))
    xp = _period_xp(org, players, week)
    xp_week = xp.get(member.id, 0)
    plays = any(p.id == member.id for p in players)
    ahead = [points for p in players if (points := xp.get(p.id, 0)) > xp_week]

    days = _last_days(today, 7)
    mine = LedgerEntry.objects.filter(member=member, occurred_at__gte=clock.day_start(org, days[0]))
    daily = _daily_xp(mine, org)
    return {
        "xp": member.xp,
        "coins": member.coins,
        "level": level_for(member.xp),
        "streak_days": clock.live_streak(member, today),
        "best_streak": member.best_streak,
        "active_today": member.last_active_on == today,
        "rank_week": len(ahead) + 1 if plays else None,
        "player_count": len(players),
        "xp_week": xp_week,
        "xp_to_next_rank": min(ahead) - xp_week if plays and ahead else None,
        "last_7_days": [{"date": d, "xp": daily.get(d, 0)} for d in days],
        "challenges": challenges(member, active_only=True),
        "recent_badges": recent_badges(member),
    }


def feed(org: Organization, *, after: datetime | None = None, limit: int = 30) -> list[dict]:
    """Muro público: sólo lo que suma. Los descuentos y los canjes son asunto de cada quien."""
    kinds = LedgerEntry.Kind
    entries = LedgerEntry.objects.filter(org=org).filter(
        Q(kind__in=[kinds.BADGE, kinds.CHALLENGE])
        | Q(kind__in=[kinds.RULE, kinds.ADJUSTMENT], xp__gt=0)
    )
    if after:
        entries = entries.filter(created_at__gt=after)
    rows = entries.select_related("member__team", "event").order_by("-created_at", "-id")[:limit]
    result = []
    for entry in rows:
        # Una lámina ganada con una llamada no «es» esa llamada: el detalle va sólo en las reglas.
        event = entry.event if entry.kind == kinds.RULE else None
        result.append(
            {
                "id": entry.id,
                "kind": entry.kind,
                "player": player_ref(entry.member),
                "xp": entry.xp,
                "reason": entry.reason,
                "event_type": event.type if event else None,
                "title": (event.title or None) if event else None,
                "amount": event.amount if event else None,
                "occurred_at": entry.occurred_at,
            }
        )
    return result


def redemption_rows(redemptions) -> list[dict]:
    return [
        {
            "id": r.id,
            "reward": r.reward,
            "player": player_ref(r.member),
            "cost": r.cost,
            "status": r.status,
            "created_at": r.created_at,
            "resolved_at": r.resolved_at,
        }
        for r in redemptions.select_related("reward", "member__team")
    ]


def redemptions(org: Organization, *, member: Member | None = None, status: str | None = None):
    rows = Redemption.objects.filter(member__org=org)
    if member:
        rows = rows.filter(member=member)
    if status:
        rows = rows.filter(status=status)
    return redemption_rows(rows.order_by("-created_at")[:200])


def events(org: Organization, *, status: str | None = None, limit: int = 50) -> list[dict]:
    points = (
        LedgerEntry.objects.filter(event=OuterRef("pk"), kind=LedgerEntry.Kind.RULE)
        .order_by()
        .values("event")
        .annotate(total=Sum("xp"))
        .values("total")
    )
    rows = Event.objects.filter(org=org).select_related("member__team")
    if status:
        rows = rows.filter(status=status)
    return [
        {
            "id": e.id,
            "source": e.source,
            "external_id": e.external_id,
            "type": e.type,
            "player": player_ref(e.member) if e.member else None,
            "player_email": e.player_email,
            "title": e.title,
            "amount": e.amount,
            "status": e.status,
            "points": e.points,
            "occurred_at": e.occurred_at,
        }
        for e in rows.annotate(points=Coalesce(Subquery(points), 0)).order_by(
            "-occurred_at", "-created_at"
        )[:limit]
    ]


def insights(org: Organization) -> dict:
    today = clock.local_date(org)
    days = _last_days(today, 30)
    since = clock.day_start(org, days[0])
    before = clock.day_start(org, days[0] - timedelta(days=30))
    recent, previous = Q(occurred_at__gte=since), Q(occurred_at__lt=since)
    # Los negocios sin dueño reconocido no cuentan: el líder ve lo que ganó su equipo.
    won = Q(type=DEAL_WON, member__isnull=False)

    window = Event.objects.filter(org=org, occurred_at__gte=before)
    totals = window.aggregate(
        events_30d=Count("id", filter=recent),
        unmatched_30d=Count("id", filter=recent & Q(status=Event.Status.UNMATCHED)),
        amount_won_30d=Sum("amount", filter=recent & won),
        amount_won_prev_30d=Sum("amount", filter=previous & won),
        deals_won_30d=Count("id", filter=recent & won),
        deals_won_prev_30d=Count("id", filter=previous & won),
    )
    day = TruncDate("occurred_at", tzinfo=clock.org_tz(org))
    counts = dict(
        window.filter(recent).annotate(day=day).values_list("day").annotate(Count("id")).order_by()
    )
    xp = _daily_xp(LedgerEntry.objects.filter(org=org, occurred_at__gte=since), org)

    players = list(Member.objects.filter(PLAYS, org=org).order_by("name"))
    active_since = today - timedelta(days=ACTIVE_WINDOW_DAYS - 1)
    at_risk = [
        m
        for m in players
        if clock.business_days(m.last_active_on or clock.local_date(org, m.created_at), today)
        >= AT_RISK_DAYS
    ]
    at_risk.sort(key=lambda m: m.last_active_on or date.min)
    return {
        **{key: value or Decimal(0) for key, value in totals.items()},
        "active_players": sum(
            1 for m in players if m.last_active_on and m.last_active_on >= active_since
        ),
        "player_count": len(players),
        "daily": [{"date": d, "events": counts.get(d, 0), "xp": xp.get(d, 0)} for d in days],
        "at_risk": [member_row(m, today) for m in at_risk],
    }
