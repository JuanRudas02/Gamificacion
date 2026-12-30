"""Fechas del juego: todo se cuenta en la zona horaria de la organización."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone


def org_tz(org) -> ZoneInfo:
    return ZoneInfo(org.timezone)


def local_date(org, moment: datetime | None = None) -> date:
    return (moment or timezone.now()).astimezone(org_tz(org)).date()


def day_start(org, day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=org_tz(org))


def period_start(org, period: str) -> datetime | None:
    """Inicio de la semana (lunes) o del mes en curso; None para todo el historial."""
    today = local_date(org)
    if period == "week":
        return day_start(org, today - timedelta(days=today.weekday()))
    if period == "month":
        return day_start(org, today.replace(day=1))
    return None


def is_business_day(day: date) -> bool:
    return day.weekday() < 5


def business_days(after: date, until: date) -> int:
    """Días hábiles en el intervalo (after, until]."""
    if until <= after:
        return 0
    weeks, rest = divmod((until - after).days, 7)
    tail = (until - timedelta(days=i) for i in range(rest))
    return weeks * 5 + sum(is_business_day(day) for day in tail)


def missed_business_day(last: date, today: date) -> bool:
    """¿Pasó entero algún día hábil sin actividad entre `last` y `today`?"""
    return business_days(last, today - timedelta(days=1)) > 0


def next_streak(last: date | None, streak: int, day: date) -> int:
    """Racha tras una actividad en `day` (>= last). El fin de semana ni suma ni rompe."""
    if last == day:
        return streak
    if last is None or missed_business_day(last, day):
        streak = 0
    return streak + is_business_day(day)


def streak_from_days(days_desc: list[date]) -> int:
    """Racha que termina en el día más reciente de una lista de días con actividad."""
    streak, previous = 0, None
    for day in days_desc:
        if previous is not None and missed_business_day(day, previous):
            break
        streak += is_business_day(day)
        previous = day
    return streak


def live_streak(member, today: date) -> int:
    """La racha guardada sólo vale si no se ha perdido ya un día hábil completo."""
    last = member.last_active_on
    if last is None or missed_business_day(last, today):
        return 0
    return member.streak_days
