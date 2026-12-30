"""Fábricas pequeñas para las pruebas de core y game."""

import itertools
import threading
from datetime import datetime, timedelta

from django.db import close_old_connections, connections
from django.db.models import Sum
from django.test import Client
from django.utils import timezone

from core.models import Member, Organization, Team, User
from game.models import Badge, Challenge, LedgerEntry, Reward, Rule

PASSWORD = "clave-muy-segura-91"
_numbers = itertools.count(1)


def make_org(**values) -> Organization:
    return Organization.objects.create(**{"name": "Acme", **values})


def make_member(org, role="player", *, account=False, **values) -> Member:
    n = next(_numbers)
    email = values.pop("email", f"persona{n}@acme.co")
    user = User.objects.create_user(email, PASSWORD) if account else None
    values.setdefault("name", f"Persona {n}")
    return Member.objects.create(org=org, role=role, email=email, user=user, **values)


def make_team(org, name="Norte") -> Team:
    return Team.objects.create(org=org, name=name)


def make_rule(org, event_type="call.logged", points=10, **values) -> Rule:
    return Rule.objects.create(
        org=org, name=event_type, event_type=event_type, points=points, **values
    )


def make_reward(org, cost=100, **values) -> Reward:
    return Reward.objects.create(org=org, name="Café", cost=cost, **values)


def make_badge(org, metric="event_count", threshold=1, **values) -> Badge:
    values.setdefault("name", f"Lámina {next(_numbers)}")
    return Badge.objects.create(org=org, metric=metric, threshold=threshold, **values)


def make_challenge(org, target, *, metric="event_count", event_type="call.logged", **values):
    now = timezone.now()
    values.setdefault("starts_at", now - timedelta(days=20))
    values.setdefault("ends_at", now + timedelta(days=5))
    values.setdefault("title", f"Misión {next(_numbers)}")
    return Challenge.objects.create(
        org=org, target=target, metric=metric, event_type=event_type, **values
    )


def client_for(member: Member) -> Client:
    client = Client()
    client.force_login(member.user)
    return client


def freeze(monkeypatch, moment: datetime) -> None:
    monkeypatch.setattr("django.utils.timezone.now", lambda: moment)


def assert_balanced(org: Organization) -> None:
    """La invariante del libro mayor: los saldos son la suma de sus asientos."""
    for member in Member.objects.filter(org=org):
        sums = LedgerEntry.objects.filter(member=member).aggregate(x=Sum("xp"), c=Sum("coins"))
        assert (member.xp, member.coins) == (sums["x"] or 0, sums["c"] or 0), member.name


def in_parallel(*jobs):
    """Corre cada función en su hilo y con su conexión. Devuelve resultados o errores."""
    barrier = threading.Barrier(len(jobs))
    results = [None] * len(jobs)

    def run(index, job):
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            results[index] = job()
        except Exception as error:
            results[index] = error
        finally:
            connections.close_all()

    threads = [threading.Thread(target=run, args=item) for item in enumerate(jobs)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert not any(t.is_alive() for t in threads), "hilos bloqueados"
    return results
