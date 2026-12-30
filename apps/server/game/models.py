"""Motor de juego: eventos, reglas, puntos, misiones, insignias y recompensas."""

from django.db import models

from core.models import BaseModel, Member, Organization, Team


class Rule(BaseModel):
    """Cuando llega `event_type`, el jugador gana `points` + amount * points_per_1000 / 1000."""

    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="rules")
    name = models.CharField(max_length=120)
    event_type = models.CharField(max_length=60)  # p. ej. deal.won, call.logged
    points = models.PositiveIntegerField(default=0)
    points_per_1000 = models.DecimalField(max_digits=10, decimal_places=4, default=0)
    max_points = models.PositiveIntegerField(null=True, blank=True)  # tope por evento
    daily_cap = models.PositiveIntegerField(null=True, blank=True)  # veces por día y jugador
    min_amount = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        indexes = [models.Index(fields=["org", "event_type", "is_active"])]


class Event(BaseModel):
    """Todo lo que entra (CRM, API, manual). Idempotente por (org, source, external_id)."""

    class Status(models.TextChoices):
        SCORED = "scored"  # dio puntos
        NO_RULE = "no_rule"  # jugador hallado, ninguna regla aplicó
        UNMATCHED = "unmatched"  # nadie con ese correo

    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="events")
    source = models.CharField(max_length=30)  # api | hubspot | pipedrive | manual | demo
    external_id = models.CharField(max_length=200)
    type = models.CharField(max_length=60)
    member = models.ForeignKey(Member, null=True, blank=True, on_delete=models.SET_NULL)
    player_email = models.EmailField(blank=True)
    title = models.CharField(max_length=200, blank=True)  # "Contrato Alpina"
    amount = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    occurred_at = models.DateTimeField()
    payload = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["org", "source", "external_id"], name="event_idempotency"
            )
        ]
        indexes = [
            models.Index(fields=["org", "-occurred_at"]),
            models.Index(fields=["member", "type", "occurred_at"]),
        ]


class LedgerEntry(BaseModel):
    """Libro mayor inmutable. sum(coins) == Member.coins y sum(xp) == Member.xp."""

    class Kind(models.TextChoices):
        RULE = "rule"
        CHALLENGE = "challenge"
        BADGE = "badge"
        ADJUSTMENT = "adjustment"
        REDEMPTION = "redemption"
        REFUND = "refund"

    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="ledger")
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="ledger")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    xp = models.IntegerField(default=0)
    coins = models.IntegerField(default=0)
    reason = models.CharField(max_length=240)
    event = models.ForeignKey(Event, null=True, blank=True, on_delete=models.SET_NULL)
    rule = models.ForeignKey(Rule, null=True, blank=True, on_delete=models.SET_NULL)
    occurred_at = models.DateTimeField()

    class Meta:
        indexes = [
            models.Index(fields=["org", "-occurred_at"]),
            models.Index(fields=["org", "-created_at"]),  # el muro consulta cada pocos segundos
            models.Index(fields=["member", "-occurred_at"]),
        ]


class Metric(models.TextChoices):
    """Qué mide una misión o insignia."""

    XP = "xp"  # XP ganada
    EVENT_COUNT = "event_count"  # número de eventos `event_type`
    EVENT_AMOUNT = "event_amount"  # suma de `amount` de esos eventos
    STREAK = "streak"  # días de racha (sólo insignias)


class Challenge(BaseModel):
    """Misión. scope=individual: cada quien contra la meta. scope=team: suma del equipo."""

    class Scope(models.TextChoices):
        INDIVIDUAL = "individual"
        TEAM = "team"

    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="challenges")
    title = models.CharField(max_length=120)
    description = models.CharField(max_length=400, blank=True)
    scope = models.CharField(max_length=10, choices=Scope.choices, default=Scope.INDIVIDUAL)
    team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.CASCADE)  # null = todos
    metric = models.CharField(max_length=12, choices=Metric.choices)
    event_type = models.CharField(max_length=60, blank=True)
    target = models.DecimalField(max_digits=16, decimal_places=2)
    reward_points = models.PositiveIntegerField(default=0)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()


class ChallengeCompletion(BaseModel):
    challenge = models.ForeignKey(Challenge, on_delete=models.CASCADE, related_name="completions")
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="completions")
    # Equipo que la cumplió: evita premiar de nuevo si luego entra alguien nuevo.
    team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["challenge", "member"], name="completion_once")
        ]


class Badge(BaseModel):
    """Lámina coleccionable del álbum."""

    class Rarity(models.TextChoices):
        COMMON = "common"
        RARE = "rare"
        LEGENDARY = "legendary"

    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="badges")
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=240, blank=True)
    icon = models.CharField(max_length=40, default="trophy")  # nombre de icono lucide
    rarity = models.CharField(max_length=10, choices=Rarity.choices, default=Rarity.COMMON)
    metric = models.CharField(max_length=12, choices=Metric.choices)
    event_type = models.CharField(max_length=60, blank=True)
    threshold = models.DecimalField(max_digits=16, decimal_places=2)
    bonus_points = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)


class MemberBadge(BaseModel):
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="badges")
    badge = models.ForeignKey(Badge, on_delete=models.CASCADE, related_name="earned")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["member", "badge"], name="badge_once")]


class Reward(BaseModel):
    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="rewards")
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=300, blank=True)
    icon = models.CharField(max_length=40, default="gift")
    cost = models.PositiveIntegerField()
    stock = models.PositiveIntegerField(null=True, blank=True)  # null = ilimitado
    is_active = models.BooleanField(default=True)


class Redemption(BaseModel):
    class Status(models.TextChoices):
        PENDING = "pending"
        DELIVERED = "delivered"
        REJECTED = "rejected"  # devuelve monedas y stock

    # RESTRICT y no PROTECT: un premio con canjes no se borra, pero la organización entera sí.
    reward = models.ForeignKey(Reward, on_delete=models.RESTRICT, related_name="redemptions")
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="redemptions")
    cost = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        Member, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
