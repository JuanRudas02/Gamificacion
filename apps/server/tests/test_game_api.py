# ruff: noqa: E501
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from core.models import Member, Organization
from game import selectors
from game.demo import create_demo_org, delete_orgs
from game.engine import award, ingest_event
from game.models import Challenge, Event, LedgerEntry, Redemption
from tests.helpers import (
    assert_balanced,
    client_for,
    freeze,
    make_badge,
    make_challenge,
    make_member,
    make_org,
    make_reward,
    make_rule,
    make_team,
)

pytestmark = pytest.mark.django_db
TYPES = Path(__file__).resolve().parents[3] / "apps/web/src/lib/api/types.ts"
READS = [
    "/game/dashboard",
    "/game/leaderboard?period=week",
    "/game/leaderboard?period=all",
    "/game/leaderboard/teams?period=month",
    "/game/feed",
    "/game/challenges",
    "/game/badges",
    "/game/rewards",
    "/game/redemptions",
]
ADMIN_READS = [
    "/admin/rules",
    "/admin/rewards",
    "/admin/redemptions",
    "/admin/events",
    "/admin/insights",
]


def call(client, method, path, body=None):
    data = None if body is None else json.dumps(body)
    return getattr(client, method)(f"/api{path}", data=data, content_type="application/json")


@pytest.fixture
def org():
    return make_org()


@pytest.fixture
def lead(org):
    return make_member(org, "manager", account=True)


@pytest.fixture
def player(org):
    return make_member(org, account=True)


def send(member, external_id, type="call.logged", **values):
    return ingest_event(
        member.org, type=type, source="api", external_id=external_id, member=member, **values
    )


# --- Ranking y tablero -------------------------------------------------------------------------


def test_leaderboard_periods_ties_and_teams(org, lead, player, monkeypatch):
    # Miércoles 10 de junio de 2026: la semana empezó el lunes 8; el mes, el 1.
    freeze(monkeypatch, datetime(2026, 6, 10, 17, tzinfo=UTC))
    make_rule(org, "deal.won", 100)
    team = make_team(org)
    Member.objects.filter(pk=player.pk).update(team=team)
    rival, idle = make_member(org), make_member(org)
    gone = make_member(org)
    # Domingo 7 a las 23:30 en Bogotá ya es lunes en UTC, pero es la semana pasada.
    sunday = datetime(2026, 6, 8, 4, 30, tzinfo=UTC)
    may = datetime(2026, 5, 20, 17, tzinfo=UTC)
    send(player, "1", "deal.won", amount=500)
    send(player, "2", "deal.won", amount=250, occurred_at=sunday)
    send(rival, "3", "deal.won", amount=100)
    send(rival, "4", "deal.won", occurred_at=may)
    send(gone, "5", "deal.won")
    Member.objects.filter(pk=gone.pk).update(is_active=False)

    client = client_for(player)

    def ranking(query):
        rows = client.get(f"/api/game/leaderboard?{query}").json()
        return {
            r["player"]["name"]: (r["rank"], r["xp"], r["deals_won"], r["amount_won"]) for r in rows
        }

    assert ranking("period=week") == {
        player.name: (1, 100, 1, 500), rival.name: (1, 100, 1, 100), idle.name: (3, 0, 0, 0),
    }  # fmt: skip
    assert ranking("period=month")[player.name] == (1, 200, 2, 750)
    assert ranking("period=month")[rival.name] == (2, 100, 1, 100)
    assert ranking("period=all")[rival.name] == (1, 200, 2, 100)
    assert list(ranking(f"period=week&team_id={team.id}")) == [player.name]
    # El líder que no juega no aparece.
    assert lead.name not in ranking("period=week")

    teams = client.get("/api/game/leaderboard/teams?period=month").json()
    assert [(t["team"]["name"], t["xp"], t["xp_per_member"]) for t in teams] == [
        ("Norte", 200, 200)
    ]
    assert client.get("/api/game/leaderboard?period=siglo").status_code == 422


def test_dashboard(org, lead, player):
    make_rule(org, points=100)
    rival = make_member(org)
    send(rival, "1"), send(rival, "2"), send(player, "3")
    make_challenge(org, 4, title="Cuatro")
    data = client_for(player).get("/api/game/dashboard").json()
    assert (data["xp"], data["coins"], data["xp_week"]) == (100, 100, 100)
    assert (data["rank_week"], data["player_count"], data["xp_to_next_rank"]) == (2, 2, 100)
    assert data["active_today"] and len(data["last_7_days"]) == 7
    assert data["last_7_days"][-1]["xp"] == 100
    assert [(c["title"], c["current"], c["progress"]) for c in data["challenges"]] == [
        ("Cuatro", 1, 0.25)
    ]
    assert client_for(lead).get("/api/game/dashboard").json()["rank_week"] is None


def test_feed(org, lead, player):
    make_rule(org, points=10)
    make_badge(org, event_type="call.logged", bonus_points=0, name="Uno")
    send(player, "1", title="Llamada con Ana", amount=5)
    award(player, kind="adjustment", points=-3, reason="Corrección")
    client = client_for(player)
    rows = client.get("/api/game/feed").json()
    assert sorted((r["kind"], r["xp"]) for r in rows) == [("badge", 0), ("rule", 10)]
    rule = next(r for r in rows if r["kind"] == "rule")
    assert (rule["title"], rule["amount"], rule["event_type"]) == (
        "Llamada con Ana",
        5,
        "call.logged",
    )
    cursor = LedgerEntry.objects.latest("created_at").created_at.isoformat()
    # Un evento atrasado también es novedad: `after` mira cuándo llegó.
    send(player, "2", occurred_at=timezone.now() - timedelta(days=3))
    fresh = client.get("/api/game/feed", {"after": cursor}).json()
    assert [r["kind"] for r in fresh] == ["rule"]
    assert client.get("/api/game/feed?limit=0").status_code == 422


def test_challenge_visibility_and_team_progress(org, lead, player):
    team, rival = make_team(org), make_team(org, "Sur")
    Member.objects.filter(pk=player.pk).update(team=team)
    make_challenge(org, 10, title="Todos", scope="team")
    make_challenge(org, 10, title="Sur", scope="team", team=rival)
    foe = make_member(org, team=rival)
    player.refresh_from_db()
    send(player, "1"), send(foe, "2"), send(foe, "3")
    mine = client_for(player).get("/api/game/challenges").json()
    assert [(c["title"], c["current"]) for c in mine] == [("Todos", 1)]
    seen = {c["title"]: c["current"] for c in client_for(lead).get("/api/game/challenges").json()}
    assert seen == {"Todos": 0, "Sur": 2}


# --- Permisos y aislamiento --------------------------------------------------------------------


def test_players_cannot_reach_admin(org, player, client):
    session = client_for(player)
    some_id = player.id
    routes = [("get", path) for path in ADMIN_READS]
    for name in ("rules", "challenges", "badges", "rewards"):
        routes += [("post", f"/admin/{name}")]
        routes += [(verb, f"/admin/{name}/{some_id}") for verb in ("patch", "delete")]
    routes += [
        ("post", "/admin/events"),
        ("post", f"/admin/members/{some_id}/adjust"),
        ("post", f"/admin/redemptions/{some_id}/deliver"),
        ("post", f"/admin/redemptions/{some_id}/reject"),
    ]
    for verb, path in routes:
        body = None if verb in ("get", "delete") else {}
        assert call(session, verb, path, body).status_code == 403, path
        assert call(client, verb, path, body).status_code == 401, path
    for path in READS:
        assert session.get(f"/api{path}").status_code == 200, path
        assert client.get(f"/api{path}").status_code == 401, path


def test_other_org_objects_are_404(org, lead, player):
    other = make_org(name="Otra")
    stranger, team = make_member(other), make_team(other)
    award(stranger, kind="adjustment", points=500, reason="x")
    reward = make_reward(other)
    redemption = Redemption.objects.create(reward=reward, member=stranger, cost=100)
    ids = {
        "rules": make_rule(other).id,
        "challenges": make_challenge(other, 1).id,
        "badges": make_badge(other).id,
        "rewards": reward.id,
    }
    client = client_for(lead)
    for name, pk in ids.items():
        assert call(client, "patch", f"/admin/{name}/{pk}", {"is_active": False}).status_code == 404
        assert call(client, "delete", f"/admin/{name}/{pk}").status_code == 404
    for path, body in [
        (f"/admin/redemptions/{redemption.id}/reject", None),
        (f"/admin/members/{stranger.id}/adjust", {"points": 1, "reason": "x"}),
        ("/admin/events", {"member_id": str(stranger.id), "type": "call.logged"}),
        (f"/game/rewards/{reward.id}/redeem", None),
    ]:
        assert call(client, "post", path, body).status_code == 404, path
    assert client.get(f"/api/game/leaderboard?team_id={team.id}").status_code == 404
    mission = {
        "title": "X", "metric": "xp", "target": 1, "team_id": str(team.id),
        "starts_at": "2026-01-01T00:00:00Z", "ends_at": "2026-01-02T00:00:00Z",
    }  # fmt: skip
    assert call(client, "post", "/admin/challenges", mission).status_code == 404
    own = make_challenge(org, 1)
    assert (
        call(client, "patch", f"/admin/challenges/{own.id}", {"team_id": str(team.id)}).status_code
        == 404
    )
    own.refresh_from_db()
    assert own.team_id is None
    for path in (
        "/game/feed",
        "/game/badges",
        "/game/rewards",
        "/admin/redemptions",
        "/admin/events",
    ):
        assert client.get(f"/api{path}").json() == [], path


# --- Administración ----------------------------------------------------------------------------


def test_admin_crud(org, lead):
    client = client_for(lead)
    now = timezone.now()
    samples = {
        "rules": ({"name": "Llamada", "event_type": "call.logged", "points": 10}, {"points": 20}),
        "badges": (
            {"name": "Uno", "metric": "event_count", "event_type": "call.logged", "threshold": 1},
            {"rarity": "legendary"},
        ),
        "rewards": ({"name": "Café", "cost": 100, "stock": 3}, {"stock": None}),
        "challenges": (
            {
                "title": "Diez", "metric": "event_count", "event_type": "call.logged", "target": 10,
                "starts_at": now.isoformat(), "ends_at": (now + timedelta(days=1)).isoformat(),
            },
            {"target": 12.5},
        ),
    }  # fmt: skip
    for name, (body, change) in samples.items():
        created = call(client, "post", f"/admin/{name}", body)
        assert created.status_code == 200, created.content
        row = created.json()
        assert (
            body.items()
            <= {**row, "starts_at": body.get("starts_at"), "ends_at": body.get("ends_at")}.items()
        )
        changed = call(client, "patch", f"/admin/{name}/{row['id']}", change).json()
        assert changed == {**row, **change}
        assert call(client, "patch", f"/admin/{name}/{row['id']}", {"id": "x"}).json() == changed
        assert call(client, "delete", f"/admin/{name}/{row['id']}").status_code == 204
        assert call(client, "delete", f"/admin/{name}/{row['id']}").status_code == 404


def test_admin_validation(org, lead):
    client = client_for(lead)
    rule = make_rule(org)
    mission = make_challenge(org, 5)
    before = (mission.starts_at - timedelta(days=1)).isoformat()
    for path, body in [
        (f"/admin/rules/{rule.id}", {"event_type": "Deal Won"}),
        (f"/admin/rules/{rule.id}", {"points": None}),
        (f"/admin/rules/{rule.id}", {"points": 0}),
        (f"/admin/challenges/{mission.id}", {"ends_at": before}),
        (f"/admin/challenges/{mission.id}", {"metric": "streak"}),
        (f"/admin/challenges/{mission.id}", {"target": 0}),
    ]:
        response = call(client, "patch", path, body)
        assert response.status_code == 422, body
        detail = response.json()["detail"]
        assert isinstance(detail, str) and "Value error" not in detail


def test_reward_patch_keeps_concurrent_stock(org, lead):
    """Editar el nombre no debe reescribir existencias que un canje cambió mientras tanto."""
    from core.schemas import apply_patch
    from game.schemas import RewardIn

    reward = make_reward(org, stock=5)
    type(reward).objects.filter(pk=reward.pk).update(stock=4)
    apply_patch(reward, RewardIn, {"name": "Té"})
    reward.refresh_from_db()
    assert (reward.name, reward.stock) == ("Té", 4)


def test_redeem_and_resolve_by_api(org, lead, player):
    award(player, kind="adjustment", points=250, reason="Saldo")
    reward = make_reward(org, stock=5)
    me, boss = client_for(player), client_for(lead)
    first, second = (call(me, "post", f"/game/rewards/{reward.id}/redeem").json() for _ in range(2))
    assert (first["status"], first["reward"]["stock"], second["reward"]["stock"]) == (
        "pending",
        4,
        3,
    )
    broke = call(me, "post", f"/game/rewards/{reward.id}/redeem")
    assert broke.status_code == 409 and "50 monedas" in broke.json()["detail"]
    assert (
        call(boss, "post", f"/admin/redemptions/{first['id']}/deliver").json()["status"]
        == "delivered"
    )
    assert call(boss, "post", f"/admin/redemptions/{first['id']}/reject").status_code == 409
    assert call(boss, "post", f"/admin/redemptions/{second['id']}/reject").json()["resolved_at"]
    assert boss.get("/api/admin/redemptions?status=pending").json() == []
    assert len(me.get("/api/game/redemptions").json()) == 2
    assert me.get("/api/game/dashboard").json()["coins"] == 150
    assert call(boss, "delete", f"/admin/rewards/{reward.id}").status_code == 409
    assert_balanced(org)


def test_manual_event_and_adjust(org, lead, player):
    make_rule(org, "deal.won", 100)
    client = client_for(lead)
    body = {"member_id": str(player.id), "type": "deal.won", "title": "Contrato", "amount": 10.5}
    result = call(client, "post", "/admin/events", body).json()
    assert (result["status"], result["points"]) == ("scored", 100)
    ingest_event(org, type="deal.won", source="api", external_id="z", player_email="x@y.co")
    rows = client.get("/api/admin/events").json()
    assert {(r["source"], r["points"], r["player_email"]) for r in rows} == {
        ("manual", 100, player.email), ("api", 0, "x@y.co"),
    }  # fmt: skip
    assert len(client.get("/api/admin/events?status=unmatched").json()) == 1
    path = f"/admin/members/{player.id}/adjust"
    assert call(client, "post", path, {"points": -500, "reason": "Error"}).json()["xp"] == 0
    assert call(client, "post", path, {"points": 0, "reason": "Nada"}).status_code == 422
    assert_balanced(org)


def test_saving_a_person_claims_their_events(org, lead):
    make_rule(org, points=10)
    for i, email in enumerate(("a@acme.co", "b@acme.co", "c@acme.co")):
        ingest_event(org, type="call.logged", source="api", external_id=str(i), player_email=email)
    client = client_for(lead)
    row = call(client, "post", "/members", {"name": "A", "email": "A@acme.co"}).json()
    assert row["xp"] == 10
    row = call(client, "patch", f"/members/{row['id']}", {"email": "b@acme.co"}).json()
    assert (row["xp"], row["coins"], row["streak_days"] <= 1) == (20, 20, True)

    owner = make_member(org, "owner", account=True)
    key = call(client_for(owner), "post", "/integrations/keys", {"name": "CRM"}).json()["key"]
    response = client.post(
        "/api/v1/players",
        data=json.dumps({"email": "c@acme.co", "name": "C"}),
        content_type="application/json",
        headers={"X-API-Key": key},
    )
    assert response.status_code == 200 and response.json()["xp"] == 10
    assert not Event.objects.filter(status="unmatched").exists()
    assert_balanced(org)


def test_insights_at_risk(org, lead, monkeypatch):
    freeze(monkeypatch, datetime(2026, 6, 10, 17, tzinfo=UTC))  # miércoles
    make_rule(org)
    friday, thursday = make_member(org, name="Viernes"), make_member(org, name="Jueves")
    # Alta reciente sin actividad: todavía no está en riesgo.
    make_member(org, name="Nueva")
    send(friday, "1", occurred_at=datetime(2026, 6, 5, 17, tzinfo=UTC))
    send(thursday, "2", occurred_at=datetime(2026, 6, 4, 17, tzinfo=UTC))
    Member.objects.filter(pk=friday.pk).update(last_active_on="2026-06-08")
    data = client_for(lead).get("/api/admin/insights").json()
    assert [m["name"] for m in data["at_risk"]] == ["Jueves"]
    assert (data["player_count"], data["active_players"], data["events_30d"]) == (3, 2, 2)
    assert len(data["daily"]) == 30 and data["daily"][-1]["date"] == "2026-06-10"


# --- Demo, consultas y contrato ----------------------------------------------------------------


@pytest.fixture
def demo():
    member = create_demo_org()
    return Member.objects.select_related("org", "team", "user").get(pk=member.pk)


@pytest.mark.parametrize("offset", range(0, 14, 3))
@pytest.mark.parametrize("hour", [5, 13, 23])  # 00:00, 08:00 y 18:00 en Bogotá
def test_demo_is_coherent_any_day(monkeypatch, offset, hour):
    now = datetime(2026, 6, 1, hour, 5, tzinfo=UTC) + timedelta(days=offset)
    freeze(monkeypatch, now)
    owner = create_demo_org()
    org = owner.org
    assert_balanced(org)
    owner = Member.objects.select_related("org").get(pk=owner.pk)
    data = selectors.dashboard(owner)
    halfway = [c for c in data["challenges"] if 0 < c["progress"] < 1]
    assert len(halfway) >= 2 and data["streak_days"] >= 5
    assert data["recent_badges"] and data["active_today"]
    assert Redemption.objects.filter(member=owner, status="pending").exists()
    assert selectors.insights(org)["at_risk"]
    assert not Event.objects.filter(org=org, occurred_at__gt=now).exists()
    assert not LedgerEntry.objects.filter(org=org, member__coins__lt=0).exists()
    # Lo pendiente está de verdad pendiente: el motor no encuentra nada atrasado que pagar.
    assert all(b["earned_at"] or b["progress"] < 1 for b in selectors.badges(owner))
    result = send(owner, "nuevo", "email.sent")
    assert (result.badges, result.challenges) == ([], [])


@pytest.mark.skipif(connection.vendor != "postgresql", reason="sqlite parte los lotes")
def test_demo_is_cheap_and_removable(demo):
    with CaptureQueriesContext(connection) as queries:
        other = create_demo_org()
    assert len(queries) <= 25
    delete_orgs(Organization.objects.filter(pk=demo.org_id))
    assert list(Organization.objects.all()) == [other.org]
    assert Member.objects.count() == 12


def count_queries(client, path):
    with CaptureQueriesContext(connection) as queries:
        assert client.get(f"/api{path}").status_code == 200
    return len(queries)


def test_reads_do_not_grow_with_data(demo):
    client = client_for(demo)
    paths = [*READS, *ADMIN_READS, "/members", "/teams"]
    before = {path: count_queries(client, path) for path in paths}
    for i in range(8):
        member = make_member(demo.org, team=make_team(demo.org, f"Equipo {i}"))
        make_challenge(demo.org, 5, scope="team", team=member.team)
        make_badge(demo.org, event_type="call.logged")
        send(member, f"extra-{i}")
        award(member, kind="adjustment", points=500, reason="Saldo")
        Redemption.objects.create(reward=make_reward(demo.org), member=member, cost=1)
    assert {path: count_queries(client, path) for path in paths} == before
    assert max(before.values()) <= 10, before


def interfaces() -> dict[str, set[str]]:
    found = {}
    source = re.sub(r"/\*.*?\*/", "", TYPES.read_text(), flags=re.S)
    for name, body in re.findall(r"export interface (\w+) \{(.*?)\n?\}\n", source, re.S):
        flat = re.sub(r"\{[^{}]*\}", "", body)
        found[name] = set(re.findall(r"(\w+)\??:", flat))
    return found


@pytest.mark.skipif(not TYPES.exists(), reason="sin el frontend al lado")
def test_responses_match_frontend_types(demo):
    types = interfaces()
    client = client_for(demo)
    expected = {
        "/game/dashboard": "Dashboard",
        "/game/leaderboard?period=week": "LeaderboardRow",
        "/game/leaderboard/teams?period=month": "TeamLeaderboardRow",
        "/game/feed": "FeedItem",
        "/game/challenges": "Challenge",
        "/game/badges": "Badge",
        "/game/rewards": "Reward",
        "/game/redemptions": "Redemption",
        "/admin/rules": "Rule",
        "/admin/events": "EventRow",
        "/admin/insights": "Insights",
        "/members": "MemberRow",
        "/teams": "Team",
        "/auth/me": "Me",
    }
    for path, name in expected.items():
        data = client.get(f"/api{path}").json()
        row = data[0] if isinstance(data, list) else data
        assert set(row) == types[name], path
    feed = client.get("/api/game/feed").json()[0]
    assert set(feed["player"]) == types["PlayerRef"]
    assert Challenge.objects.filter(org=demo.org).count() == 4
