"""Rutas del juego: `/api/game` para todas las personas y `/api/admin` para el liderazgo."""

import uuid
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from django.db.models import RestrictedError
from django.http import HttpResponse
from ninja import Body, Query, Router
from ninja.errors import HttpError

from core.auth import require_manager, session_auth
from core.models import Member, Team
from core.schemas import MemberRowOut, apply_patch
from game import clock, engine, selectors
from game.models import Badge, Challenge, LedgerEntry, Redemption, Reward, Rule
from game.schemas import (
    AdjustIn,
    BadgeIn,
    BadgeOut,
    ChallengeIn,
    ChallengeOut,
    DashboardOut,
    EventResultOut,
    EventRow,
    FeedItem,
    InsightsOut,
    LeaderboardRow,
    ManualEventIn,
    Period,
    RedemptionOut,
    RewardIn,
    RewardOut,
    RuleIn,
    RuleOut,
    TeamLeaderboardRow,
)

Changes = dict[str, Any]


def manager_auth(request) -> Member | None:
    """Sesión + rol de liderazgo, para que ninguna ruta de `/admin` olvide comprobarlo."""
    member = session_auth(request)
    if member is not None:
        request.auth = member
        require_manager(request)
    return member


game_router = Router(tags=["juego"], auth=session_auth)
admin_router = Router(tags=["administración"], auth=manager_auth)


def in_org(model, request, pk, message: str):
    obj = model.objects.filter(pk=pk, org_id=request.auth.org_id).first()
    if obj is None:
        raise HttpError(404, message)
    return obj


# --- Juego -------------------------------------------------------------------------------------


@game_router.get("/dashboard", response=DashboardOut)
def dashboard(request):
    return selectors.dashboard(request.auth)


@game_router.get("/leaderboard", response=list[LeaderboardRow])
def leaderboard(request, period: Period = "week", team_id: UUID | None = None):
    if team_id:
        in_org(Team, request, team_id, "No encontramos ese equipo.")
    return selectors.leaderboard(request.auth.org, period, team_id=team_id, me=request.auth)


@game_router.get("/leaderboard/teams", response=list[TeamLeaderboardRow])
def team_leaderboard(request, period: Period = "week"):
    return selectors.team_leaderboard(request.auth.org, period)


@game_router.get("/feed", response=list[FeedItem])
def feed(request, after: datetime | None = None, limit: int = Query(30, ge=1, le=100)):
    if after and after.tzinfo is None:
        after = after.replace(tzinfo=clock.org_tz(request.auth.org))
    return selectors.feed(request.auth.org, after=after, limit=limit)


@game_router.get("/challenges", response=list[ChallengeOut])
def challenges(request):
    leads = request.auth.role != Member.Role.PLAYER
    return selectors.challenges(request.auth, all_teams=leads)


@game_router.get("/badges", response=list[BadgeOut])
def badges(request):
    leads = request.auth.role != Member.Role.PLAYER
    return selectors.badges(request.auth, include_inactive=leads)


@game_router.get("/rewards", response=list[RewardOut])
def rewards(request):
    return Reward.objects.filter(org=request.auth.org, is_active=True).order_by("cost", "name")


@game_router.post("/rewards/{reward_id}/redeem", response=RedemptionOut)
def redeem(request, reward_id: UUID):
    reward = in_org(Reward, request, reward_id, "No encontramos ese premio.")
    return _redemption(engine.redeem(request.auth, reward))


@game_router.get("/redemptions", response=list[RedemptionOut])
def my_redemptions(request):
    return selectors.redemptions(request.auth.org, member=request.auth)


def _redemption(redemption: Redemption) -> dict:
    return selectors.redemption_rows(Redemption.objects.filter(pk=redemption.pk))[0]


# --- Reglas, misiones, láminas y premios -------------------------------------------------------


@admin_router.get("/rules", response=list[RuleOut])
def rules(request):
    return Rule.objects.filter(org=request.auth.org).order_by("created_at", "name")


@admin_router.post("/rules", response=RuleOut)
def create_rule(request, data: RuleIn):
    return Rule.objects.create(org=request.auth.org, **data.dict())


@admin_router.patch("/rules/{rule_id}", response=RuleOut)
def update_rule(request, rule_id: UUID, data: Changes = Body(...)):  # noqa: B008
    rule = in_org(Rule, request, rule_id, "No encontramos esa regla.")
    apply_patch(rule, RuleIn, data)
    return rule


@admin_router.delete("/rules/{rule_id}", response={204: None})
def delete_rule(request, rule_id: UUID):
    in_org(Rule, request, rule_id, "No encontramos esa regla.").delete()
    return HttpResponse(status=204)


def _check_team(request, team_id) -> None:
    if team_id:
        in_org(Team, request, team_id, "No encontramos ese equipo.")


def _challenge(request, challenge: Challenge) -> dict:
    return selectors.challenges(request.auth, ids=[challenge.pk])[0]


@admin_router.post("/challenges", response=ChallengeOut)
def create_challenge(request, data: ChallengeIn):
    _check_team(request, data.team_id)
    return _challenge(request, Challenge.objects.create(org=request.auth.org, **data.dict()))


@admin_router.patch("/challenges/{challenge_id}", response=ChallengeOut)
def update_challenge(request, challenge_id: UUID, data: Changes = Body(...)):  # noqa: B008
    challenge = in_org(Challenge, request, challenge_id, "No encontramos esa misión.")
    changed = apply_patch(challenge, ChallengeIn, data, save=False)
    _check_team(request, changed.get("team_id"))
    if changed:
        challenge.save(update_fields=list(changed))
    return _challenge(request, challenge)


@admin_router.delete("/challenges/{challenge_id}", response={204: None})
def delete_challenge(request, challenge_id: UUID):
    in_org(Challenge, request, challenge_id, "No encontramos esa misión.").delete()
    return HttpResponse(status=204)


def _badge(request, badge: Badge) -> dict:
    return selectors.badges(request.auth, include_inactive=True, ids=[badge.pk])[0]


@admin_router.post("/badges", response=BadgeOut)
def create_badge(request, data: BadgeIn):
    return _badge(request, Badge.objects.create(org=request.auth.org, **data.dict()))


@admin_router.patch("/badges/{badge_id}", response=BadgeOut)
def update_badge(request, badge_id: UUID, data: Changes = Body(...)):  # noqa: B008
    badge = in_org(Badge, request, badge_id, "No encontramos esa lámina.")
    apply_patch(badge, BadgeIn, data)
    return _badge(request, badge)


@admin_router.delete("/badges/{badge_id}", response={204: None})
def delete_badge(request, badge_id: UUID):
    in_org(Badge, request, badge_id, "No encontramos esa lámina.").delete()
    return HttpResponse(status=204)


@admin_router.get("/rewards", response=list[RewardOut])
def all_rewards(request):
    return Reward.objects.filter(org=request.auth.org).order_by("cost", "name")


@admin_router.post("/rewards", response=RewardOut)
def create_reward(request, data: RewardIn):
    return Reward.objects.create(org=request.auth.org, **data.dict())


@admin_router.patch("/rewards/{reward_id}", response=RewardOut)
def update_reward(request, reward_id: UUID, data: Changes = Body(...)):  # noqa: B008
    reward = in_org(Reward, request, reward_id, "No encontramos ese premio.")
    apply_patch(reward, RewardIn, data)
    return reward


@admin_router.delete("/rewards/{reward_id}", response={204: None})
def delete_reward(request, reward_id: UUID):
    reward = in_org(Reward, request, reward_id, "No encontramos ese premio.")
    try:
        reward.delete()
    except RestrictedError:
        raise HttpError(
            409, "Este premio ya tiene canjes y no se puede borrar. Desactívalo para ocultarlo."
        ) from None
    return HttpResponse(status=204)


# --- Canjes, eventos y ajustes -----------------------------------------------------------------


@admin_router.get("/redemptions", response=list[RedemptionOut])
def all_redemptions(request, status: Literal["pending", "delivered", "rejected"] | None = None):
    return selectors.redemptions(request.auth.org, status=status)


def _resolve(request, redemption_id: UUID, status: str) -> dict:
    redemption = Redemption.objects.filter(
        pk=redemption_id, member__org_id=request.auth.org_id
    ).first()
    if redemption is None:
        raise HttpError(404, "No encontramos ese canje.")
    return _redemption(engine.resolve_redemption(redemption, request.auth, status))


@admin_router.post("/redemptions/{redemption_id}/deliver", response=RedemptionOut)
def deliver_redemption(request, redemption_id: UUID):
    return _resolve(request, redemption_id, Redemption.Status.DELIVERED)


@admin_router.post("/redemptions/{redemption_id}/reject", response=RedemptionOut)
def reject_redemption(request, redemption_id: UUID):
    return _resolve(request, redemption_id, Redemption.Status.REJECTED)


@admin_router.get("/events", response=list[EventRow])
def events(
    request,
    status: Literal["scored", "no_rule", "unmatched"] | None = None,
    limit: int = Query(50, ge=1, le=200),
):
    return selectors.events(request.auth.org, status=status, limit=limit)


def _active_member(request, member_id: UUID) -> Member:
    member = in_org(Member, request, member_id, "No encontramos a esa persona.")
    if not member.is_active:
        raise HttpError(409, "Esa persona está desactivada. Actívala para darle puntos.")
    return member


@admin_router.post("/events", response=EventResultOut)
def create_event(request, data: ManualEventIn):
    return engine.ingest_event(
        request.auth.org,
        type=data.type,
        source="manual",
        external_id=str(uuid.uuid4()),
        member=_active_member(request, data.member_id),
        title=data.title,
        amount=data.amount,
        payload={"registered_by": str(request.auth.id)},
    )


@admin_router.post("/members/{member_id}/adjust", response=MemberRowOut)
def adjust(request, member_id: UUID, data: AdjustIn):
    member = _active_member(request, member_id)
    engine.award(member, kind=LedgerEntry.Kind.ADJUSTMENT, points=data.points, reason=data.reason)
    return selectors.member_row(member, clock.local_date(request.auth.org))


@admin_router.get("/insights", response=InsightsOut)
def insights(request):
    return selectors.insights(request.auth.org)
