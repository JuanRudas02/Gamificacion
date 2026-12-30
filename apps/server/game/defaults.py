# ruff: noqa: E501 — la tabla de láminas se lee mejor en una línea por fila
"""Punto de partida de toda organización nueva: reglas, láminas, misiones y premios.

Las cifras están calibradas para pesos (COP): una jornada normal deja unos 200 puntos y un negocio
de 40 millones, 500. Con ese ritmo se llega a «Cerrador» en poco más de un mes.
"""

from datetime import datetime, timedelta
from decimal import Decimal

from core.models import Organization
from game import clock
from game.models import Badge, Challenge, Metric, Reward, Rule

COUNT, AMOUNT, STREAK, XP = (
    Metric.EVENT_COUNT,
    Metric.EVENT_AMOUNT,
    Metric.STREAK,
    Metric.XP,
)


def default_rules(org: Organization) -> list[Rule]:
    rows = [
        # nombre, evento, puntos, por cada 1.000, tope por evento, veces al día
        ("Llamada registrada", "call.logged", 10, "0", None, 20),
        ("Correo enviado", "email.sent", 5, "0", None, 20),
        ("Prospecto nuevo", "lead.created", 20, "0", None, 10),
        ("Reunión agendada", "meeting.booked", 40, "0", None, 8),
        ("Reunión realizada", "meeting.held", 60, "0", None, 8),
        ("Propuesta enviada", "proposal.sent", 80, "0", None, 5),
        ("Negocio ganado", "deal.won", 300, "0.005", 800, None),
    ]
    return [
        Rule(
            org=org,
            name=name,
            event_type=event_type,
            points=points,
            points_per_1000=Decimal(per_1000),
            max_points=max_points,
            daily_cap=daily_cap,
        )
        for name, event_type, points, per_1000, max_points, daily_cap in rows
    ]


def default_badges(org: Organization) -> list[Badge]:
    common, rare, legendary = Badge.Rarity.COMMON, Badge.Rarity.RARE, Badge.Rarity.LEGENDARY
    rows = [
        # nombre, descripción, icono, rareza, métrica, evento, meta, puntos
        ("Primer contacto", "Registra tu primera llamada.", "phone", common, COUNT, "call.logged", 1, 20),
        ("Voz de acero", "Registra 100 llamadas.", "phone-call", rare, COUNT, "call.logged", 100, 150),
        ("Agenda llena", "Agenda 10 reuniones.", "calendar-check", common, COUNT, "meeting.booked", 10, 80),
        ("Cara a cara", "Realiza 25 reuniones.", "handshake", rare, COUNT, "meeting.held", 25, 200),
        ("Buen olfato", "Crea 20 prospectos.", "search", common, COUNT, "lead.created", 20, 80),
        ("Sobre la mesa", "Envía 15 propuestas.", "file-text", common, COUNT, "proposal.sent", 15, 100),
        ("Primer gol", "Gana tu primer negocio.", "trophy", common, COUNT, "deal.won", 1, 100),
        ("Goleador", "Gana 10 negocios.", "target", rare, COUNT, "deal.won", 10, 300),
        ("Club de los 500", "Suma 500 millones en negocios ganados.", "gem", legendary, AMOUNT, "deal.won", 500_000_000, 1000),
        ("En ritmo", "Completa una racha de 5 días hábiles.", "flame", common, STREAK, "", 5, 50),
        ("Imparable", "Completa una racha de 20 días hábiles.", "zap", legendary, STREAK, "", 20, 500),
        ("Diez mil", "Llega a 10.000 puntos.", "star", rare, XP, "", 10_000, 250),
    ]  # fmt: skip
    return [
        Badge(
            org=org,
            name=name,
            description=description,
            icon=icon,
            rarity=rarity,
            metric=metric,
            event_type=event_type,
            threshold=Decimal(threshold),
            bonus_points=bonus,
        )
        for name, description, icon, rarity, metric, event_type, threshold, bonus in rows
    ]


def default_challenges(org: Organization, now: datetime | None = None) -> list[Challenge]:
    today = clock.local_date(org, now)

    def mission(days: int, **values) -> Challenge:
        return Challenge(
            org=org,
            starts_at=clock.day_start(org, today),
            ends_at=clock.day_start(org, today + timedelta(days=days)),
            **{key: Decimal(v) if key == "target" else v for key, v in values.items()},
        )

    return [
        mission(
            7,
            title="Cinco en la agenda",
            description="Agenda cinco reuniones en siete días.",
            metric=COUNT,
            event_type="meeting.booked",
            target=5,
            reward_points=150,
        ),
        mission(
            14,
            title="Teléfonos calientes",
            description="Entre todo el equipo, 150 llamadas en dos semanas.",
            scope=Challenge.Scope.TEAM,
            metric=COUNT,
            event_type="call.logged",
            target=150,
            reward_points=200,
        ),
        mission(
            30,
            title="Mes de cierre",
            description="Gana 100 millones en negocios en 30 días.",
            metric=AMOUNT,
            event_type="deal.won",
            target=100_000_000,
            reward_points=400,
        ),
    ]


def default_rewards(org: Organization) -> list[Reward]:
    rows = [
        ("Café con quien quieras", "Un café invitado por la empresa.", "coffee", 500, None),
        ("Almuerzo pago", "Elige el sitio; la cuenta va por la casa.", "utensils", 1_500, None),
        ("Salir temprano el viernes", "Terminas a mediodía.", "sun", 2_500, 4),
        ("Audífonos inalámbricos", "Para llamar sin cables.", "headphones", 6_000, 2),
        ("Día libre", "Un día completo para ti, sin descontar vacaciones.", "palmtree", 9_000, 2),
    ]
    return [
        Reward(org=org, name=name, description=description, icon=icon, cost=cost, stock=stock)
        for name, description, icon, cost, stock in rows
    ]


def install_defaults(org: Organization) -> None:
    Rule.objects.bulk_create(default_rules(org))
    Badge.objects.bulk_create(default_badges(org))
    Challenge.objects.bulk_create(default_challenges(org))
    Reward.objects.bulk_create(default_rewards(org))
