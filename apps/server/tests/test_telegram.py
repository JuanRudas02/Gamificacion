"""Avisos por Telegram con un servidor simulado. Nada sale a la red."""

import json
import time
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from django.test import Client
from django.utils import timezone

from game import engine
from integrations import telegram, webhooks
from integrations.models import TelegramChat, TelegramCode, TelegramMessage
from tests.helpers import (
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
TOKEN = "123:secreto-del-bot"


class Bot:
    def __init__(self):
        self.sent, self.status, self.body = (
            [],
            200,
            {"ok": True, "result": {"username": "RachaBot"}},
        )

    def __call__(self, request):
        if request.url.path.endswith("/sendMessage"):
            self.sent.append(json.loads(request.content))
        return httpx.Response(self.status, json=self.body)

    @property
    def texts(self):
        return [message["text"] for message in self.sent]


@pytest.fixture
def bot(monkeypatch, settings):
    settings.TELEGRAM_BOT_TOKEN = TOKEN
    server = Bot()
    monkeypatch.setattr(
        telegram, "_client", lambda timeout: httpx.Client(transport=httpx.MockTransport(server))
    )
    webhooks._local.spent = 0.0
    return server


@pytest.fixture
def org():
    org = make_org(currency="COP", timezone="America/Bogota")
    make_rule(org, "deal.won", 100)
    make_rule(org, "call.logged", 10)
    return org


@pytest.fixture
def ana(org):
    return make_member(org, name="Ana Ruiz", account=True)


def connect(member, chat_id=77):
    return TelegramChat.objects.create(
        member=member, chat_id=chat_id, summary_on=timezone.now().date() - timedelta(days=3)
    )


@pytest.fixture
def play(org, django_capture_on_commit_callbacks):
    def run(member, kind="deal.won", external_id="1", **values):
        with django_capture_on_commit_callbacks(execute=True):
            return engine.ingest_event(
                org, type=kind, source="api", external_id=external_id, member=member, **values
            )

    return run


def write(text, chat_id=77, kind="private", secret=None):
    return Client(enforce_csrf_checks=True).post(
        "/api/telegram/webhook",
        {"update_id": 1, "message": {"text": text, "chat": {"id": chat_id, "type": kind}}},
        content_type="application/json",
        headers={"X-Telegram-Bot-Api-Secret-Token": secret or telegram.webhook_secret()},
    )


def test_one_tap_link_connects_once(bot, ana):
    session = client_for(ana)
    assert session.get("/api/telegram/link").json() == {"available": True, "connected": False}
    url = session.post("/api/telegram/link").json()["url"]
    base, code = url.split("?start=")
    assert base == "https://t.me/RachaBot" and len(code) <= 64
    assert code not in TelegramCode.objects.get().code_hash

    reply = write(f"/start {code}").json()
    assert (reply["method"], reply["chat_id"]) == ("sendMessage", 77) and "Ana" in reply["text"]
    assert session.get("/api/telegram/link").json()["connected"] is True
    assert "venció" in write(f"/start {code}", chat_id=99).json()["text"]
    assert TelegramChat.objects.get().chat_id == 77
    assert session.delete("/api/telegram/link").status_code == 204
    assert not TelegramChat.objects.exists()


def test_expired_codes_and_groups_do_not_connect(bot, ana):
    code = telegram.create_link(ana)[0].split("=")[1]
    assert write(f"/start {code}", kind="group").json() == {}
    TelegramCode.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert "venció" in write(f"/start {code}").json()["text"]
    assert not TelegramChat.objects.exists()


def test_webhook_needs_the_secret(bot, ana, settings):
    assert write("/puntos", secret="otro").status_code == 401
    settings.TELEGRAM_BOT_TOKEN = ""
    assert write("/puntos").status_code == 401
    session = client_for(ana)
    assert session.get("/api/telegram/link").json()["available"] is False
    assert session.post("/api/telegram/link").status_code == 404


def test_commands(bot, ana, play):
    assert "Conectar Telegram" in write("/puntos").json()["text"]
    connect(ana)
    play(ana)
    text = write("/puntos").json()["text"]
    assert "100 puntos" in text and "vas de 1.º" in text
    assert "/parar" in write("hola").json()["text"]
    assert "no te escribo más" in write("/parar").json()["text"]
    assert not TelegramChat.objects.exists()


def test_a_win_is_a_single_message_with_everything(bot, org, ana, play):
    make_badge(org, event_type="deal.won", name="Primer gol", bonus_points=400)
    connect(ana)
    play(ana, title="Contrato Alpina", amount=12_500_000)
    assert len(bot.sent) == 1 and bot.sent[0]["chat_id"] == 77
    text = bot.texts[0]
    assert text.startswith("¡Ganaste un negocio")
    assert "Contrato Alpina por COP 12.500.000! +100 puntos" in text
    assert "Primer gol. +400" in text and "nivel 2: Prospecto" in text
    assert not TelegramMessage.objects.exists()
    play(ana)  # repetido
    assert len(bot.sent) == 1


def test_routine_and_old_activity_stay_quiet(bot, ana, play):
    connect(ana)
    play(ana, "call.logged")
    play(ana, external_id="vieja", occurred_at=timezone.now() - timedelta(days=5))
    assert bot.sent == []


def test_team_mission_reaches_every_teammate(bot, org, play):
    team = make_team(org)
    ana, luis = make_member(org, team=team), make_member(org, team=team)
    make_challenge(org, 1, event_type="deal.won", scope="team", title="Abrir el mes")
    connect(ana, 1)
    connect(luis, 2)
    play(ana)
    texts = {m["chat_id"]: m["text"] for m in bot.sent}
    assert "Ganaste" in texts[1] and "Ganaste" not in texts[2]
    assert all("Tu equipo cumplió la misión Abrir el mes" in t for t in texts.values())


@pytest.mark.parametrize(("status", "words"), [("delivered", "entregado"), ("rejected", "devolv")])
def test_reward_outcome(bot, org, ana, status, words, django_capture_on_commit_callbacks):
    boss = make_member(org, "manager")
    connect(ana)
    with django_capture_on_commit_callbacks(execute=True):
        engine.award(ana, kind="adjustment", points=150, reason="Apoyo en la feria")
        redemption = engine.redeem(ana, make_reward(org))
        engine.resolve_redemption(redemption, boss, status)
    assert "Apoyo en la feria" in bot.texts[0] and words in bot.texts[1]


def test_blocked_bot_disconnects_and_points_survive(bot, ana, play):
    connect(ana)
    bot.status, bot.body = 403, {"ok": False, "description": "bot was blocked by the user"}
    assert play(ana).points == 100
    assert not TelegramChat.objects.exists() and not TelegramMessage.objects.exists()


def test_outage_keeps_the_message_and_never_logs_the_token(bot, ana, play, caplog):
    connect(ana)
    bot.status, bot.body = 500, {"ok": False}
    with caplog.at_level("DEBUG"):
        assert play(ana).points == 100
    assert TOKEN not in caplog.text
    message = TelegramMessage.objects.get()
    assert message.attempts == 1 and message.next_attempt_at > timezone.now()
    bot.status, bot.body = 200, {"ok": True, "result": {}}
    TelegramMessage.objects.update(next_attempt_at=timezone.now())
    bot.sent.clear()
    assert telegram.flush(time.monotonic() + 5)["sent"] == 1
    assert "Ganaste" in bot.texts[0]


def test_morning_summary_once_and_only_with_activity(bot, org, ana, play, monkeypatch):
    connect(ana)
    connect(make_member(org), 88)  # no hizo nada ayer
    now = datetime(2026, 12, 30, 13, 5, tzinfo=UTC)  # miércoles, 8:05 en Bogotá
    freeze(monkeypatch, now - timedelta(days=1))
    play(ana, "call.logged", "a")
    play(ana, "call.logged", "b")
    freeze(monkeypatch, now - timedelta(hours=4))
    assert telegram.queue_summaries(time.monotonic() + 5) == 0  # 4:05 a. m.: no despierta a nadie
    freeze(monkeypatch, now)
    assert telegram.queue_summaries(time.monotonic() + 5) == 1
    assert telegram.queue_summaries(time.monotonic() + 5) == 0
    text = TelegramMessage.objects.get().text
    assert text.startswith("Ayer sumaste 20 puntos con 2 actividades.") and "vas de 1.º" in text


def test_deactivated_people_hear_nothing(bot, org, ana, play):
    connect(ana)
    type(ana).objects.update(is_active=False)
    telegram.announce(
        org, [("level.up", {"player": {"id": str(ana.pk)}, "level": {"number": 2, "name": "x"}})]
    )
    assert bot.sent == []
