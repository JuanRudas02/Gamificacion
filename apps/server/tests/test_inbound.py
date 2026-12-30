"""Enlaces de entrada para GoHighLevel, n8n, Zapier y Make."""

import json
from decimal import Decimal
from urllib.parse import urlencode

import pytest
from django.test import Client

from game.models import Event
from integrations import inbound
from integrations.models import InboundHook
from tests.helpers import client_for, make_member, make_org, make_rule

pytestmark = pytest.mark.django_db


@pytest.fixture
def org():
    org = make_org()
    make_rule(org, "deal.won", 100)
    make_rule(org, "call.logged", 10)
    return org


@pytest.fixture
def ana(org):
    return make_member(org, email="ana@acme.co")


@pytest.fixture
def send(org):
    def request(body, kind="deal.won", provider="gohighlevel", **options):
        hook = InboundHook.objects.filter(org=org, provider=provider).first()
        path = inbound.path_of(hook or inbound.create_hook(org, provider))
        if kind:
            path += f"/{kind}"
        options.setdefault("content_type", "application/json")
        # Sin cookies ni CSRF, como llega de verdad.
        return Client(enforce_csrf_checks=True).post(path, body, **options)

    return request


def ghl(**changes):
    """Las claves que documenta la acción Webhook de GoHighLevel. `email` es el del CLIENTE."""
    return {
        "first_name": "Carlos",
        "email": "cliente@gmail.com",
        "phone": "+573001112233",
        "contact_id": "contacto-1",
        "id": "op-1",
        "opportunity_name": "Contrato Alpina",
        "status": "won",
        "lead_value": 12500000,
        "pipeline_id": "p1",
        "user": {"firstName": "Ana", "email": "ana@acme.co"},
        "workflow": {"id": "w1", "name": "Racha"},
        "customData": {},
        **changes,
    }


def test_gohighlevel_deal_scores_the_seller_once(send, ana):
    first = send(ghl())
    assert first.status_code == 200, first.content
    assert (first.json()["status"], first.json()["points"]) == ("scored", 100)
    assert send(ghl()).json()["duplicate"] is True
    event = Event.objects.get()
    assert (event.member, event.source, event.title) == (ana, "gohighlevel", "Contrato Alpina")
    assert event.amount == Decimal(12500000)
    assert "cliente@gmail.com" not in json.dumps(event.payload)  # no guardamos datos del cliente


def test_customer_email_is_never_taken_as_the_seller(send, ana):
    response = send(ghl(user=None))
    assert response.status_code == 422
    assert "vendedor" in response.json()["detail"]
    assert not Event.objects.exists()
    assert "vendedor" in InboundHook.objects.get().last_error
    assert send(ghl(user=None, customData={"vendedor": "ana@acme.co"})).json()["points"] == 100
    assert InboundHook.objects.get().last_error == ""


def test_open_opportunity_is_not_a_win(send, ana):
    response = send(ghl(status="open"))
    assert response.status_code == 422 and "ganada" in response.json()["detail"]


def test_contact_id_does_not_identify_a_deal(send, ana):
    assert "id del negocio" in send(ghl(id="contacto-1")).json()["detail"]


def test_same_deal_can_give_one_event_per_type(send, ana):
    assert send(ghl(), "proposal.sent").json()["duplicate"] is False
    assert send(ghl()).json()["points"] == 100


def test_activity_without_id_counts_once_a_day(send, ana):
    body = {"vendedor": "ana@acme.co", "cliente": "Alpina"}
    assert send(body, "call.logged", "n8n").json()["points"] == 10
    assert send(body, "call.logged", "n8n").json()["duplicate"] is True
    assert send({**body, "cliente": "Nutresa"}, "call.logged", "n8n").json()["points"] == 10


def test_form_and_wrapped_json_with_type_inside(send, ana):
    form = {"evento": "deal.won", "vendedor": "ANA@acme.co", "id": "7", "monto": "$ 1.500.000"}
    response = send(urlencode(form), "", content_type="application/x-www-form-urlencoded")
    assert response.json()["points"] == 100, response.content
    assert Event.objects.get().amount == 1500000
    assert send([{**form, "id": 8}], "", "n8n").json()["points"] == 100


@pytest.mark.parametrize(
    ("raw", "value"),
    [
        ("$ 12.500.000", "12500000"),
        ("12,500,000.50", "12500000.50"),
        ("12.500.000,50", "12500000.50"),
        ("1500.5", "1500.5"),
        ("1.500", "1500"),
        ("COP 900000", "900000"),
    ],
)
def test_amounts_as_people_write_them(raw, value):
    assert inbound.parse_amount(raw) == Decimal(value)


@pytest.mark.parametrize(
    "body",
    ["no es json", [], [1, 2], ghl(lead_value="mucho"), ghl(user={"email": "no-es-correo"})],
)
def test_bad_data_explains_itself(send, ana, body):
    response = send(body)
    assert response.status_code == 422
    assert response.json()["detail"]
    assert InboundHook.objects.get().last_error
    assert not Event.objects.exists()


def test_unknown_seller_is_kept_for_later(send, org):
    assert send(ghl()).json()["status"] == "unmatched"


def test_owner_manages_links_and_rotation_kills_the_old_one(org, ana):
    owner = client_for(make_member(org, "owner", account=True))
    manager = client_for(make_member(org, "manager", account=True))
    player = client_for(make_member(org, account=True))
    base = "/api/integrations/hooks"
    assert player.get(base).status_code == 403
    assert manager.post(f"{base}/n8n").status_code == 403
    assert owner.post(f"{base}/inventado").status_code == 422

    old = owner.post(f"{base}/n8n").json()["path"]
    new = owner.post(f"{base}/n8n").json()["path"]
    body = {"vendedor": "ana@acme.co", "id": 1}
    post = {"data": body, "content_type": "application/json"}
    assert Client().post(f"{old}/deal.won", **post).status_code == 404
    assert Client().post(f"{new}/deal.won", **post).status_code == 200

    rows = {row["provider"]: row for row in owner.get(base).json()}
    assert rows["n8n"]["path"] == new and rows["n8n"]["last_received_at"]
    assert rows["gohighlevel"]["connected"] is False
    seen = {row["provider"]: row for row in manager.get(base).json()}["n8n"]
    assert seen["connected"] is True and seen["path"] is None
    assert new.rsplit("/", 1)[1] not in InboundHook.objects.get().token_encrypted

    assert owner.delete(f"{base}/n8n").status_code == 204
    assert Client().post(f"{new}/deal.won", **post).status_code == 404


@pytest.mark.parametrize("token", ["rh_inventado", "otro", "rh_" + "x" * 300])
def test_fake_links_get_404(token):
    path = f"/api/v1/hooks/{token}"
    assert Client().post(path, {}, content_type="application/json").status_code == 404
    assert Client().post(f"{path}/deal.won", {}, content_type="application/json").status_code == 404
