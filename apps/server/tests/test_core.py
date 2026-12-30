# ruff: noqa: E501
import json
from datetime import timedelta
from functools import partial

import pytest
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import Client
from django.utils import timezone

from core import services
from core.models import Invite, Member, Organization, RateLimit, User
from core.ratelimit import hit
from game.models import Badge, Challenge, Reward, Rule
from tests.helpers import (
    PASSWORD,
    client_for,
    in_parallel,
    make_challenge,
    make_member,
    make_org,
    make_team,
)

pytestmark = pytest.mark.django_db
postgres = pytest.mark.skipif(connection.vendor != "postgresql", reason="sólo en Postgres")
SIGNUP = {"company": "Acme", "name": "Ana", "email": "Ana@Acme.co", "password": PASSWORD}


def call(client, method, path, body=None, **extra):
    return getattr(client, method)(
        f"/api{path}",
        data=None if body is None else json.dumps(body),
        content_type="application/json",
        **extra,
    )


@pytest.fixture
def org():
    return make_org()


@pytest.fixture
def owner(org):
    return make_member(org, "owner", account=True)


@pytest.fixture
def manager(org):
    return make_member(org, "manager", account=True)


@pytest.fixture
def player(org):
    return make_member(org, account=True)


# --- Sesión y CSRF -----------------------------------------------------------------------------


def test_signup_creates_playable_org_and_session():
    client = Client()
    response = call(client, "post", "/auth/signup", SIGNUP)
    assert response.status_code == 200, response.content
    me = response.json()
    assert me["user"]["email"] == "ana@acme.co"
    assert (me["org"]["name"], me["org"]["is_demo"]) == ("Acme", False)
    assert me["member"]["role"] == "owner"
    assert client.get("/api/auth/me").json() == me
    counts = [m.objects.count() for m in (Rule, Badge, Challenge, Reward)]
    assert counts == [7, 12, 3, 5]
    assert call(client, "post", "/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_signup_refusals():
    assert call(Client(), "post", "/auth/signup", SIGNUP).status_code == 200
    again = call(Client(), "post", "/auth/signup", {**SIGNUP, "email": "ANA@acme.co"})
    assert again.status_code == 409
    weak = call(
        Client(), "post", "/auth/signup", {**SIGNUP, "email": "b@acme.co", "password": "123"}
    )
    assert weak.status_code == 422 and "contraseña" in weak.json()["detail"].lower()
    bad = call(Client(), "post", "/auth/signup", {**SIGNUP, "email": "no-es-correo"})
    assert bad.status_code == 422
    nul = call(Client(), "post", "/auth/signup", {**SIGNUP, "email": "c@acme.co", "name": "A\x00"})
    assert nul.status_code == 422
    assert Organization.objects.count() == 1


def test_login(owner):
    client = Client()
    assert (
        call(client, "post", "/auth/login", {"email": owner.email, "password": "x"}).status_code
        == 401
    )
    ok = call(client, "post", "/auth/login", {"email": owner.email.upper(), "password": PASSWORD})
    assert ok.status_code == 200 and ok.json()["member"]["id"] == str(owner.id)


def test_deactivated_person_loses_access_at_once(player):
    client = client_for(player)
    assert client.get("/api/auth/me").status_code == 200
    Member.objects.filter(pk=player.pk).update(is_active=False)
    assert client.get("/api/auth/me").status_code == 401
    login = call(Client(), "post", "/auth/login", {"email": player.email, "password": PASSWORD})
    assert login.status_code == 403


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/auth/signup", SIGNUP),
        ("/auth/login", {"email": "a@a.co", "password": "x"}),
        ("/auth/demo", None),
        ("/auth/invite/abc", {"password": PASSWORD}),
    ],
)
def test_public_posts_require_csrf(path, body):
    client = Client(enforce_csrf_checks=True)
    assert call(client, "post", path, body).status_code == 403
    assert not Organization.objects.exists()


def test_csrf_flow(owner):
    client = Client(enforce_csrf_checks=True)
    response = client.get("/api/auth/csrf")
    assert response.status_code == 204
    token = response.cookies["csrftoken"].value
    body = {"email": owner.email, "password": PASSWORD}
    login = call(client, "post", "/auth/login", body, HTTP_X_CSRFTOKEN=token)
    assert login.status_code == 200
    # Al entrar el token rota; sin la cabecera nueva no se puede escribir.
    team = {"name": "Norte", "color": "#112233"}
    assert call(client, "post", "/teams", team).status_code == 403
    token = client.cookies["csrftoken"].value
    assert call(client, "post", "/teams", team, HTTP_X_CSRFTOKEN=token).status_code == 200


# --- Límite de intentos ------------------------------------------------------------------------


def test_login_is_rate_limited_and_resets(owner):
    bad, good = ({"email": owner.email, "password": p} for p in ("x", PASSWORD))
    for _ in range(7):
        assert call(Client(), "post", "/auth/login", bad).status_code == 401
    assert call(Client(), "post", "/auth/login", good).status_code == 200
    for _ in range(8):
        assert call(Client(), "post", "/auth/login", bad).status_code == 401
    blocked = call(Client(), "post", "/auth/login", good)
    assert blocked.status_code == 429 and "Espera" in blocked.json()["detail"]
    RateLimit.objects.update(resets_at=0)
    assert call(Client(), "post", "/auth/login", good).status_code == 200


@postgres
@pytest.mark.django_db(transaction=True)
def test_rate_limit_counts_every_concurrent_attempt():
    results = in_parallel(*[partial(hit, "x", "y", limit=5, seconds=60)] * 12)
    assert sum(r is None for r in results) == 5


# --- Invitaciones ------------------------------------------------------------------------------


def test_invite_flow(org, manager):
    person = make_member(org, name="Beto")
    lead = client_for(manager)
    old = call(lead, "post", f"/members/{person.id}/invite").json()["url"]
    response = call(lead, "post", f"/members/{person.id}/invite", HTTP_ORIGIN="http://testserver")
    url = response.json()["url"]
    assert url.startswith("http://testserver/invitacion/")
    old_token, token = (u.rsplit("/", 1)[1] for u in (old, url))

    client = Client()
    assert client.get(f"/api/auth/invite/{old_token}").status_code == 404
    seen = client.get(f"/api/auth/invite/{token}").json()
    assert seen == {"org_name": "Acme", "name": "Beto", "email": person.email, "is_reset": False}
    assert call(client, "post", f"/auth/invite/{token}", {"password": "123"}).status_code == 422
    accepted = call(client, "post", f"/auth/invite/{token}", {"password": PASSWORD})
    assert accepted.json()["member"]["id"] == str(person.id)
    assert client.get("/api/auth/me").status_code == 200
    assert (
        call(Client(), "post", f"/auth/invite/{token}", {"password": PASSWORD}).status_code == 404
    )


def reset_token(by, member):
    response = call(client_for(by), "post", f"/members/{member.id}/invite")
    assert response.status_code == 200, response.content
    return response.json()["url"].rsplit("/", 1)[1]


def test_password_reset(org, manager, player):
    Member.objects.filter(pk=player.pk).update(email="crm@acme.co")
    old_session = client_for(player)
    token = reset_token(manager, player)
    left = Invite.objects.get().expires_at - timezone.now()
    assert timedelta(hours=23) < left <= timedelta(hours=24)

    client, path = Client(), f"/auth/invite/{token}"
    seen = client.get(f"/api{path}").json()
    assert seen["is_reset"] and seen["email"] == player.user.email
    assert call(client, "post", path, {"password": "123"}).status_code == 422
    assert old_session.get("/api/auth/me").status_code == 200
    new = "otra-clave-larga-77"
    assert call(client, "post", path, {"password": new}).json()["member"]["id"] == str(player.id)
    assert client.get("/api/auth/me").status_code == 200
    assert old_session.get("/api/auth/me").status_code == 401
    assert call(Client(), "post", path, {"password": new}).status_code == 404
    for password, status in ((PASSWORD, 401), (new, 200)):
        body = {"email": player.user.email, "password": password}
        assert call(Client(), "post", "/auth/login", body).status_code == status


def test_reset_respects_hierarchy(org, owner, manager, player):
    second = make_member(org, "owner", account=True)
    invite = lambda by, who: call(client_for(by), "post", f"/members/{who.id}/invite").status_code  # noqa: E731
    assert invite(manager, owner) == 403
    assert invite(player, manager) == 403
    assert invite(manager, manager) == 409
    assert invite(owner, second) == 200
    # Si asciende a dueña, el enlace que ya conocía el manager deja de servir.
    token = reset_token(manager, player)
    assert (
        call(client_for(owner), "patch", f"/members/{player.id}", {"role": "owner"}).status_code
        == 200
    )
    assert Client().get(f"/api/auth/invite/{token}").status_code == 404


@pytest.mark.parametrize("active", [True, False])
def test_reset_cannot_take_an_account_shared_with_another_org(manager, player, active):
    token = reset_token(manager, player)
    other = make_org(name="Otra")
    Member.objects.create(
        org=other, user=player.user, name="P", email=player.email, is_active=active
    )
    # Ni el enlace emitido antes de unirse a la otra organización ni uno nuevo.
    used = call(Client(), "post", f"/auth/invite/{token}", {"password": "otra-clave-larga-77"})
    assert used.status_code == 409 and "otra organización" in used.json()["detail"]
    assert call(client_for(manager), "post", f"/members/{player.id}/invite").status_code == 409
    player.user.refresh_from_db()
    assert player.user.check_password(PASSWORD)


@postgres
@pytest.mark.django_db(transaction=True)
def test_reset_link_works_once_under_concurrency():
    org = make_org()
    boss, person = (make_member(org, role, account=True) for role in ("owner", "player"))
    token = reset_token(boss, person)
    jobs = [partial(services.accept_invite, token, f"clave-larga-numero-{i}") for i in range(5)]
    results = in_parallel(*jobs)
    assert sum(isinstance(r, Member) for r in results) == 1
    assert all(r.status_code == 404 for r in results if not isinstance(r, Member))


def test_expired_invite(org, manager):
    person = make_member(org)
    invite = Invite.objects.create(member=person, expires_at=timezone.now() - timedelta(seconds=1))
    assert Client().get(f"/api/auth/invite/{invite.token}").status_code == 404


def test_invite_for_existing_account_needs_its_password(org, player):
    other = make_org(name="Otra")
    person = make_member(other, email=player.email)
    invite = Invite.objects.create(member=person, expires_at=timezone.now() + timedelta(days=1))
    path = f"/auth/invite/{invite.token}"
    assert call(Client(), "post", path, {"password": "otra-clave-larga"}).status_code == 409
    client = Client()
    assert call(client, "post", path, {"password": PASSWORD}).status_code == 200
    assert client.get("/api/auth/me").json()["org"]["name"] == "Otra"
    assert User.objects.count() == 1


# --- Organización, equipos y personas ----------------------------------------------------------


def test_only_owner_edits_org(owner, manager):
    assert call(client_for(manager), "patch", "/org", {"name": "X"}).status_code == 403
    client = client_for(owner)
    changed = call(client, "patch", "/org", {"timezone": "America/Lima", "currency": "pen"}).json()
    assert (changed["name"], changed["timezone"], changed["currency"]) == (
        "Acme", "America/Lima", "PEN",
    )  # fmt: skip
    assert call(client, "patch", "/org", {"timezone": "Marte/Olimpo"}).status_code == 422
    assert call(client, "patch", "/org", {"name": None}).status_code == 422


def test_teams_crud(org, manager, player):
    lead = client_for(manager)
    team = call(lead, "post", "/teams", {"name": "Norte", "color": "#0a4d52"}).json()
    assert team == {"id": team["id"], "name": "Norte", "color": "#0A4D52", "member_count": 0}
    assert call(lead, "post", "/teams", {"name": "Norte", "color": "#0a4d52"}).status_code == 409
    assert call(lead, "post", "/teams", {"name": "Sur", "color": "rojo"}).status_code == 422
    Member.objects.filter(pk=player.pk).update(team_id=team["id"])
    make_member(org, team_id=team["id"], is_active=False)
    renamed = call(lead, "patch", f"/teams/{team['id']}", {"name": "Sur"}).json()
    assert (renamed["name"], renamed["member_count"]) == ("Sur", 1)
    visitor = client_for(player)
    assert len(visitor.get("/api/teams").json()) == 1
    assert call(visitor, "post", "/teams", {"name": "X", "color": "#000000"}).status_code == 403
    assert call(lead, "delete", f"/teams/{team['id']}").status_code == 204
    player.refresh_from_db()
    assert player.team_id is None


def test_members_crud_and_roles(org, owner, manager, player):
    lead = client_for(manager)
    body = {"name": "Beto", "email": "Beto@Acme.co", "role": "player", "team_id": None}
    row = call(lead, "post", "/members", body).json()
    assert (row["email"], row["has_account"], row["level"]) == ("beto@acme.co", False, 1)
    assert call(lead, "post", "/members", {**body, "email": "BETO@acme.co"}).status_code == 409
    assert len(lead.get("/api/members").json()) == 4
    assert client_for(player).get("/api/members").status_code == 403

    # Quien es manager no puede crear, tocar ni invitar a una persona dueña.
    assert (
        call(lead, "post", "/members", {**body, "email": "z@acme.co", "role": "owner"}).status_code
        == 403
    )
    assert call(lead, "patch", f"/members/{manager.id}", {"role": "owner"}).status_code == 403
    assert call(lead, "patch", f"/members/{owner.id}", {"name": "X"}).status_code == 403
    pending_owner = make_member(org, "owner")
    assert call(lead, "post", f"/members/{pending_owner.id}/invite").status_code == 403
    manager.refresh_from_db()
    assert manager.role == "manager"

    boss = client_for(owner)
    pending_owner.delete()
    assert call(boss, "patch", f"/members/{owner.id}", {"role": "player"}).status_code == 409
    assert call(boss, "patch", f"/members/{owner.id}", {"is_active": False}).status_code == 409
    assert call(boss, "patch", f"/members/{manager.id}", {"role": "owner"}).status_code == 200


def test_other_org_is_invisible(org, owner):
    other = make_org(name="Otra")
    foreign, team = make_member(other), make_team(other)
    client = client_for(owner)
    assert call(client, "patch", f"/members/{foreign.id}", {"name": "X"}).status_code == 404
    assert call(client, "post", f"/members/{foreign.id}/invite").status_code == 404
    assert call(client, "patch", f"/teams/{team.id}", {"name": "X"}).status_code == 404
    assert call(client, "delete", f"/teams/{team.id}").status_code == 404
    assert (
        call(client, "patch", f"/members/{owner.id}", {"team_id": str(team.id)}).status_code == 404
    )
    owner.refresh_from_db()
    assert owner.team_id is None
    assert client.get("/api/teams").json() == []


# --- Demo, comando y seguridad de la base ------------------------------------------------------


def test_demo_login(settings):
    settings.DEMO_ENABLED = False
    assert call(Client(), "post", "/auth/demo").status_code == 404
    settings.DEMO_ENABLED = True
    first, second = Client(), Client()
    a, b = (call(c, "post", "/auth/demo").json() for c in (first, second))
    assert a["org"]["is_demo"] and a["org"]["id"] != b["org"]["id"]
    assert first.get("/api/auth/me").json() == a


def test_seed_demo_command():
    call_command("seed_demo", PASSWORD, verbosity=0)
    body = {"email": "demo@racha.app", "password": PASSWORD}
    assert call(Client(), "post", "/auth/login", body).status_code == 200
    assert not Organization.objects.get().is_demo  # el cron no la borra
    with pytest.raises(CommandError):
        call_command("seed_demo", PASSWORD)
    make_challenge(make_org(name="Ajena"), 1)
    call_command("seed_demo", PASSWORD, reset=True)
    assert (Organization.objects.count(), User.objects.count()) == (2, 1)
    with pytest.raises(CommandError):
        call_command("seed_demo", "123", reset=True)


@postgres
def test_every_table_has_row_level_security():
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND NOT rowsecurity"
        )
        assert cursor.fetchall() == []
