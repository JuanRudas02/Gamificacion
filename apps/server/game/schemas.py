"""Formas de entrada y salida del juego (espejo de types.ts)."""

import re
from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID

from ninja import Schema
from pydantic import Field, field_validator, model_validator

from core.schemas import Input, MemberRowOut, TeamOut, text

Period = Literal["week", "month", "all"]
Metric = Literal["xp", "event_count", "event_amount", "streak"]
Points = Annotated[int, Field(ge=0, le=1_000_000)]
Amount = Annotated[float, Field(ge=0, lt=1e13, allow_inf_nan=False)]
Goal = Annotated[float, Field(gt=0, lt=1e13, allow_inf_nan=False)]

EVENT_TYPE = re.compile(r"[a-z0-9_]+(\.[a-z0-9_]+)+")


def check_event_type(value: str) -> str:
    if value and not EVENT_TYPE.fullmatch(value):
        raise ValueError("El tipo de actividad debe verse como deal.won: minúsculas y puntos")
    return value


# --- Entrada -----------------------------------------------------------------------------------


class RuleIn(Input):
    name: text(120, 1)
    event_type: text(60, 1)
    points: Points = 0
    points_per_1000: Annotated[float, Field(ge=0, lt=1e6, allow_inf_nan=False)] = 0
    max_points: Annotated[int, Field(ge=1, le=1_000_000)] | None = None
    daily_cap: Annotated[int, Field(ge=1, le=10_000)] | None = None
    min_amount: Amount | None = None
    is_active: bool = True

    _type = field_validator("event_type")(check_event_type)

    @model_validator(mode="after")
    def gives_points(self):
        if not self.points and not self.points_per_1000:
            raise ValueError("La regla debe dar puntos fijos o puntos por monto")
        return self


class ChallengeIn(Input):
    title: text(120, 1)
    description: text(400) = ""
    scope: Literal["individual", "team"] = "individual"
    team_id: UUID | None = None
    metric: Literal["xp", "event_count", "event_amount"]
    event_type: text(60) = ""
    target: Goal
    reward_points: Points = 0
    starts_at: datetime
    ends_at: datetime

    _type = field_validator("event_type")(check_event_type)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def aware(cls, value: datetime) -> datetime:
        return value if value.tzinfo else value.replace(tzinfo=UTC)

    @model_validator(mode="after")
    def coherent(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("La misión debe terminar después de empezar")
        if self.metric == "xp":
            self.event_type = ""
        return self


class BadgeIn(Input):
    name: text(80, 1)
    description: text(240) = ""
    icon: text(40, 1) = "trophy"
    rarity: Literal["common", "rare", "legendary"] = "common"
    metric: Metric
    event_type: text(60) = ""
    threshold: Goal
    bonus_points: Points = 0
    is_active: bool = True

    _type = field_validator("event_type")(check_event_type)

    @model_validator(mode="after")
    def coherent(self):
        if self.metric in ("xp", "streak"):
            self.event_type = ""
        return self


class RewardIn(Input):
    name: text(120, 1)
    description: text(300) = ""
    icon: text(40, 1) = "gift"
    cost: Annotated[int, Field(ge=1, le=100_000_000)]
    stock: Annotated[int, Field(ge=0, le=1_000_000)] | None = None
    is_active: bool = True


class ManualEventIn(Input):
    member_id: UUID
    type: text(60, 1)
    title: text(200) = ""
    amount: Amount | None = None

    _type = field_validator("type")(check_event_type)


class AdjustIn(Input):
    points: Annotated[int, Field(ge=-1_000_000, le=1_000_000)]
    reason: text(240, 1)

    @field_validator("points")
    @classmethod
    def not_zero(cls, value: int) -> int:
        if value == 0:
            raise ValueError("Los puntos no pueden ser cero")
        return value


# --- Salida ------------------------------------------------------------------------------------


class LevelOut(Schema):
    number: int
    name: str
    min_xp: int
    next_xp: int | None
    progress: float


class PlayerRef(Schema):
    id: UUID
    name: str
    team_id: UUID | None
    team_name: str | None
    team_color: str | None
    level: int


class RuleOut(Schema):
    id: UUID
    name: str
    event_type: str
    points: int
    points_per_1000: float
    max_points: int | None
    daily_cap: int | None
    min_amount: float | None
    is_active: bool


class BadgeOut(Schema):
    id: UUID
    name: str
    description: str
    icon: str
    rarity: str
    metric: str
    event_type: str
    threshold: float
    bonus_points: int
    is_active: bool
    earned_at: datetime | None
    progress: float
    earned_count: int


class ChallengeOut(Schema):
    id: UUID
    title: str
    description: str
    scope: str
    team_id: UUID | None
    team_name: str | None
    metric: str
    event_type: str
    target: float
    reward_points: int
    starts_at: datetime
    ends_at: datetime
    status: str
    current: float
    progress: float
    completed: bool
    completed_count: int


class FeedItem(Schema):
    id: UUID
    kind: str
    player: PlayerRef
    xp: int
    reason: str
    event_type: str | None
    title: str | None
    amount: float | None
    occurred_at: datetime


class DayXp(Schema):
    date: date
    xp: int


class DashboardOut(Schema):
    xp: int
    coins: int
    level: LevelOut
    streak_days: int
    best_streak: int
    active_today: bool
    rank_week: int | None
    player_count: int
    xp_week: int
    xp_to_next_rank: int | None
    last_7_days: list[DayXp]
    challenges: list[ChallengeOut]
    recent_badges: list[BadgeOut]


class LeaderboardRow(Schema):
    rank: int
    player: PlayerRef
    xp: int
    streak_days: int
    deals_won: int
    amount_won: float
    is_me: bool


class TeamLeaderboardRow(Schema):
    rank: int
    team: TeamOut
    xp: int
    xp_per_member: float


class RewardOut(Schema):
    id: UUID
    name: str
    description: str
    icon: str
    cost: int
    stock: int | None
    is_active: bool


class RedemptionOut(Schema):
    id: UUID
    reward: RewardOut
    player: PlayerRef
    cost: int
    status: str
    created_at: datetime
    resolved_at: datetime | None


class EventRow(Schema):
    id: UUID
    source: str
    external_id: str
    type: str
    player: PlayerRef | None
    player_email: str
    title: str
    amount: float | None
    status: str
    points: int
    occurred_at: datetime


class EventResultOut(Schema):
    id: UUID
    status: str
    duplicate: bool
    points: int
    badges: list[str]
    challenges: list[str]


class DayActivity(Schema):
    date: date
    events: int
    xp: int


class InsightsOut(Schema):
    active_players: int
    player_count: int
    events_30d: int
    unmatched_30d: int
    amount_won_30d: float
    amount_won_prev_30d: float
    deals_won_30d: int
    deals_won_prev_30d: int
    daily: list[DayActivity]
    at_risk: list[MemberRowOut]
