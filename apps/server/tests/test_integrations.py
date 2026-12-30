"""Integraciones: llaves, API pública, webhooks, CRM simulado, cron. Nada sale a la red."""

import hashlib
import hmac
import json
import threading
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from django.db import close_old_connections, connection
from django.test import Client
from django.utils import timezone

from core.models import Member, Organization, Team, User
from game.models import Event, LedgerEntry, Redemption, Reward, Rule
from integrations import cron, crypto, keys, sync, webhooks
from integrations.crm import base, hubspot, pipedrive
from integrations.models import ApiKey, CrmConnection, WebhookDelivery, WebhookEndpoint

pytestmark = pytest.mark.django_db

PUBLIC_IP = "93.184.216.34"


# --- Utilería ------------------------------------------------------------------------------


def make_org(name="Acme", **extra):
    org = Organization.objects.create(name=name, **extra)
    Rule.objects.create(org=org, name="Venta", event_type="deal.won", points=100)
    Rule.objects.create(org=org, name="Llamada", event_type="call.logged", points=10)
    return org


def make_member(org, email="ana@acme.co", role="player", with_user=False):
    user = User.objects.create_user(email, "clave-Segura-9") if with_user else None
    return Member.objects.create(
        org=org, name=email.split("@")[0], email=email, role=role, user=user
    )


def session_for(org, role, email=None):
    member = make_member(org, email or f"{role}@{org.pk.hex[:8]}.co", role, with_user=True)
    client = Client()
    client.force_login(member.user, backend="django.contrib.auth.backends.ModelBackend")
    return client


def call(client, method, path, data=None, **headers):
    return client.generic(
        method,
        path,
        json.dumps(data) if data is not None else "",
        content_type="application/json",
        headers=headers,
    )


@pytest.fixture
def org():
    return make_org()


@pytest.fixture
def ana(org):
    return make_member(org)


@pytest.fixture
def api(org):
    _, key = keys.create_key(org, "Zapier")

    def request(method, path, data=None, key=key):
        return call(Client(), method, f"/api/v1{path}", data, **{"X-API-Key": key})

    return request


# --- Cifrado y llaves ----------------------------------------------------------------------


def test_crypto_roundtrip():
    sealed = crypto.encrypt("pat-na1-secreto")
    assert "secreto" not in sealed
    assert crypto.decrypt(sealed) == "pat-na1-secreto"
    with pytest.raises(crypto.DecryptError):
        crypto.decrypt("no-es-fernet")


def test_key_is_shown_once_and_stored_hashed(org):
    owner = session_for(org, "owner")
    created = call(owner, "POST", "/api/integrations/keys", {"name": "Make"}).json()
    key = created["key"]
    assert key.startswith("rk_live_") and key.startswith(created["prefix"])
    row = ApiKey.objects.get()
    assert row.key_hash == hashlib.sha256(key.encode()).hexdigest()
    listed = call(owner, "GET", "/api/integrations/keys").json()
    assert set(listed[0]) == {"id", "name", "prefix", "created_at", "last_used_at"}


def test_revoked_key_stops_working(org, api):
    owner = session_for(org, "owner")
    assert api("GET", "/players").status_code == 200
    row = ApiKey.objects.get()
    assert row.last_used_at is not None
    path = f"/api/integrations/keys/{row.pk}"
    assert call(owner, "DELETE", path).status_code == 204
    assert api("GET", "/players").status_code == 401
    assert call(owner, "GET", "/api/integrations/keys").json() == []
    assert call(owner, "DELETE", path).status_code == 404


@pytest.mark.parametrize("key", ["", "rk_live_inventada", "otra", "rk_live_" + "x" * 500])
def test_bad_keys_get_401_with_message(api, key):
    response = api("GET", "/players", key=key)
    assert response.status_code == 401
    assert "X-API-Key" in response.json()["detail"]


# --- API pública ---------------------------------------------------------------------------


def test_event_scores_once(api, ana):
    body = {"external_id": "d1", "type": "deal.won", "player_email": "ANA@acme.co", "amount": 5}
    first = api("POST", "/events", body)
    assert first.status_code == 200, first.content
    assert (first.json()["status"], first.json()["points"]) == ("scored", 100)
    again = api("POST", "/events", body).json()
    assert again["duplicate"] is True and again["points"] == 0
    ana.refresh_from_db()
    assert ana.xp == 100


def test_event_without_player_is_unmatched(api):
    body = {"external_id": "d1", "type": "deal.won", "player_email": "nadie@acme.co"}
    assert api("POST", "/events", body).json()["status"] == "unmatched"


def test_batch_reports_each_item(api, ana):
    good = {"external_id": "c1", "type": "call.logged", "player_email": "ana@acme.co"}
    old = (timezone.now() - timedelta(days=60)).isoformat()
    events = [
        good,
        {**good, "external_id": "c2", "type": "SinPunto"},
        "basura",
        {**good, "external_id": "c3", "occurred_at": old},
        {**good, "external_id": "c4", "amount": -1},
        {"type": "call.logged"},
        good,
        {**good, "external_id": "c5"},
    ]
    response = api("POST", "/events/batch", {"events": events})
    assert response.status_code == 200, response.content
    results = response.json()["results"]
    assert [r["ok"] for r in results] == [True, False, False, False, False, False, True, True]
    assert [r["index"] for r in results] == list(range(8))
    assert all(r["error"] for r in results if not r["ok"])
    # Los motivos los lee una persona: en español y sin el texto de pydantic.
    errors = " ".join(r["error"] for r in results if not r["ok"])
    assert "value is" not in errors and "Field required" not in errors
    assert results[6]["result"]["duplicate"] is True
    ana.refresh_from_db()
    assert ana.xp == 20


def test_batch_limit(api):
    assert api("POST", "/events/batch", {"events": [{}] * 101}).status_code == 422
    assert api("POST", "/events/batch", {"events": []}).status_code == 422


def test_players_upsert(api, org):
    Team.objects.create(org=org, name="Bogotá")
    assert api("POST", "/players", {"email": "leo@acme.co"}).status_code == 422
    created = api("POST", "/players", {"email": "Leo@acme.co", "name": "Leo", "team": "bogotá"})
    assert created.json()["team"] == "Bogotá", created.content
    updated = api("POST", "/players", {"email": "leo@ACME.co", "name": "Leo Paz"}).json()
    assert (updated["id"], updated["name"], updated["team"]) == (
        created.json()["id"],
        "Leo Paz",
        "Bogotá",
    )
    assert api("POST", "/players", {"email": "leo@acme.co", "team": None}).json()["team"] is None
    assert api("POST", "/players", {"email": "leo@acme.co", "team": "Cali"}).status_code == 422
    assert api("GET", "/players/leo@acme.co").json()["name"] == "Leo Paz"
    assert api("GET", "/players/nadie@acme.co").status_code == 404
    member = Member.objects.get(org=org)
    assert member.role == "player"
    assert api("POST", "/players", {"email": "leo@acme.co", "is_active": False}).status_code == 200
    member.role = "owner"
    member.save()
    assert api("POST", "/players", {"email": "leo@acme.co", "is_active": False}).status_code == 409


def test_leaderboard(api, ana):
    api("POST", "/events", {"external_id": "1", "type": "deal.won", "player_email": ana.email})
    rows = api("GET", "/leaderboard?period=month").json()
    assert rows[0]["player"]["email"] == ana.email and rows[0]["xp"] == 100
    assert api("GET", "/leaderboard?period=year").status_code == 422


def test_public_api_is_isolated_by_org(api, ana):
    other = make_org("Otra")
    make_member(other, "ana@acme.co")
    make_member(other, "eva@otra.co")
    _, other_key = keys.create_key(other, "x")
    body = {"external_id": "d1", "type": "deal.won", "player_email": "ana@acme.co"}
    api("POST", "/events", body)
    # Mismo external_id en otra organización: no es un duplicado ni toca a la primera.
    assert api("POST", "/events", body, key=other_key).json()["duplicate"] is False
    ana.refresh_from_db()
    assert ana.xp == 100
    assert api("GET", "/players/eva@otra.co").status_code == 404
    assert [p["email"] for p in api("GET", "/players").json()] == ["ana@acme.co"]


def test_openapi_documents_the_key():
    schema = Client().get("/api/v1/openapi.json").json()
    assert set(schema["paths"]) == {
        "/api/v1/events",
        "/api/v1/events/batch",
        "/api/v1/hooks/{token}",
        "/api/v1/hooks/{token}/{event_type}",
        "/api/v1/players",
        "/api/v1/players/{email}",
        "/api/v1/leaderboard",
    }
    assert "X-API-Key" in json.dumps(schema["components"]["securitySchemes"])


# --- Roles y aislamiento de la API interna -------------------------------------------------

MATRIX = [
    ("GET", "/keys", None, "owner"),
    ("POST", "/keys", {"name": "x"}, "owner"),
    ("DELETE", "/keys/{id}", None, "owner"),
    ("GET", "/crm", None, "manager"),
    ("PUT", "/crm/hubspot", {"token": "t"}, "owner"),
    ("DELETE", "/crm/hubspot", None, "owner"),
    ("POST", "/crm/hubspot/sync", None, "manager"),
    ("GET", "/webhooks", None, "owner"),
    ("POST", "/webhooks", {"url": "https://x.co"}, "owner"),
    ("DELETE", "/webhooks/{id}", None, "owner"),
    ("POST", "/webhooks/{id}/test", None, "owner"),
]


@pytest.mark.parametrize(("method", "path", "data", "minimum"), MATRIX)
def test_roles(org, method, path, data, minimum):
    path = "/api/integrations" + path.format(id="6f1c7f0e-8f0b-4a53-9d2c-1c2f6f1b7a11")
    assert call(Client(), method, path, data).status_code == 401
    assert call(session_for(org, "player"), method, path, data).status_code == 403
    if minimum == "owner":
        assert call(session_for(org, "manager"), method, path, data).status_code == 403


def test_internal_ids_of_other_org_are_404(org):
    other = make_org("Otra")
    endpoint, _ = webhooks.create_endpoint(other, "https://otra.co/hook")
    row, _ = keys.create_key(other, "x")
    owner = session_for(org, "owner")
    assert call(owner, "DELETE", f"/api/integrations/webhooks/{endpoint.pk}").status_code == 404
    assert call(owner, "POST", f"/api/integrations/webhooks/{endpoint.pk}/test").status_code == 404
    assert call(owner, "DELETE", f"/api/integrations/keys/{row.pk}").status_code == 404
    assert call(owner, "GET", "/api/integrations/webhooks").json() == []
    assert WebhookEndpoint.objects.filter(pk=endpoint.pk).exists()


# --- Webhooks ------------------------------------------------------------------------------


class Receiver:
    """Servidor simulado al otro lado del webhook."""

    def __init__(self):
        self.requests = []
        self.status = 200
        self.delay = 0.0

    def __call__(self, request):
        self.requests.append(request)
        time.sleep(self.delay)
        return httpx.Response(self.status, headers={"location": "http://169.254.169.254/"})


@pytest.fixture
def dns(monkeypatch):
    table = {}
    monkeypatch.setattr(webhooks, "_lookup", lambda host, port: table.get(host, [PUBLIC_IP]))
    return table


@pytest.fixture
def receiver(monkeypatch, dns):
    server = Receiver()
    monkeypatch.setattr(
        webhooks,
        "_client",
        lambda timeout: httpx.Client(transport=httpx.MockTransport(server), timeout=timeout),
    )
    webhooks._local.spent = 0.0
    return server


def test_signature_matches_the_contract(org, receiver):
    _, secret = webhooks.create_endpoint(org, "https://crm.acme.co:8443/hook?a=1")
    webhooks.dispatch(org, "badge.earned", {"monto": Decimal("1.50"), "nombre": "Ñandú"})
    request = receiver.requests[0]
    parts = dict(p.split("=", 1) for p in request.headers["X-Racha-Signature"].split(","))
    expected = hmac.new(
        secret.encode(), parts["t"].encode() + b"." + request.content, hashlib.sha256
    ).hexdigest()
    assert hmac.compare_digest(expected, parts["v1"])
    assert abs(int(parts["t"]) - time.time()) < 5
    body = json.loads(request.content)
    assert body["topic"] == "badge.earned" and body["data"]["nombre"] == "Ñandú"
    assert body["id"] == request.headers["X-Racha-Delivery"]
    # Se conecta a la IP ya validada, con el dominio en Host y SNI.
    assert request.url.host == PUBLIC_IP and request.url.port == 8443
    assert request.url.query == b"a=1"
    assert request.headers["host"] == "crm.acme.co:8443"
    assert request.extensions["sni_hostname"] == "crm.acme.co"
    delivery = WebhookDelivery.objects.get()
    assert delivery.delivered_at and delivery.next_attempt_at is None
    assert delivery.response_status == 200 and delivery.attempts == 1


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.3.1",
        "192.168.1.1",
        "169.254.169.254",
        "100.100.100.200",
        "168.63.129.16",
        "0.0.0.0",
        "224.0.0.1",
        "::1",
        "::",
        "fe80::1",
        "fd00:ec2::254",
        "::ffff:127.0.0.1",
        "::ffff:169.254.169.254",
        "64:ff9b::a9fe:a9fe",
        "2002:7f00:1::",
        "ff02::1",
    ],
)
def test_ssrf_blocks_internal_addresses(dns, ip):
    dns["malo.co"] = [PUBLIC_IP, ip]
    with pytest.raises(webhooks.UnsafeUrl):
        webhooks.resolve_public("https://malo.co/x")


@pytest.mark.parametrize("ip", [PUBLIC_IP, "2606:2800:220:1:248:1893:25c8:1946"])
def test_ssrf_allows_public_addresses(dns, ip):
    dns["bueno.co"] = [ip]
    assert webhooks.resolve_public("https://bueno.co/x")[1] == ip


@pytest.mark.parametrize(
    "url", ["http://x.co", "ftp://x.co", "https://", "https://u:p@x.co", "file:///etc/passwd", "x"]
)
def test_ssrf_blocks_bad_urls(dns, url):
    with pytest.raises(webhooks.UnsafeUrl):
        webhooks.resolve_public(url)


@pytest.mark.parametrize(
    "url", ["https://127.0.0.1/", "https://[::1]/", "https://2130706433/", "https://0x7f.1/"]
)
def test_ssrf_blocks_literal_ips_with_real_resolver(url):
    with pytest.raises(webhooks.UnsafeUrl):
        webhooks.resolve_public(url)


def test_dns_rebinding_after_registration(org, receiver, dns):
    webhooks.create_endpoint(org, "https://cambia.co/hook")
    dns["cambia.co"] = ["169.254.169.254"]
    webhooks.dispatch(org, "level.up", {})
    assert receiver.requests == []
    assert WebhookDelivery.objects.get().next_attempt_at is not None


def test_redirects_are_not_followed(org, receiver):
    receiver.status = 302
    webhooks.create_endpoint(org, "https://a.co/hook")
    webhooks.dispatch(org, "level.up", {})
    assert len(receiver.requests) == 1
    delivery = WebhookDelivery.objects.get()
    assert delivery.response_status == 302 and delivery.delivered_at is None


def test_real_client_is_locked_down():
    client = webhooks._client(1)
    assert client.follow_redirects is False and client.trust_env is False


def test_retries_back_off_and_stop_at_six(org, receiver):
    receiver.status = 500
    webhooks.create_endpoint(org, "https://a.co/hook")
    webhooks.dispatch(org, "level.up", {})
    waits = []
    for _ in range(8):
        delivery = WebhookDelivery.objects.get()
        if delivery.next_attempt_at is None:
            break
        waits.append(delivery.next_attempt_at - timezone.now())
        assert webhooks.retry_pending(time.monotonic() + 5)["attempted"] == 0  # aún no vence
        WebhookDelivery.objects.update(next_attempt_at=timezone.now())
        webhooks.retry_pending(time.monotonic() + 5)
    assert WebhookDelivery.objects.get().attempts == 6 == len(receiver.requests)
    assert len(waits) == 5 and waits == sorted(waits)


def test_retry_delivers_and_ignores_disabled(org, receiver):
    endpoint, _ = webhooks.create_endpoint(org, "https://a.co/hook")
    with webhooks.queue_only():
        webhooks.dispatch(org, "level.up", {})
    assert receiver.requests == []
    endpoint.is_active = False
    endpoint.save()
    assert webhooks.retry_pending(time.monotonic() + 5)["attempted"] == 0
    endpoint.is_active = True
    endpoint.save()
    assert webhooks.retry_pending(time.monotonic() + 5) == {"attempted": 1, "delivered": 1}


def test_dispatch_never_raises(org, monkeypatch):
    webhooks.create_endpoint(org, "https://a.co/hook")
    monkeypatch.setattr(webhooks, "_attempt", lambda *a, **k: 1 / 0)
    webhooks.dispatch(org, "level.up", {})
    webhooks.dispatch(org, "level.up", {"x": object()})
    assert WebhookDelivery.objects.count() == 1


def test_slow_receiver_does_not_hold_the_request(org, receiver, monkeypatch):
    """Con un receptor colgado, 100 avisos cuestan un presupuesto, no 100 esperas."""
    monkeypatch.setattr(webhooks, "REQUEST_BUDGET", 0.6)
    monkeypatch.setattr(webhooks, "ATTEMPT_TIMEOUT", 0.3)
    receiver.delay = 1.0
    webhooks.create_endpoint(org, "https://lento.co/hook")
    started = time.monotonic()
    for i in range(100):
        webhooks.dispatch(org, "points.awarded", {"i": i})
    assert time.monotonic() - started < 2.5
    assert WebhookDelivery.objects.count() == 100
    assert WebhookDelivery.objects.filter(attempts=0, next_attempt_at__isnull=False).count() >= 97


@pytest.mark.django_db(transaction=True)
def test_event_reaches_the_webhook(org, api, ana, receiver):
    webhooks.create_endpoint(org, "https://a.co/hook")
    api("POST", "/events", {"external_id": "1", "type": "deal.won", "player_email": ana.email})
    bodies = [json.loads(r.content) for r in receiver.requests]
    awarded = next(b for b in bodies if b["topic"] == "points.awarded")
    assert awarded["data"]["points"] == 100


def test_webhook_endpoints_api(org, receiver, dns):
    owner = session_for(org, "owner")
    root = "/api/integrations/webhooks"
    dns["interno.co"] = ["10.0.0.1"]
    assert call(owner, "POST", root, {"url": "https://interno.co"}).status_code == 422
    created = call(owner, "POST", root, {"url": "https://a.co/hook"}).json()
    assert created["secret"].startswith("whsec_")
    assert "secret" not in call(owner, "GET", root).json()[0]
    tested = call(owner, "POST", f"{root}/{created['id']}/test").json()
    assert tested["last_status"] == 200 and tested["last_delivery_at"]
    receiver.status = 500
    assert call(owner, "POST", f"{root}/{created['id']}/test").json()["last_status"] == 500
    assert WebhookDelivery.objects.filter(next_attempt_at__isnull=False).count() == 0
    for i in range(4):
        assert call(owner, "POST", root, {"url": f"https://a.co/{i}"}).status_code == 200
    assert call(owner, "POST", root, {"url": "https://a.co/9"}).status_code == 409
    assert call(owner, "DELETE", f"{root}/{created['id']}").status_code == 204


# --- CRM simulados -------------------------------------------------------------------------


def iso(moment):
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class FakeCrm:
    def __init__(self):
        self.calls = []
        self.fail = []  # respuestas que salen antes que las buenas
        self.after_page = None  # algo que pasa entre una página y la siguiente

    def __call__(self, request):
        self.calls.append(request)
        if self.fail:
            return self.fail.pop(0)
        response = self.answer(request)
        if self.after_page and "search" in request.url.path:
            hook, self.after_page = self.after_page, None
            hook()
        return response


class FakeHubSpot(FakeCrm):
    """Imita la búsqueda: filtro GTE, orden ascendente y `after` por posición."""

    def __init__(self):
        super().__init__()
        self.objects = {"deals": [], "calls": [], "meetings": []}
        self.denied = set()

    def add(self, kind, id_, modified, owner="1", **props):
        props = {"hubspot_owner_id": owner, "hs_lastmodifieddate": iso(modified), **props}
        if kind == "deals":
            props = {
                "dealname": f"Negocio {id_}",
                "hs_is_closed_won": "true",
                "closedate": iso(modified),
                **props,
            }
        self.objects[kind].append({"id": str(id_), "properties": props})

    def answer(self, request):
        assert request.headers["authorization"] == "Bearer pat-1"
        if "/owners/" in request.url.path:
            page = {
                None: {
                    "results": [{"id": "1", "email": "Ana@acme.co"}],
                    "paging": {"next": {"after": "1"}},
                },
                "1": {"results": [{"id": "2", "email": "leo@acme.co"}]},
            }
            return httpx.Response(200, json=page[request.url.params.get("after")])
        kind = request.url.path.split("/")[-2]
        if kind in self.denied:
            return httpx.Response(403, json={})
        body = json.loads(request.content)
        rows = self.objects[kind]
        for group in body.get("filterGroups", []):
            for f in group["filters"]:
                name, value = f["propertyName"], f["value"]
                if f["operator"] == "GTE":
                    rows = [r for r in rows if self.ms(r) >= int(value)]
                else:
                    rows = [r for r in rows if r["properties"].get(name) == value]
        rows = sorted(rows, key=self.ms)
        start, limit = int(body.get("after", 0)), body["limit"]
        data = {"total": len(rows), "results": rows[start : start + limit]}
        if start + limit < len(rows):
            data["paging"] = {"next": {"after": str(start + limit)}}
        return httpx.Response(200, json=data)

    @staticmethod
    def ms(row):
        return hubspot.millis(datetime.fromisoformat(row["properties"]["hs_lastmodifieddate"]))


class FakePipedrive(FakeCrm):
    def __init__(self):
        super().__init__()
        self.deals, self.activities = [], []

    def answer(self, request):
        assert request.headers["x-api-token"] == "pat-1"
        assert "api_token" not in str(request.url)
        if request.url.path == "/v1/users/me":
            return httpx.Response(200, json={"success": True, "data": {"id": 1}})
        if request.url.path == "/v1/users":
            users = [{"id": 1, "email": "ana@acme.co"}, {"id": 2, "email": "x@acme.co"}]
            return httpx.Response(200, json={"success": True, "data": users})
        params = request.url.params
        rows = getattr(self, request.url.path.split("/")[-1])
        if "updated_since" in params:
            assert "." not in params["updated_since"] and params["sort_by"] == "update_time"
            since = datetime.fromisoformat(params["updated_since"])
            rows = [r for r in rows if datetime.fromisoformat(r["update_time"]) >= since]
        if params.get("status"):
            rows = [r for r in rows if r["status"] == params["status"]]
        if params.get("done"):
            rows = [r for r in rows if r["done"]]
        rows = sorted(rows, key=lambda r: r["update_time"])
        start, limit = int(params.get("cursor", 0)), int(params["limit"])
        following = str(start + limit) if start + limit < len(rows) else None
        return httpx.Response(
            200,
            json={
                "success": True,
                "data": rows[start : start + limit],
                "additional_data": {"next_cursor": following},
            },
        )


@pytest.fixture
def sleeps(monkeypatch):
    waited = []
    monkeypatch.setattr(base.CrmClient, "_pause", lambda self, s: waited.append(s) if s > 0 else 0)
    return waited


@pytest.fixture
def hub(monkeypatch, sleeps):
    fake = FakeHubSpot()
    monkeypatch.setattr(base.CrmClient, "transport", httpx.MockTransport(fake))
    monkeypatch.setattr(hubspot, "PAGE_SIZE", 2)
    return fake


@pytest.fixture
def pipe(monkeypatch, sleeps):
    fake = FakePipedrive()
    monkeypatch.setattr(base.CrmClient, "transport", httpx.MockTransport(fake))
    monkeypatch.setattr(pipedrive, "PAGE_SIZE", 2)
    return fake


def connect(org, provider="hubspot"):
    return CrmConnection.objects.create(
        org=org,
        provider=provider,
        token_encrypted=crypto.encrypt("pat-1"),
        cursor=timezone.now() - sync.FIRST_SYNC,
    )


def run(connection, budget=20.0):
    claimed = sync.claim(connection.pk)
    assert claimed
    return sync.sync_claimed(connection.pk, claimed, time.monotonic() + budget)


def ago(**kwargs):
    return timezone.now() - timedelta(**kwargs)


def test_hubspot_imports_everything_across_pages(org, ana, hub):
    for i in range(5):
        hub.add("deals", i, ago(hours=10 - i), amount="1000")
    hub.add("deals", 99, ago(hours=1), hs_is_closed_won="false")
    hub.add("calls", 1, ago(hours=3), hs_call_title="Demo", hs_timestamp=iso(ago(hours=3)))
    hub.add("calls", 2, ago(hours=3), hs_call_status="QUEUED")
    conn = connect(org)
    result = run(conn)
    assert (result.imported, result.scored, result.unmatched, result.error) == (6, 6, 0, "")
    ana.refresh_from_db()
    assert ana.xp == 510
    assert set(Event.objects.values_list("external_id", flat=True)) == {
        *(f"deal:{i}:won" for i in range(5)),
        "call:1",
    }
    conn.refresh_from_db()
    assert conn.status == "ok" and conn.last_synced_at and conn.claimed_until is None
    assert ago(minutes=6) < conn.cursor < ago(minutes=4)


def test_resync_is_idempotent(org, ana, hub):
    hub.add("deals", 1, ago(minutes=1))
    conn = connect(org)
    assert run(conn).imported == 1
    hub.calls.clear()
    assert run(conn).imported == 0
    # El solape lo releyó, pero sin pedir dueños ni volver a sumar.
    assert not [c for c in hub.calls if "/owners/" in c.url.path]
    ana.refresh_from_db()
    assert ana.xp == 100


def test_hubspot_same_timestamp_across_pages(org, ana, hub):
    """Una edición masiva deja muchos registros con la misma marca: no se pierde ninguno."""
    moment = ago(hours=2)
    for i in range(7):
        hub.add("deals", i, moment)
    hub.add("deals", 100, ago(hours=1))
    assert run(connect(org)).imported == 8


def test_hubspot_record_modified_while_paging(org, ana, hub):
    """Si un negocio ya leído cambia a mitad de camino, los siguientes no se saltan."""
    for i in range(6):
        hub.add("deals", i, ago(hours=10 - i))

    def edit_first():
        hub.objects["deals"][0]["properties"]["hs_lastmodifieddate"] = iso(ago(minutes=1))

    hub.after_page = edit_first
    assert run(connect(org)).imported == 6


def test_limit_per_run_resumes_from_cursor(org, ana, hub, monkeypatch):
    monkeypatch.setattr(sync, "MAX_NEW_EVENTS", 3)
    moment = ago(hours=5)
    for i in range(8):
        hub.add("deals", i, moment)  # misma marca: el cursor no puede avanzar y aun así termina
    conn = connect(org)
    before = conn.cursor
    assert [run(conn).imported for _ in range(4)] == [3, 3, 2, 0]
    conn.refresh_from_db()
    assert conn.cursor > before


def test_cursor_waits_for_the_slowest_stream(org, ana, hub):
    hub.add("deals", 1, ago(hours=2))
    hub.denied = {"calls"}
    conn = connect(org)
    before = conn.cursor
    result = run(conn)
    assert result.imported == 1 and "permisos" in result.error
    conn.refresh_from_db()
    assert conn.cursor == before and conn.status == "error"
    hub.denied = set()
    hub.add("calls", 1, ago(hours=3))
    assert run(conn).imported == 1


def test_first_sync_only_brings_seven_days(org, ana, hub):
    hub.add("deals", 1, ago(days=8))
    hub.add("deals", 2, ago(hours=1), closedate=iso(ago(days=20)))  # viejo, editado hoy
    hub.add("deals", 3, ago(days=6))
    hub.add("deals", 4, ago(hours=1), closedate=iso(timezone.now() + timedelta(days=5)))
    assert run(connect(org)).imported == 2
    assert Event.objects.get(external_id="deal:4:won").occurred_at < timezone.now()


def test_owner_without_player_is_unmatched(org, ana, hub):
    hub.add("deals", 1, ago(hours=1), owner="2")
    hub.add("deals", 2, ago(hours=1), owner="")
    result = run(connect(org))
    assert (result.imported, result.scored, result.unmatched) == (2, 0, 2)
    assert Event.objects.get(external_id="deal:1:won").player_email == "leo@acme.co"


def test_hubspot_meetings_and_currency(org, ana, hub):
    future = timezone.now() + timedelta(days=2)
    past = ago(hours=5)
    base_props = {"hs_createdate": iso(ago(hours=6))}
    hub.add("meetings", 1, ago(hours=1), hs_meeting_start_time=iso(future), **base_props)
    hub.add(
        "meetings",
        2,
        ago(hours=1),
        hs_meeting_start_time=iso(past),
        hs_meeting_outcome="COMPLETED",
        **base_props,
    )
    hub.add(
        "meetings",
        3,
        ago(hours=1),
        hs_meeting_start_time=iso(past),
        hs_meeting_outcome="COMPLETED",
        hs_createdate=iso(ago(hours=1)),
    )
    hub.add(
        "meetings",
        4,
        ago(hours=1),
        hs_meeting_start_time=iso(future),
        hs_meeting_outcome="CANCELED",
        **base_props,
    )
    hub.add(
        "deals",
        1,
        ago(hours=1),
        amount="10",
        deal_currency_code="USD",
        amount_in_home_currency="40000",
    )
    run(connect(org))
    assert set(Event.objects.filter(type__startswith="meeting").values_list("external_id")) == {
        ("meeting:1:booked",),
        ("meeting:2:booked",),
        ("meeting:2:held",),
        ("meeting:3:held",),
    }
    assert Event.objects.get(type="deal.won").amount == 40000


def test_429_waits_and_continues(org, ana, hub, sleeps):
    hub.add("deals", 1, ago(hours=1))
    hub.fail = [httpx.Response(429, headers={"Retry-After": "3"}, json={})]
    assert run(connect(org)).imported == 1
    assert 3.0 in sleeps


def test_429_gives_up_without_losing_progress(org, ana, hub):
    hub.add("deals", 1, ago(hours=1))
    conn = connect(org)
    before = conn.cursor
    hub.fail = [httpx.Response(429, headers={"Retry-After": "600"}, json={})]
    result = run(conn)
    assert result.imported == 0 and "esperar" in result.error
    assert len(hub.calls) == 1
    conn.refresh_from_db()
    assert conn.cursor == before and conn.status == "error"
    assert run(conn).imported == 1


def test_daily_quota_is_not_retried(org, ana, hub):
    hub.fail = [httpx.Response(429, json={"policyName": "DAILY"})]
    assert "esperar" in run(connect(org)).error
    assert len(hub.calls) == 1


def test_revoked_token_and_outage(org, ana, hub):
    conn = connect(org)
    hub.fail = [httpx.Response(401, json={})]
    assert "rechazó el token" in run(conn).error
    hub.fail = [httpx.Response(503)] * 3
    assert "problemas" in run(conn).error
    hub.fail = [httpx.Response(200, text="<html>")]
    assert "no entendemos" in run(conn).error


def test_exhausted_budget_is_not_an_error(org, ana, hub):
    hub.add("deals", 1, ago(hours=1))
    conn = connect(org)
    before = conn.cursor
    result = run(conn, budget=0.0)
    assert result.imported == 0 and result.error == ""
    conn.refresh_from_db()
    assert conn.cursor == before


def test_pipedrive_deals_and_activities(org, ana, pipe):
    def z(moment):
        return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    for i in range(5):
        pipe.deals.append(
            {
                "id": i,
                "title": f"Trato {i}",
                "owner_id": 1,
                "status": "won",
                "value": 500,
                "currency": "COP" if i else "USD",
                "won_time": z(ago(hours=8)),
                "update_time": z(ago(hours=7)),  # todos en el mismo segundo
            }
        )
    pipe.deals.append({**pipe.deals[0], "id": 9, "status": "open"})
    activity = {
        "owner_id": 1,
        "done": True,
        "subject": "Seguimiento",
        "marked_as_done_time": z(ago(hours=2)),
        "update_time": z(ago(hours=2)),
    }
    pipe.activities += [
        {**activity, "id": 1, "type": "call"},
        {**activity, "id": 2, "type": "meeting"},
        {**activity, "id": 3, "type": "task"},
        {**activity, "id": 4, "type": "call", "done": False},
        {**activity, "id": 5, "type": "call", "is_deleted": True},
        {**activity, "id": 6, "type": "email", "owner_id": 2},
    ]
    conn = connect(org, "pipedrive")
    result = run(conn)
    assert (result.imported, result.scored, result.unmatched, result.error) == (8, 6, 1, "")
    assert Event.objects.get(external_id="deal:1:won").amount == 500
    assert Event.objects.get(external_id="deal:0:won").amount is None  # otra moneda
    assert Event.objects.get(external_id="activity:2").type == "meeting.held"
    assert run(conn).imported == 0


def test_pipedrive_429_uses_ratelimit_reset(org, ana, pipe, sleeps):
    pipe.fail = [httpx.Response(429, headers={"x-ratelimit-reset": "2"}, json={})]
    assert run(connect(org, "pipedrive")).error == ""
    assert 2.0 in sleeps


def test_crm_api_flow(org, ana, hub):
    owner, manager = session_for(org, "owner"), session_for(org, "manager")
    root = "/api/integrations/crm"
    listed = call(manager, "GET", root).json()
    assert [(c["provider"], c["connected"], c["status"]) for c in listed] == [
        ("hubspot", False, None),
        ("pipedrive", False, None),
    ]
    assert call(manager, "POST", f"{root}/hubspot/sync").status_code == 404
    hub.fail = [httpx.Response(401, json={})]
    rejected = call(owner, "PUT", f"{root}/hubspot", {"token": "pat-1"})
    assert rejected.status_code == 422 and not CrmConnection.objects.exists()
    connected = call(owner, "PUT", f"{root}/hubspot", {"token": " pat-1 "})
    assert connected.json()["connected"] is True, connected.content
    assert "pat-1" not in CrmConnection.objects.get().token_encrypted
    hub.add("deals", 1, ago(hours=1))
    synced = call(manager, "POST", f"{root}/hubspot/sync")
    assert synced.json() == {"imported": 1, "scored": 1, "unmatched": 0}
    hub.fail = [httpx.Response(401, json={})]
    failed = call(manager, "POST", f"{root}/hubspot/sync")
    assert failed.status_code == 502 and "token" in failed.json()["detail"]
    assert call(manager, "GET", root).json()[0]["status"] == "error"
    sync.claim(CrmConnection.objects.get().pk)
    assert call(manager, "POST", f"{root}/hubspot/sync").status_code == 409
    cursor = CrmConnection.objects.get().cursor
    assert call(owner, "PUT", f"{root}/hubspot", {"token": "pat-1"}).json()["status"] == "ok"
    assert CrmConnection.objects.get().cursor == cursor  # reconectar no pierde lo pendiente
    assert call(owner, "PUT", f"{root}/zoho", {"token": "x"}).status_code == 422
    assert call(owner, "PUT", f"{root}/hubspot", {"token": "a\nb"}).status_code == 422
    assert call(owner, "DELETE", f"{root}/hubspot").status_code == 204
    assert not CrmConnection.objects.exists()


# --- Refresco de la Arena y reclamo --------------------------------------------------------

REFRESH = "/api/integrations/crm/refresh"


def age_attempt(**kwargs):
    CrmConnection.objects.update(last_attempt_at=ago(**kwargs))


def test_refresh_respects_the_minute(org, ana, hub):
    player = session_for(org, "player")
    assert call(Client(), "POST", REFRESH).status_code == 401
    assert call(player, "POST", REFRESH).json() == {"synced": False}
    connect(org)
    connect(make_org("Otra"))
    hub.add("deals", 1, ago(hours=1))
    assert call(player, "POST", REFRESH).json() == {"synced": True}
    assert CrmConnection.objects.filter(last_attempt_at__isnull=True).count() == 1  # la otra, no
    calls = len(hub.calls)
    assert call(player, "POST", REFRESH).json() == {"synced": False}
    assert len(hub.calls) == calls
    CrmConnection.objects.filter(org=org).update(last_attempt_at=ago(seconds=61))
    assert call(player, "POST", REFRESH).json() == {"synced": True}


def test_refresh_survives_crm_errors_and_waits_longer(org, ana, hub):
    player = session_for(org, "player")
    connect(org)
    hub.fail = [httpx.Response(401, json={})]
    response = call(player, "POST", REFRESH)
    assert (response.status_code, response.json()) == (200, {"synced": False})
    calls = len(hub.calls)
    age_attempt(seconds=90)
    assert call(player, "POST", REFRESH).json() == {"synced": False}
    assert len(hub.calls) == calls
    age_attempt(minutes=6)
    assert call(player, "POST", REFRESH).json() == {"synced": True}


def test_claim_expires_if_the_process_dies(org):
    conn = connect(org)
    first = sync.claim(conn.pk)
    assert first and sync.claim(conn.pk) is None
    CrmConnection.objects.update(claimed_until=ago(seconds=1))
    second = sync.claim(conn.pk)
    assert second
    # El primero revive tarde: ya no puede soltar un reclamo ajeno.
    sync.sync_claimed(conn.pk, first, time.monotonic())
    conn.refresh_from_db()
    assert conn.claimed_until == second


def test_unexpected_failure_releases_the_claim(org, hub, monkeypatch):
    conn = connect(org)
    monkeypatch.setattr(sync, "_run", lambda *a: 1 / 0)
    assert run(conn).error
    conn.refresh_from_db()
    assert conn.claimed_until is None and conn.status == "error"


@pytest.mark.skipif(connection.vendor != "postgresql", reason="los candados se prueban en Postgres")
@pytest.mark.django_db(transaction=True)
def test_concurrent_refresh_syncs_once(org, ana, hub):
    connect(org)
    hub.add("deals", 1, ago(hours=1))
    original, barrier, results = hub.answer, threading.Barrier(6), []

    def slow(request):
        time.sleep(0.05)
        return original(request)

    hub.answer = slow

    def worker():
        try:
            fresh = Organization.objects.get(pk=org.pk)
            barrier.wait(timeout=10)
            results.append(sync.refresh(fresh))
        finally:
            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    close_old_connections()
    assert sorted(results) == [False] * 5 + [True]
    assert len([c for c in hub.calls if "/deals/search" in c.url.path]) == 1
    ana.refresh_from_db()
    assert ana.xp == 100


# --- Cron ----------------------------------------------------------------------------------


def tick(token="dev-cron"):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return call(Client(), "GET", "/api/cron/tick", **headers)


def test_cron_requires_its_secret(org, settings):
    settings.CRON_SECRET = "dev-cron"
    assert tick(None).status_code == 401
    assert tick("otro").status_code == 401
    assert tick("ñ").status_code == 401
    assert call(session_for(org, "owner"), "GET", "/api/cron/tick").status_code == 401
    assert tick().status_code == 200


def test_cron_syncs_and_delivers(org, ana, hub, receiver, settings):
    settings.CRON_SECRET = "dev-cron"
    connect(org)
    broken = connect(make_org("Otra"))
    CrmConnection.objects.filter(pk=broken.pk).update(token_encrypted="roto")
    hub.add("deals", 1, ago(hours=1))
    webhooks.create_endpoint(org, "https://a.co/hook")
    with webhooks.queue_only():
        webhooks.dispatch(org, "level.up", {})
    report = tick().json()
    assert report["crm"] == {"connections": 2, "errors": 1, "imported": 1}
    assert report["webhooks"]["delivered"] == 1


def test_cron_step_failure_does_not_stop_the_rest(monkeypatch):
    monkeypatch.setattr(cron, "delete_expired_demos", lambda deadline: 1 / 0)
    report = cron.tick()
    assert report["demos_deleted"] == "error" and report["crm"]["connections"] == 0


def make_demo(name, age_hours, is_demo=True):
    org = make_org(name, is_demo=is_demo)
    member = make_member(org, f"{name}@demo.co", "owner", with_user=True)
    reward = Reward.objects.create(org=org, name="Café", cost=1)
    Redemption.objects.create(reward=reward, member=member, cost=1, resolved_by=member)
    LedgerEntry.objects.create(
        org=org, member=member, kind="rule", xp=1, reason="x", occurred_at=timezone.now()
    )
    keys.create_key(org, "x")
    Organization.objects.filter(pk=org.pk).update(created_at=ago(hours=age_hours))
    return org, member


def test_only_expired_demos_are_deleted():
    expired, expired_member = make_demo("vieja", 25)
    fresh, _ = make_demo("nueva", 23)
    real, real_member = make_demo("real", 1000, is_demo=False)
    # Alguien de la organización real también entró a la demo: su cuenta se queda.
    Member.objects.create(org=expired, user=real_member.user, name="R", email="r@demo.co")
    assert cron.delete_demo(real.pk) is False
    assert cron.delete_demo(fresh.pk) is False
    assert cron.delete_expired_demos(time.monotonic() + 5) == 1
    assert set(Organization.objects.values_list("pk", flat=True)) == {fresh.pk, real.pk}
    assert not User.objects.filter(pk=expired_member.user_id).exists()
    assert User.objects.count() == 2
    assert Redemption.objects.count() == 2 and LedgerEntry.objects.count() == 2
