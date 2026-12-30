from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from functools import partial

import pytest
from django.db import connection
from django.utils import timezone

from game import clock, engine
from game.engine import (
    GameError,
    award,
    claim_unmatched,
    ingest_event,
    level_for,
    redeem,
    resolve_redemption,
)
from game.models import ChallengeCompletion, Event, LedgerEntry, Redemption
from tests.helpers import (
    assert_balanced,
    freeze,
    in_parallel,
    make_badge,
    make_challenge,
    make_member,
    make_org,
    make_reward,
    make_rule,
    make_team,
)

pytestmark = pytest.mark.django_db
postgres = pytest.mark.skipif(
    connection.vendor != "postgresql", reason="los candados se prueban en Postgres"
)

# Miércoles 10 de junio de 2026, mediodía en Bogotá (UTC-5).
WEDNESDAY = datetime(2026, 6, 10, 17, tzinfo=UTC)


@pytest.fixture
def org():
    return make_org()


@pytest.fixture
def notices(monkeypatch):
    sent = []
    monkeypatch.setattr(
        "integrations.webhooks.dispatch", lambda org, topic, data: sent.append((topic, data))
    )
    return sent


def send(org, member=None, external_id="1", type="call.logged", **values):
    return ingest_event(
        org, type=type, source="api", external_id=external_id, member=member, **values
    )


# --- Eventos y reglas --------------------------------------------------------------------------


def test_event_scores_once(org):
    make_rule(org, points=10)
    member = make_member(org)
    first = send(org, player_email=f"  {member.email.upper()} ")
    again = send(org, player_email=member.email)
    assert (first.status, first.points, first.duplicate) == ("scored", 10, False)
    assert (again.id, again.status, again.points, again.duplicate) == (
        first.id, "scored", 0, True,
    )  # fmt: skip
    member.refresh_from_db()
    assert (member.xp, member.coins) == (10, 10)
    assert_balanced(org)


def test_same_external_id_in_other_source_or_org_is_another_event(org):
    make_rule(org)
    member = make_member(org)
    other = make_org(name="Otra")
    send(org, member)
    assert not ingest_event(
        org, type="call.logged", source="hubspot", external_id="1", member=member
    ).duplicate
    assert send(other, player_email=member.email).status == "unmatched"


def test_unmatched_and_inactive_do_not_score(org):
    make_rule(org)
    gone = make_member(org, is_active=False)
    assert send(org, player_email="nadie@acme.co").status == "unmatched"
    assert send(org, external_id="2", player_email=gone.email).status == "unmatched"
    assert LedgerEntry.objects.count() == 0


def test_amount_formula_caps_and_minimum(org):
    make_rule(org, "deal.won", 300, points_per_1000=Decimal("0.005"), max_points=800)
    make_rule(org, "deal.won", 50, min_amount=100_000_000)
    member = make_member(org)
    win = partial(send, org, member, type="deal.won")
    assert win("a", amount=40_000_000).points == 500
    assert win("b", amount=99_999_999.99).points == 800
    assert win("c", amount=100_000_000).points == 850
    assert win("d").points == 300
    assert_balanced(org)


def test_no_rule(org):
    member = make_member(org)
    make_rule(org, points=10, is_active=False)
    assert send(org, member).status == "no_rule"
    member.refresh_from_db()
    assert member.xp == 0 and member.streak_days <= 1 and member.last_active_on


def test_daily_cap_uses_org_timezone(org, monkeypatch):
    freeze(monkeypatch, WEDNESDAY)
    make_rule(org, points=10, daily_cap=2)
    member = make_member(org)
    # 23:30 del martes en Bogotá ya es miércoles en UTC: cuenta para el martes.
    tuesday_night = datetime(2026, 6, 10, 4, 30, tzinfo=UTC)
    results = [send(org, member, str(i), occurred_at=tuesday_night) for i in range(3)]
    assert [r.points for r in results] == [10, 10, 0]
    assert results[2].status == "no_rule"
    assert send(org, member, "hoy", occurred_at=WEDNESDAY).points == 10


@pytest.mark.parametrize(
    "bad",
    [
        {"type": "Deal Won"},
        {"type": "deal"},
        {"type": "deal.won\n"},
        {"external_id": " "},
        {"external_id": "x" * 201},
        {"amount": -1},
        {"amount": float("nan")},
        {"amount": 1e20},
        {"occurred_at": WEDNESDAY + timedelta(hours=1)},
        {"occurred_at": WEDNESDAY - timedelta(days=31)},
    ],
)
def test_invalid_events_are_rejected(org, monkeypatch, bad):
    freeze(monkeypatch, WEDNESDAY)
    with pytest.raises(GameError) as error:
        send(org, make_member(org), **bad)
    assert error.value.status_code == 422
    assert not Event.objects.exists()


def test_dirty_payload_is_stored(org):
    payload = {"a\x00": ["b\x00", float("nan"), Decimal("1.5"), {"c": None}]}
    result = send(org, make_member(org), title="Con\x00trato" + "x" * 300, payload=payload)
    event = Event.objects.get(pk=result.id)
    assert event.payload == {"a": ["b", None, "1.5", {"c": None}]}
    assert len(event.title) == 200 and "\x00" not in event.title


# --- Racha -------------------------------------------------------------------------------------


def play_on(org, member, monkeypatch, *days):
    for day in days:
        moment = datetime(2026, 6, day, 17, tzinfo=UTC)
        freeze(monkeypatch, moment)
        send(org, member, f"dia-{day}", occurred_at=moment)
    member.refresh_from_db()
    return member.streak_days


@pytest.mark.parametrize(
    ("days", "streak"),
    [
        ([8, 9, 10], 3),
        ([5, 8], 2),  # viernes y lunes
        ([5, 6, 7, 8], 2),  # el fin de semana no suma ni rompe
        ([4, 8], 1),  # faltó el viernes
        ([4, 6], 0),  # faltó el viernes y el sábado no cuenta
        ([8, 10], 1),
    ],
)
def test_streak(org, monkeypatch, days, streak):
    assert play_on(org, make_member(org), monkeypatch, *days) == streak


def test_streak_shown_expires_after_a_missed_business_day(org, monkeypatch):
    member = make_member(org)
    play_on(org, member, monkeypatch, 4, 5)  # jueves y viernes
    shown = {d: clock.live_streak(member, date(2026, 6, d)) for d in (5, 6, 7, 8, 9)}
    assert shown == {5: 2, 6: 2, 7: 2, 8: 2, 9: 0}


def test_late_event_fills_gap_and_scores_on_its_date(org, monkeypatch):
    make_rule(org)
    member = make_member(org)
    assert play_on(org, member, monkeypatch, 8, 10) == 1
    late = datetime(2026, 6, 9, 17, tzinfo=UTC)
    send(org, member, "tarde", occurred_at=late)
    member.refresh_from_db()
    assert (member.streak_days, member.best_streak) == (3, 3)
    assert member.last_active_on == date(2026, 6, 10)
    assert LedgerEntry.objects.filter(occurred_at=late).count() == 1


def test_older_event_does_not_break_streak(org, monkeypatch):
    member = make_member(org)
    play_on(org, member, monkeypatch, 9, 10)
    send(org, member, "viejo", occurred_at=datetime(2026, 6, 1, 17, tzinfo=UTC))
    member.refresh_from_db()
    assert (member.streak_days, member.last_active_on) == (2, date(2026, 6, 10))


# --- Eventos que llegaron antes que la persona -------------------------------------------------


def test_claim_scores_on_original_dates_once(org, monkeypatch):
    make_rule(org, points=10)
    make_challenge(
        org, 2, reward_points=5, starts_at=WEDNESDAY - timedelta(days=9), ends_at=WEDNESDAY
    )
    email = "nueva@acme.co"
    for day, moment in enumerate((9, 10, 11)):
        when = datetime(2026, 5, moment, 17, tzinfo=UTC)
        freeze(monkeypatch, when)
        send(org, external_id=f"viejo-{day}", player_email=email, occurred_at=when)
    freeze(monkeypatch, WEDNESDAY)
    days = [WEDNESDAY - timedelta(days=n) for n in (2, 1)]
    for i, when in enumerate(days):
        send(org, external_id=str(i), player_email=email.upper(), occurred_at=when)
    send(org, external_id="sin-regla", type="email.sent", player_email=email, occurred_at=days[1])
    send(org, external_id="ajeno", player_email="otra@acme.co")

    member = make_member(org, email=email)
    # Los del 9 y 10 de mayo pasan de 30 días; el del 11 entra justo en el límite.
    assert claim_unmatched(member) == 4
    assert claim_unmatched(member) == 0
    assert (member.xp, member.coins, member.streak_days) == (35, 35, 2)
    dates = LedgerEntry.objects.filter(member=member, kind="rule").values_list(
        "occurred_at", flat=True
    )
    assert set(dates) >= set(days)
    statuses = dict(Event.objects.values_list("external_id", "status"))
    assert statuses["0"] == "scored" and statuses["sin-regla"] == "no_rule"
    assert statuses["ajeno"] == statuses["viejo-0"] == "unmatched"
    # Si el CRM lo repite, sigue siendo un duplicado.
    assert send(org, external_id="0", player_email=email).duplicate
    assert_balanced(org)


def test_claim_is_scoped_and_bounded(org, monkeypatch):
    make_rule(org)
    other, email = make_org(name="Otra"), "nueva@acme.co"
    send(other, player_email=email)
    for i in range(3):
        send(org, external_id=str(i), player_email=email)
    assert claim_unmatched(make_member(org, email="x@acme.co", is_active=False)) == 0
    member = make_member(org, email=email)
    monkeypatch.setattr(engine, "CLAIM_LIMIT", 2)
    assert [claim_unmatched(member) for _ in range(3)] == [2, 1, 0]
    assert Event.objects.get(org=other).status == "unmatched"


@postgres
@pytest.mark.django_db(transaction=True)
def test_concurrent_claims_and_new_events_score_once():
    org = make_org()
    make_rule(org, points=10)
    email = "nueva@acme.co"
    for i in range(6):
        send(org, external_id=str(i), player_email=email)
    member = make_member(org, email=email)
    news = [partial(send, org, external_id=f"n{i}", player_email=email) for i in range(2)]
    results = in_parallel(*[partial(claim_unmatched, member)] * 4, *news)
    assert not [r for r in results if isinstance(r, Exception)]
    assert sum(results[:4]) == 6
    member.refresh_from_db()
    assert member.xp == 80
    assert_balanced(org)


def test_person_created_while_event_was_being_saved(org, monkeypatch):
    """La primera búsqueda no la ve; la que sigue al guardado, sí."""
    make_rule(org, points=10)
    member = make_member(org)
    real, calls = engine.find_member, []

    def blind_once(*args):
        calls.append(args)
        return None if len(calls) == 1 else real(*args)

    monkeypatch.setattr(engine, "find_member", blind_once)
    result = send(org, player_email=member.email)
    assert (result.status, result.points, result.duplicate) == ("scored", 10, False)


# --- Láminas y misiones ------------------------------------------------------------------------


def test_badges_by_every_metric_are_earned_once(org):
    make_rule(org, "deal.won", 100)
    count = make_badge(org, "event_count", 2, event_type="deal.won", bonus_points=30)
    amount = make_badge(org, "event_amount", 1000, event_type="deal.won")
    # 2×100 de la regla + 30 de la otra lámina: los premios también cuentan como XP.
    xp = make_badge(org, "xp", 230, bonus_points=5)
    make_badge(org, "event_count", 1, event_type="call.logged")
    make_badge(org, "event_count", 1, event_type="deal.won", is_active=False)
    member = make_member(org)
    assert send(org, member, "1", type="deal.won", amount=400).badges == []
    second = send(org, member, "2", type="deal.won", amount=600)
    assert set(second.badges) == {count.name, amount.name, xp.name}
    assert send(org, member, "3", type="deal.won", amount=600).badges == []
    member.refresh_from_db()
    assert member.xp == 335
    assert_balanced(org)


def test_streak_badge(org, monkeypatch):
    badge = make_badge(org, "streak", 2)
    member = make_member(org)
    play_on(org, member, monkeypatch, 9, 10)
    assert member.badges.get().badge == badge


def test_individual_challenge_pays_once(org):
    make_rule(org, points=10)
    mission = make_challenge(org, 2, reward_points=50)
    make_challenge(org, 1, team=make_team(org), title="De otro equipo")
    member, other = make_member(org), make_member(org)
    assert send(org, member, "1").challenges == []
    assert send(org, other, "2").challenges == []
    assert send(org, member, "3").challenges == [mission.title]
    assert send(org, member, "4").challenges == []
    member.refresh_from_db()
    assert member.xp == 80
    assert_balanced(org)


def test_xp_challenge_counts_window_only(org):
    make_rule(org, points=10)
    now = timezone.now()
    mission = make_challenge(org, 20, metric="xp", event_type="", starts_at=now - timedelta(days=2))
    member = make_member(org)
    send(org, member, "vieja", occurred_at=now - timedelta(days=5))
    assert send(org, member, "1").challenges == []
    assert send(org, member, "2").challenges == [mission.title]


def test_late_event_completes_ended_challenge(org):
    now = timezone.now()
    mission = make_challenge(org, 1, ends_at=now - timedelta(days=2), reward_points=5)
    member = make_member(org)
    assert send(org, member, "hoy").challenges == []
    late = send(org, member, "tarde", occurred_at=now - timedelta(days=3))
    assert late.challenges == [mission.title]


def test_team_challenge_pays_each_active_member_once(org):
    team, rival = make_team(org), make_team(org, "Sur")
    mission = make_challenge(org, 3, scope="team", reward_points=50)
    ana, beto = make_member(org, team=team), make_member(org, team=team)
    idle = make_member(org, team=team, is_active=False)
    outsider, loner = make_member(org, team=rival), make_member(org)
    send(org, ana, "1")
    send(org, outsider, "2")
    send(org, loner, "3")
    send(org, ana, "4")
    assert send(org, beto, "5").challenges == [mission.title]

    newcomer = make_member(org, team=team)
    assert send(org, newcomer, "6").challenges == []
    for member in (ana, beto, idle, outsider, loner, newcomer):
        member.refresh_from_db()
    assert [m.xp for m in (ana, beto, idle, outsider, loner, newcomer)] == [50, 50, 0, 0, 0, 0]
    assert_balanced(org)


# --- Niveles, ajustes y avisos -----------------------------------------------------------------


def test_levels():
    assert (level_for(0).number, level_for(499).number, level_for(500).number) == (1, 1, 2)
    assert (level_for(1000).progress, level_for(1000).next_xp) == (0.5, 1500)
    top = level_for(99_999)
    assert (top.name, top.next_xp, top.progress) == ("Leyenda", None, 1.0)


def test_adjustment_never_goes_below_zero(org):
    member = make_member(org)
    award(member, kind="adjustment", points=100, reason="Bono")
    redeem(member, make_reward(org, cost=80))
    award(member, kind="adjustment", points=-90, reason="Corrección")
    member.refresh_from_db()
    assert (member.xp, member.coins) == (10, 0)
    assert_balanced(org)


def test_notices_go_out_after_commit(org, notices, django_capture_on_commit_callbacks):
    make_rule(org, points=600)
    badge = make_badge(org, event_type="call.logged")
    mission = make_challenge(org, 1)
    member = make_member(org)
    with django_capture_on_commit_callbacks(execute=True):
        send(org, member)
        assert notices == []
    topics = [topic for topic, _ in notices]
    assert sorted(topics) == ["badge.earned", "challenge.completed", "level.up", "points.awarded"]
    data = dict(notices)
    assert data["points.awarded"]["points"] == 600
    assert data["badge.earned"]["badge"]["id"] == str(badge.id)
    assert data["challenge.completed"]["challenge"]["id"] == str(mission.id)
    assert data["level.up"]["level"]["number"] == 2


def test_broken_webhook_does_not_touch_points(org, monkeypatch, django_capture_on_commit_callbacks):
    def explode(*_):
        raise RuntimeError("caído")

    monkeypatch.setattr("integrations.webhooks.dispatch", explode)
    make_rule(org)
    member = make_member(org)
    with django_capture_on_commit_callbacks(execute=True):
        assert send(org, member).points == 10
    member.refresh_from_db()
    assert member.xp == 10


# --- Canjes ------------------------------------------------------------------------------------


def rich(org, coins=1000, **values):
    member = make_member(org, **values)
    award(member, kind="adjustment", points=coins, reason="Saldo")
    return member


def test_redeem_and_refund(org):
    member, boss = rich(org, 300), make_member(org, "manager")
    reward = make_reward(org, cost=250, stock=1)
    redemption = redeem(member, reward)
    member.refresh_from_db(), reward.refresh_from_db()
    assert (member.xp, member.coins, reward.stock) == (300, 50, 0)

    done = resolve_redemption(redemption, boss, "rejected")
    member.refresh_from_db(), reward.refresh_from_db()
    assert (done.status, member.xp, member.coins, reward.stock) == ("rejected", 300, 300, 1)
    with pytest.raises(GameError) as error:
        resolve_redemption(redemption, boss, "delivered")
    assert error.value.status_code == 409
    assert_balanced(org)


@pytest.mark.parametrize(
    ("reward", "status"),
    [
        ({"cost": 5000}, 409),
        ({"stock": 0}, 409),
        ({"is_active": False}, 409),
    ],
)
def test_redeem_refusals(org, reward, status):
    member = rich(org)
    with pytest.raises(GameError) as error:
        redeem(member, make_reward(org, **reward))
    assert error.value.status_code == status
    assert not Redemption.objects.exists()


def test_cannot_redeem_or_resolve_across_orgs(org):
    other = make_org(name="Otra")
    member = rich(org)
    with pytest.raises(GameError) as error:
        redeem(member, make_reward(other))
    assert error.value.status_code == 404
    redemption = redeem(member, make_reward(org))
    with pytest.raises(GameError) as error:
        resolve_redemption(redemption, make_member(other, "owner"), "rejected")
    assert error.value.status_code == 404


# --- Concurrencia real -------------------------------------------------------------------------


@postgres
@pytest.mark.django_db(transaction=True)
def test_concurrent_duplicates_score_once():
    org = make_org()
    make_rule(org, points=10)
    member = make_member(org)
    results = in_parallel(*[partial(send, org, player_email=member.email)] * 8)
    assert sorted(r.duplicate for r in results) == [False] + [True] * 7
    member.refresh_from_db()
    assert member.xp == 10
    assert_balanced(org)


@postgres
@pytest.mark.django_db(transaction=True)
def test_concurrent_unmatched_duplicates():
    org = make_org()
    results = in_parallel(*[partial(send, org, player_email="nadie@acme.co")] * 6)
    assert sorted(r.duplicate for r in results) == [False] + [True] * 5


@postgres
@pytest.mark.django_db(transaction=True)
def test_concurrent_events_respect_cap_and_pay_badge_once():
    org = make_org()
    make_rule(org, points=10, daily_cap=3)
    make_badge(org, threshold=2, event_type="call.logged", bonus_points=7)
    member = make_member(org)
    results = in_parallel(*[partial(send, org, member, str(i)) for i in range(8)])
    assert sum(r.points for r in results) == 30
    member.refresh_from_db()
    assert member.xp == 37
    assert_balanced(org)


@postgres
@pytest.mark.django_db(transaction=True)
def test_team_mission_race_pays_once_without_deadlock():
    org = make_org()
    team = make_team(org)
    members = [make_member(org, team=team) for _ in range(6)]
    make_challenge(org, 4, scope="team", reward_points=50)
    results = in_parallel(*[partial(send, org, m, str(m.id)) for m in members])
    assert not [r for r in results if isinstance(r, Exception)]
    assert sum(len(r.challenges) for r in results) == 1
    assert ChallengeCompletion.objects.count() == 6
    for member in members:
        member.refresh_from_db()
        assert member.xp == 50
    assert_balanced(org)


@postgres
@pytest.mark.django_db(transaction=True)
def test_last_unit_goes_to_one_person():
    org = make_org()
    members = [rich(org) for _ in range(5)]
    reward = make_reward(org, stock=1)
    results = in_parallel(*[partial(redeem, m, reward) for m in members])
    errors = [r for r in results if isinstance(r, Exception)]
    assert len(errors) == 4 and all(isinstance(e, GameError) for e in errors)
    reward.refresh_from_db()
    assert (reward.stock, Redemption.objects.count()) == (0, 1)
    assert_balanced(org)


@postgres
@pytest.mark.django_db(transaction=True)
def test_double_click_does_not_overspend_nor_double_refund():
    org = make_org()
    member, boss = rich(org, 150), make_member(org, "manager")
    reward = make_reward(org, cost=100)
    results = in_parallel(*[partial(redeem, member, reward)] * 4)
    redemption = next(r for r in results if isinstance(r, Redemption))
    assert Redemption.objects.count() == 1
    in_parallel(*[partial(resolve_redemption, redemption, boss, "rejected")] * 4)
    member.refresh_from_db()
    assert member.coins == 150
    assert_balanced(org)
