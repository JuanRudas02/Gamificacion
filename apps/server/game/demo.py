"""Organización de demostración: un equipo ficticio con su historia ya jugada.

Se simula en memoria con las mismas reglas del motor y se guarda con `bulk_create`: contra Supabase
cada viaje cuesta, así que el número de consultas es fijo (unas 25) sin importar la actividad.
"""

import random
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from math import ceil

from django.db import transaction
from django.db.models import Case, DateTimeField, F, Value, When
from django.utils import timezone

from core.models import Member, Organization, Team, User
from game import clock, defaults
from game.engine import rule_points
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

HISTORY_DAYS = 30

TEAMS = [("Halcones", "#0A4D52"), ("Jaguares", "#F4502A"), ("Cóndores", "#FFC21A")]


@dataclass(frozen=True)
class Persona:
    name: str
    team: int
    role: str = Member.Role.PLAYER
    energy: float = 1.0  # cuánta actividad registra
    skill: float = 1.0  # cuántos negocios cierra
    quiet_days: int = 0  # días hábiles que lleva sin aparecer


PEOPLE = [
    Persona("Laura Méndez", 0, Member.Role.OWNER, 1.05, 1.2),
    Persona("Andrés Quintero", 1, Member.Role.MANAGER, 0.6, 0.8),
    Persona("Valentina Ríos", 0, energy=1.35, skill=1.6),
    Persona("Santiago Pardo", 0, energy=0.9, skill=0.9),
    Persona("Camila Ospina", 0, energy=0.75, skill=0.7),
    Persona("Mateo Villalba", 1, energy=1.25, skill=1.3),
    Persona("Daniela Cuéllar", 1, energy=1.0, skill=1.1),
    Persona("Julián Barrera", 1, energy=0.8, skill=0.6, quiet_days=4),
    Persona("Sofía Arango", 2, energy=1.15, skill=1.4),
    Persona("Nicolás Duarte", 2, energy=0.95, skill=0.9),
    Persona("Mariana Tovar", 2, energy=0.85, skill=1.0),
    Persona("Tomás Echeverri", 2, energy=0.6, skill=0.5, quiet_days=6),
]

# Empresas inventadas.
CLIENTS = [
    "Ferretería El Tornillo Feliz", "Panadería Trigal del Sur", "Clínica Dental Sonríe Más",
    "Transportes Ruta Clara", "Hotel Mirador del Lago", "Colegio Semillas del Valle",
    "Textiles Hilo Fino", "Café Monte Alto", "Constructora Tres Vigas", "Droguería La Esquina Sana",
    "Muebles Roble Nuevo", "Agencia Viento a Favor", "Lácteos Vega Verde", "Óptica Buen Enfoque",
    "Gimnasio Paso Firme", "Imprenta Tinta Viva", "Vivero Hoja Ancha", "Taller Motor y Medio",
]  # fmt: skip

# tipo de evento, promedio diario, título
ROUTINE = [
    ("call.logged", 4.6, "Llamada con {}"),
    ("email.sent", 3.0, "Correo a {}"),
    ("lead.created", 0.7, "{}"),
    ("meeting.booked", 0.75, "Reunión con {}"),
    ("meeting.held", 0.6, "Reunión con {}"),
    ("proposal.sent", 0.35, "Propuesta para {}"),
]
DEALS_PER_DAY = 0.2


@dataclass
class Story:
    """Todo lo que se va a guardar, todavía en memoria."""

    org: Organization
    now: datetime
    rng: random.Random
    events: list[Event] = field(default_factory=list)
    ledger: list[LedgerEntry] = field(default_factory=list)
    earned: list[MemberBadge] = field(default_factory=list)
    completions: list[ChallengeCompletion] = field(default_factory=list)
    redemptions: list[Redemption] = field(default_factory=list)
    # Fecha real de cada fila: `bulk_create` pisa `created_at` con la hora de guardado.
    moments: dict[str, dict] = field(default_factory=lambda: defaultdict(dict))

    def post(self, member, kind, points, reason, when, *, xp=None, **links) -> None:
        xp = points if xp is None else xp
        member.xp += xp
        member.coins += points
        self.ledger.append(
            LedgerEntry(
                org=self.org,
                member=member,
                kind=kind,
                xp=xp,
                coins=points,
                reason=reason,
                occurred_at=when,
                **links,
            )
        )


def create_demo_org(
    *, email: str | None = None, password: str | None = None, expires: bool = True
) -> Member:
    """Crea la organización y devuelve a su dueña, que también juega.

    Con `expires` la borra el cron pasadas 24 horas (`integrations.cron`).
    """
    now = timezone.now()
    org = Organization(name="Comercial Andina (demo)", is_demo=expires)
    teams = [Team(org=org, name=name, color=color) for name, color in TEAMS]
    email = email or f"demo-{uuid.uuid4().hex[:16]}@demo.racha.app"
    user = User(email=email)
    if password:
        user.set_password(password)
    else:
        user.set_unusable_password()
    members = []
    for persona in PEOPLE:
        is_owner = persona.role == Member.Role.OWNER
        members.append(
            Member(
                org=org,
                user=user if is_owner else None,
                team=teams[persona.team],
                name=persona.name,
                email=email if is_owner else _email(persona.name),
                role=persona.role,
            )
        )

    story = Story(org, now, random.Random(20))
    rules, badges = defaults.default_rules(org), defaults.default_badges(org)
    _simulate_activity(story, members)
    _score(story, rules, badges)
    owner = members[0]
    challenges = _challenges(story, members)
    _award_xp_badges(story, members, badges)
    rewards = defaults.default_rewards(org)
    _redeem(story, members, rewards)

    with transaction.atomic():
        user.save(force_insert=True)
        org.save(force_insert=True)
        Team.objects.bulk_create(teams)
        Member.objects.bulk_create(members)
        Rule.objects.bulk_create(rules)
        Badge.objects.bulk_create(badges)
        Challenge.objects.bulk_create(challenges)
        Reward.objects.bulk_create(rewards)
        Event.objects.bulk_create(story.events)
        LedgerEntry.objects.bulk_create(story.ledger)
        MemberBadge.objects.bulk_create(story.earned)
        ChallengeCompletion.objects.bulk_create(story.completions)
        Redemption.objects.bulk_create(story.redemptions)
        _backdate(story)
    return owner


def _email(name: str) -> str:
    plain = name.lower().translate(str.maketrans("áéíóúñ", "aeioun"))
    return f"{plain.replace(' ', '.')}@demo.racha.app"


# --- Simulación --------------------------------------------------------------------------------


def _simulate_activity(story: Story, members: list[Member]) -> None:
    org, rng, today = story.org, story.rng, clock.local_date(story.org, story.now)

    def add(member, type_, title, when, amount=None):
        story.events.append(
            Event(
                org=org,
                source="demo",
                external_id=f"demo-{len(story.events) + 1}",
                type=type_,
                member=member,
                player_email=member.email if member else "ventas.antiguo@demo.racha.app",
                title=title.format(rng.choice(CLIENTS)),
                amount=amount,
                occurred_at=when,
                status=Event.Status.UNMATCHED if member is None else Event.Status.NO_RULE,
            )
        )

    def deal(member, when):
        amount = Decimal(rng.randint(6, 58)) * 1_000_000
        add(member, "deal.won", "Contrato {}", when, amount)

    for persona, member in zip(PEOPLE, members, strict=True):
        for back in range(HISTORY_DAYS * 2, 0, -1):
            day = today - timedelta(days=back)
            if not clock.is_business_day(day):
                continue
            if persona.quiet_days and clock.business_days(day, today) < persona.quiet_days:
                continue
            start = clock.day_start(org, day)

            def moment(start=start):
                return start + timedelta(
                    minutes=rng.randint(8 * 60, 18 * 60), seconds=rng.random() * 60
                )

            if back >= HISTORY_DAYS:
                # Del mes anterior sólo quedan los negocios: dan la comparación del resumen.
                if rng.random() < DEALS_PER_DAY * persona.skill * 0.8:
                    deal(member, moment())
                continue
            # La dueña no falla en la última semana: su racha se ve viva al entrar.
            on_duty = back <= 9 and persona.role == Member.Role.OWNER
            if not on_duty and rng.random() < 0.06:
                continue
            counts = {t: _poisson(rng, mean * persona.energy) for t, mean, _ in ROUTINE}
            counts["call.logged"] = max(1, counts["call.logged"])
            for type_, _, title in ROUTINE:
                for _ in range(counts[type_]):
                    add(member, type_, title, moment())
            if rng.random() < DEALS_PER_DAY * persona.skill:
                deal(member, moment())

        if not persona.quiet_days:
            # Algo de hoy, en las últimas horas, para que el muro se sienta en curso.
            floor = max(clock.day_start(org, today), story.now - timedelta(hours=4))
            span = (story.now - floor).total_seconds()
            for type_, title in rng.sample([(t, name) for t, _, name in ROUTINE], 3):
                add(member, type_, title, floor + timedelta(seconds=span * rng.random()))

    # Un negocio recién cerrado encabeza el muro.
    deal(members[2], max(clock.day_start(org, today), story.now - timedelta(minutes=2)))
    for back in (2, 6, 11):
        add(None, "deal.won", "Contrato {}", story.now - timedelta(days=back), Decimal(9_000_000))


def _poisson(rng: random.Random, mean: float) -> int:
    """Conteo aleatorio con ese promedio (suma de intentos pequeños)."""
    return sum(rng.random() < mean / 20 for _ in range(20))


def _score(story: Story, rules: list[Rule], badges: list[Badge]) -> None:
    """Pasa los eventos en orden por reglas, racha y láminas, igual que el motor."""
    story.events.sort(key=lambda e: e.occurred_at)
    by_type = defaultdict(list)
    for rule in rules:
        by_type[rule.event_type].append(rule)
    used = defaultdict(int)
    count, amount = defaultdict(int), defaultdict(Decimal)
    owned = set()
    for event in story.events:
        member, when = event.member, event.occurred_at
        if member is None:
            continue
        day = clock.local_date(story.org, when)
        for rule in by_type[event.type]:
            points = rule_points(rule, event.amount)
            slot = (rule.id, member.id, day)
            if points and (rule.daily_cap is None or used[slot] < rule.daily_cap):
                used[slot] += 1
                event.status = Event.Status.SCORED
                story.post(member, "rule", points, rule.name, when, event=event, rule=rule)
        member.streak_days = clock.next_streak(member.last_active_on, member.streak_days, day)
        member.best_streak = max(member.best_streak, member.streak_days)
        member.last_active_on = day
        count[member.id, event.type] += 1
        amount[member.id, event.type] += event.amount or 0
        for badge in badges:
            if (member.id, badge.id) in owned:
                continue
            value = {
                Metric.XP: member.xp,
                Metric.STREAK: member.best_streak,
                Metric.EVENT_COUNT: count[member.id, badge.event_type],
                Metric.EVENT_AMOUNT: amount[member.id, badge.event_type],
            }[badge.metric]
            if value >= badge.threshold:
                owned.add((member.id, badge.id))
                _earn(story, member, badge, when, event)


def _earn(story: Story, member, badge, when, event=None) -> None:
    row = MemberBadge(member=member, badge=badge)
    story.earned.append(row)
    story.moments["badge"][row.pk] = when
    story.post(member, "badge", badge.bonus_points, f"Lámina: {badge.name}", when, event=event)


def _award_xp_badges(story: Story, members: list[Member], badges: list[Badge]) -> None:
    """Las misiones suman XP al final: repasa las láminas que dependen de ella."""
    owned = {(e.member.id, e.badge.id) for e in story.earned}
    for member in members:
        for badge in badges:
            missing = badge.metric == Metric.XP and (member.id, badge.id) not in owned
            if missing and member.xp >= badge.threshold:
                _earn(story, member, badge, story.now)


def _challenges(story: Story, members: list[Member]) -> list[Challenge]:
    """Misiones con metas ajustadas a lo jugado: la dueña las encuentra a medias."""
    org, owner = story.org, members[0]
    today = clock.local_date(org, story.now)

    def mission(start: int, end: int, share: float, step: int, **values) -> Challenge:
        challenge = Challenge(
            org=org,
            starts_at=clock.day_start(org, today + timedelta(days=start)),
            ends_at=clock.day_start(org, today + timedelta(days=end)),
            **values,
        )
        current = sum(value for _, value in _contributions(story, challenge, owner))
        goal = max(1, ceil(float(current) / share / step)) * step
        # Con poca actividad el redondeo podría darla por cumplida: siempre falta algo.
        if share < 1 and goal <= current:
            goal += step
        challenge.target = Decimal(goal)
        return challenge

    count, amount = Metric.EVENT_COUNT, Metric.EVENT_AMOUNT
    challenges = [
        mission(
            -8, 4, 0.6, 1,
            title="Agenda en movimiento",
            description="Agenda reuniones antes de que cierre la misión.",
            metric=count, event_type="meeting.booked", reward_points=150,
        ),
        mission(
            -10, 5, 0.72, 10,
            title="Teléfonos calientes",
            description="Entre todo el equipo, llamadas para llenar el tablero.",
            scope=Challenge.Scope.TEAM, metric=count, event_type="call.logged", reward_points=200,
        ),
        mission(
            -20, 11, 0.45, 10_000_000,
            title="Mes de cierre",
            description="Suma negocios ganados hasta llegar a la meta.",
            metric=amount, event_type="deal.won", reward_points=400,
        ),
        mission(
            -24, -10, 1, 1,
            title="Dos semanas al teléfono",
            description="Llamadas registradas en dos semanas.",
            metric=count, event_type="call.logged", reward_points=150,
        ),
    ]  # fmt: skip
    for challenge in challenges:
        _complete(story, challenge, members)
    return challenges


def _contributions(story: Story, challenge: Challenge, member: Member):
    """(evento, aporte) de quien juega la misión: la persona o todo su equipo."""
    is_team = challenge.scope == Challenge.Scope.TEAM
    for event in story.events:
        if event.member is None or event.type != challenge.event_type:
            continue
        if not challenge.starts_at <= event.occurred_at < challenge.ends_at:
            continue
        same = event.member.team is member.team if is_team else event.member is member
        if same:
            yield event, 1 if challenge.metric == Metric.EVENT_COUNT else event.amount


def _complete(story: Story, challenge: Challenge, members: list[Member]) -> None:
    is_team = challenge.scope == Challenge.Scope.TEAM
    for member in members:
        total = 0
        for event, value in _contributions(story, challenge, member):
            total += value
            if total >= challenge.target:
                when = event.occurred_at
                row = ChallengeCompletion(
                    challenge=challenge, member=member, team=member.team if is_team else None
                )
                story.completions.append(row)
                story.moments["completion"][row.pk] = when
                reason = f"Misión: {challenge.title}"
                story.post(member, "challenge", challenge.reward_points, reason, when, event=event)
                break


def _redeem(story: Story, members: list[Member], rewards: list[Reward]) -> None:
    coffee, lunch, friday, *_ = rewards
    owner, manager, star = members[0], members[1], members[2]
    for member, reward, hours, status in [
        (star, friday, 75, Redemption.Status.DELIVERED),
        (manager, coffee, 50, Redemption.Status.DELIVERED),
        (star, lunch, 5, Redemption.Status.PENDING),
        (owner, lunch, 3, Redemption.Status.PENDING),
    ]:
        if member.coins < reward.cost:
            continue
        when = story.now - timedelta(hours=hours)
        done = status == Redemption.Status.DELIVERED
        row = Redemption(
            reward=reward,
            member=member,
            cost=reward.cost,
            status=status,
            resolved_at=when + timedelta(hours=20) if done else None,
            resolved_by=owner if done else None,
        )
        story.redemptions.append(row)
        story.moments["redemption"][row.pk] = when
        if reward.stock is not None:
            reward.stock -= 1
        reason = f"Canje: {reward.name}"
        story.post(member, "redemption", -reward.cost, reason, when, xp=0)


def _backdate(story: Story) -> None:
    """`created_at` nace con la hora de guardado (auto_now_add); aquí toma la fecha de la historia
    para que el muro, el álbum y los canjes se lean bien. Una consulta por tabla."""
    for model in (LedgerEntry, Event):
        model.objects.filter(org=story.org).update(created_at=F("occurred_at"))
    for model, moments in (
        (MemberBadge, story.moments["badge"]),
        (ChallengeCompletion, story.moments["completion"]),
        (Redemption, story.moments["redemption"]),
    ):
        if moments:
            whens = [When(pk=pk, then=Value(moment)) for pk, moment in moments.items()]
            model.objects.filter(pk__in=moments).update(
                created_at=Case(*whens, output_field=DateTimeField())
            )


# --- Limpieza ----------------------------------------------------------------------------------


def delete_orgs(orgs) -> int:
    """Borra organizaciones completas y las cuentas que sólo vivían en ellas."""
    ids = list(orgs.values_list("id", flat=True))
    if not ids:
        return 0
    with transaction.atomic():
        users = list(
            User.objects.filter(memberships__org__in=ids)
            .exclude(memberships__in=Member.objects.exclude(org__in=ids))
            .values_list("id", flat=True)
        )
        # De hojas a raíz y sin cargar filas en memoria; el resto cae en cascada.
        Redemption.objects.filter(member__org__in=ids).delete()
        LedgerEntry.objects.filter(org__in=ids).delete()
        Event.objects.filter(org__in=ids).delete()
        Organization.objects.filter(id__in=ids).delete()
        User.objects.filter(id__in=users).delete()
    return len(ids)
