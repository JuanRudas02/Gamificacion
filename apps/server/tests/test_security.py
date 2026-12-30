"""Regresiones de la revisión de seguridad. Cada prueba reproduce un ataque concreto."""

import json
import re
from datetime import timedelta
from email.parser import Parser
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.test import Client
from django.utils import timezone

from config.api import internal_api, public_api
from core.models import Invite, Organization, User
from core.ratelimit import client_ip
from tests.helpers import PASSWORD, client_for, make_member, make_org

pytestmark = pytest.mark.django_db
ROOT = Path(__file__).resolve().parents[3]


def call(client, method, path, body=None, **extra):
    return getattr(client, method)(
        f"/api{path}", json.dumps(body), content_type="application/json", **extra
    )


def new_token(session, member) -> str:
    response = call(session, "post", f"/members/{member.id}/invite")
    assert response.status_code == 200, response.content
    return response.json()["url"].rsplit("/", 1)[1]


def test_fresh_invites_are_not_a_password_oracle():
    """Con enlaces nuevos de su organización, cualquiera probaba claves ajenas sin límite."""
    victim = make_member(make_org(name="Víctima"), "owner", account=True)
    evil = make_org(name="Atacante")
    session = client_for(make_member(evil, "owner", account=True))
    bait = make_member(evil, email=victim.email)

    def guess(password, ip="198.51.100.1"):
        path = f"/auth/invite/{new_token(session, bait)}"
        return call(Client(REMOTE_ADDR=ip), "post", path, {"password": password}).status_code

    assert [guess(f"mala-{i}-clave") for i in range(9)] == [409] * 8 + [429]
    assert guess(PASSWORD) == 429
    # Cambiar de IP tampoco sirve: el tope por cuenta es el mismo que al entrar.
    codes = [guess(f"otra-{i}-clave", ip=f"198.51.100.{i + 2}") for i in range(50)]
    assert codes[-1] == 429


def test_person_with_an_account_can_still_join_after_a_typo():
    person = make_member(make_org(name="Una"), account=True)
    other = make_org(name="Otra")
    session = client_for(make_member(other, "owner", account=True))
    path = f"/auth/invite/{new_token(session, make_member(other, email=person.email))}"
    assert call(Client(), "post", path, {"password": "me-equivoque-9"}).status_code == 409
    assert call(Client(), "post", path, {"password": PASSWORD}).status_code == 200


def test_client_cannot_choose_its_ip():
    """Copia el armado del entorno WSGI de Vercel (vercel_runtime/vc_init.py)."""
    headers = Parser().parsestr(
        "x-forwarded-for: 203.0.113.9\nx-real-ip: 203.0.113.9\n"
        "X_Real_IP: 1.2.3.4\nX_Forwarded_For: 1.2.3.4\n\n"
    )
    meta = {"REMOTE_ADDR": headers.get("x-forwarded-for")}
    meta |= {"HTTP_" + k.replace("-", "_").upper(): v for k, v in headers.items()}
    assert meta["HTTP_X_REAL_IP"] == "1.2.3.4"  # la cabecera falsa sí pisa a la legítima
    assert client_ip(SimpleNamespace(META=meta)) == "203.0.113.9"


def test_rotating_inside_an_ipv6_network_does_not_reset_limits():
    codes = [
        call(
            Client(REMOTE_ADDR=f"2001:db8::{i:x}"),
            "post",
            "/auth/signup",
            {"company": "A", "name": "B", "email": f"a{i}@b.co", "password": PASSWORD},
        ).status_code
        for i in range(21)
    ]
    assert codes == [200] * 20 + [429]


def test_demos_cannot_fill_the_database(settings, monkeypatch):
    settings.DEMO_ENABLED = True
    monkeypatch.setattr("core.api.MAX_DEMOS", 2)
    monkeypatch.setattr(
        "core.api.create_demo_org",
        lambda: make_member(make_org(is_demo=True), "owner", account=True),
    )

    def start(ip):
        return call(Client(REMOTE_ADDR=f"203.0.113.{ip}"), "post", "/auth/demo").status_code

    assert [start(ip) for ip in range(3)] == [200, 200, 503]
    # Las vencidas dejan sitio sin esperar al cron.
    first = Organization.objects.filter(is_demo=True).first()
    Organization.objects.filter(pk=first.pk).update(created_at=timezone.now() - timedelta(days=2))
    assert start(9) == 200
    assert not Organization.objects.filter(pk=first.pk).exists()


@pytest.mark.parametrize("change", [{"email": "correcto@acme.co"}, {"is_active": False}])
def test_old_link_dies_when_the_person_changes(change):
    """El enlace enviado al correo equivocado creaba la cuenta con el correo ya corregido."""
    org = make_org()
    session = client_for(make_member(org, "manager", account=True))
    person = make_member(org, email="equivocado@acme.co")
    path = f"/auth/invite/{new_token(session, person)}"
    assert call(session, "patch", f"/members/{person.id}", {"name": "Eva"}).status_code == 200
    assert Client().get(f"/api{path}").status_code == 200
    assert call(session, "patch", f"/members/{person.id}", change).status_code == 200
    call(session, "patch", f"/members/{person.id}", {"is_active": True})
    assert call(Client(), "post", path, {"password": PASSWORD}).status_code == 404
    assert not Invite.objects.exists() and User.objects.count() == 1


def test_docs_only_run_verified_scripts(client):
    """La documentación comparte origen con la sesión: nada del CDN sin versión fija y hash."""
    html = client.get("/api/v1/docs").content.decode()
    tags = [t for t in re.findall(r"<(?:script|link)[^>]+>", html) if "https://" in t]
    assert len(tags) == 2 and all('integrity="sha384-' in tag for tag in tags)
    base = re.search(r"https://cdn\.jsdelivr\.net/npm/swagger-ui-dist@\d+\.\d+\.\d+/", html)[0]
    rules = json.loads((ROOT / "vercel.json").read_text())["headers"]
    docs = next(r for r in rules if r["source"] == "/api/v1/docs")["headers"][0]["value"]
    assert docs.count(base) == 2 and docs.count("https://") == 2


def test_every_route_rejects_anonymous_calls():
    """Recorre las rutas registradas: una nueva sin autenticación hace fallar esta prueba."""
    public = {
        "/api/auth/csrf", "/api/auth/signup", "/api/auth/login", "/api/auth/demo",
        "/api/auth/invite/{token}",
        # Aquí el enlace es la credencial: test_inbound prueba que uno falso o viejo da 404.
        "/api/v1/hooks/{token}", "/api/v1/hooks/{token}/{event_type}",
    }  # fmt: skip
    seen = 0
    for api, prefix in ((internal_api, "/api"), (public_api, "/api/v1")):
        for router_prefix, router in api._routers:
            for path, view in router.path_operations.items():
                full = re.sub("//+", "/", f"{prefix}/{router_prefix}/{path}")
                if full in public:
                    continue
                url = re.sub(r"\{provider\}", "hubspot", full)
                url = re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000000", url)
                for operation in view.operations:
                    for method in operation.methods:
                        response = Client().generic(method, url)
                        assert response.status_code == 401, (method, full)
                        seen += 1
    assert seen > 50
