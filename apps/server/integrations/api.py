"""API interna de integraciones (/api/integrations) y tarea periódica (/api/cron)."""

import hmac
import json
import time
from datetime import datetime
from typing import Literal
from uuid import UUID

from django.conf import settings
from django.db.models import OuterRef, Subquery
from django.utils import timezone
from ninja import Router, Schema
from ninja.errors import HttpError
from ninja.security import APIKeyHeader, HttpBearer

from core.auth import require_manager, require_owner
from core.models import Member
from core.schemas import Input, text
from integrations import cron, inbound, sync, telegram, webhooks
from integrations.crm.base import CrmError
from integrations.keys import create_key
from integrations.models import (
    ApiKey,
    CrmConnection,
    InboundHook,
    TelegramChat,
    WebhookDelivery,
    WebhookEndpoint,
)

integrations_router = Router()

MAX_KEYS = 20
MAX_WEBHOOKS = 5  # cada evento se entrega a todos, dentro de la misma petición

Provider = Literal["hubspot", "pipedrive"]


# --- Llaves --------------------------------------------------------------------------------


class ApiKeyIn(Input):
    name: text(80, 1)


class ApiKeyOut(Schema):
    id: UUID
    name: str
    prefix: str
    created_at: datetime
    last_used_at: datetime | None


class ApiKeyCreated(ApiKeyOut):
    key: str


@integrations_router.get("/keys", response=list[ApiKeyOut])
def list_keys(request):
    org = require_owner(request).org
    return ApiKey.objects.filter(org=org, revoked_at__isnull=True).order_by("-created_at")


@integrations_router.post("/keys", response=ApiKeyCreated)
def add_key(request, data: ApiKeyIn):
    org = require_owner(request).org
    if ApiKey.objects.filter(org=org, revoked_at__isnull=True).count() >= MAX_KEYS:
        raise HttpError(409, f"Ya tienes {MAX_KEYS} llaves. Elimina una que no uses")
    row, key = create_key(org, data.name)
    return ApiKeyCreated(**ApiKeyOut.from_orm(row).dict(), key=key)


@integrations_router.delete("/keys/{key_id}", response={204: None})
def revoke_key(request, key_id: UUID):
    org = require_owner(request).org
    rows = ApiKey.objects.filter(org=org, pk=key_id, revoked_at__isnull=True)
    if not rows.update(revoked_at=timezone.now()):
        raise HttpError(404, "No encontramos esa llave")
    return 204, None


# --- CRM -----------------------------------------------------------------------------------


class CrmTokenIn(Input):
    token: text(500, 1)


class CrmOut(Schema):
    provider: Provider
    connected: bool
    status: Literal["ok", "error"] | None = None
    last_error: str = ""
    last_synced_at: datetime | None = None


class SyncOut(Schema):
    imported: int
    scored: int
    unmatched: int


class RefreshOut(Schema):
    synced: bool


def crm_out(provider: str, row: CrmConnection | None) -> CrmOut:
    if row is None:
        return CrmOut(provider=provider, connected=False)
    return CrmOut(
        provider=provider,
        connected=True,
        status=row.status,
        last_error=row.last_error,
        last_synced_at=row.last_synced_at,
    )


@integrations_router.get("/crm", response=list[CrmOut])
def list_crm(request):
    org = require_manager(request).org
    rows = {row.provider: row for row in CrmConnection.objects.filter(org=org)}
    return [crm_out(p, rows.get(p)) for p in CrmConnection.Provider.values]


@integrations_router.post("/crm/refresh", response=RefreshOut)
def refresh_crm(request):
    return {"synced": sync.refresh(request.auth.org)}


@integrations_router.put("/crm/{provider}", response=CrmOut)
def connect_crm(request, provider: Provider, data: CrmTokenIn):
    org = require_owner(request).org
    if not data.token.isascii() or not data.token.isprintable():
        raise HttpError(422, "El token tiene caracteres que no corresponden. Cópialo de nuevo")
    try:
        return crm_out(provider, sync.connect(org, provider, data.token))
    except CrmError as exc:
        raise HttpError(422, str(exc)) from exc


@integrations_router.delete("/crm/{provider}", response={204: None})
def disconnect_crm(request, provider: Provider):
    org = require_owner(request).org
    CrmConnection.objects.filter(org=org, provider=provider).delete()
    return 204, None


@integrations_router.post("/crm/{provider}/sync", response=SyncOut)
def sync_crm(request, provider: Provider):
    org = require_manager(request).org
    row = CrmConnection.objects.filter(org=org, provider=provider).first()
    if row is None:
        raise HttpError(404, "Ese CRM no está conectado todavía")
    claimed = sync.claim(row.pk)
    if claimed is None:
        raise HttpError(409, "Ya hay una sincronización en curso. Espera un momento")
    result = sync.sync_claimed(row.pk, claimed, time.monotonic() + sync.MANUAL_BUDGET)
    if result.error:
        raise HttpError(502, result.error)
    return SyncOut(imported=result.imported, scored=result.scored, unmatched=result.unmatched)


# --- Enlaces de entrada --------------------------------------------------------------------


HookProvider = Literal["gohighlevel", "n8n", "zapier", "make", "webhook"]


class HookOut(Schema):
    provider: HookProvider
    connected: bool
    path: str | None = None  # secreto: sólo lo recibe Dirección
    last_received_at: datetime | None = None
    last_error: str = ""


def hook_out(provider: str, row: InboundHook | None, *, reveal: bool) -> HookOut:
    if row is None:
        return HookOut(provider=provider, connected=False)
    return HookOut(
        provider=provider,
        connected=True,
        path=inbound.path_of(row) if reveal else None,
        last_received_at=row.last_received_at,
        last_error=row.last_error,
    )


@integrations_router.get("/hooks", response=list[HookOut])
def list_hooks(request):
    member = require_manager(request)
    rows = {row.provider: row for row in InboundHook.objects.filter(org=member.org)}
    reveal = member.role == Member.Role.OWNER
    return [hook_out(p, rows.get(p), reveal=reveal) for p in InboundHook.Provider.values]


@integrations_router.post("/hooks/{provider}", response=HookOut)
def create_hook(request, provider: HookProvider):
    """Crea el enlace o, si ya existe, lo cambia por uno nuevo (el anterior deja de servir)."""
    org = require_owner(request).org
    return hook_out(provider, inbound.create_hook(org, provider), reveal=True)


@integrations_router.delete("/hooks/{provider}", response={204: None})
def remove_hook(request, provider: HookProvider):
    org = require_owner(request).org
    InboundHook.objects.filter(org=org, provider=provider).delete()
    return 204, None


# --- Webhooks ------------------------------------------------------------------------------


class WebhookIn(Input):
    url: text(500, 1)


class WebhookOut(Schema):
    id: UUID
    url: str
    is_active: bool
    last_status: int | None = None
    last_delivery_at: datetime | None = None


class WebhookCreated(WebhookOut):
    secret: str


def find_webhook(rows, webhook_id):
    row = rows.filter(pk=webhook_id).first()
    if row is None:
        raise HttpError(404, "No encontramos ese webhook")
    return row


def webhooks_of(org):
    sent = WebhookDelivery.objects.filter(endpoint=OuterRef("pk"))
    return WebhookEndpoint.objects.filter(org=org).annotate(
        last_status=Subquery(
            sent.filter(attempts__gt=0).order_by("-created_at").values("response_status")[:1]
        ),
        last_delivery_at=Subquery(
            sent.filter(delivered_at__isnull=False)
            .order_by("-delivered_at")
            .values("delivered_at")[:1]
        ),
    )


@integrations_router.get("/webhooks", response=list[WebhookOut])
def list_webhooks(request):
    return webhooks_of(require_owner(request).org).order_by("-created_at")


@integrations_router.post("/webhooks", response=WebhookCreated)
def add_webhook(request, data: WebhookIn):
    org = require_owner(request).org
    if WebhookEndpoint.objects.filter(org=org).count() >= MAX_WEBHOOKS:
        raise HttpError(409, f"Puedes tener hasta {MAX_WEBHOOKS} webhooks. Elimina uno primero")
    try:
        webhooks.check_url(data.url)
    except webhooks.UnsafeUrl as exc:
        raise HttpError(422, str(exc)) from exc
    endpoint, secret = webhooks.create_endpoint(org, data.url)
    return WebhookCreated(
        id=endpoint.pk, url=endpoint.url, is_active=endpoint.is_active, secret=secret
    )


@integrations_router.delete("/webhooks/{webhook_id}", response={204: None})
def remove_webhook(request, webhook_id: UUID):
    org = require_owner(request).org
    find_webhook(WebhookEndpoint.objects.filter(org=org), webhook_id).delete()
    return 204, None


@integrations_router.post("/webhooks/{webhook_id}/test", response=WebhookOut)
def test_webhook(request, webhook_id: UUID):
    org = require_owner(request).org
    webhooks.send_test(find_webhook(WebhookEndpoint.objects.filter(org=org), webhook_id))
    return find_webhook(webhooks_of(org), webhook_id)


# --- Telegram ------------------------------------------------------------------------------

telegram_router = Router()


class TelegramOut(Schema):
    available: bool
    connected: bool


class TelegramLinkOut(Schema):
    url: str
    expires_at: datetime


@telegram_router.get("/link", response=TelegramOut)
def telegram_status(request):
    connected = TelegramChat.objects.filter(member=request.auth).exists()
    return {"available": telegram.enabled(), "connected": connected}


@telegram_router.post("/link", response=TelegramLinkOut)
def telegram_link(request):
    if not telegram.enabled():
        raise HttpError(404, "Los avisos por Telegram no están activados")
    try:
        url, expires_at = telegram.create_link(request.auth)
    except telegram.TelegramError as exc:
        raise HttpError(503, "Telegram no responde. Intenta de nuevo en un momento") from exc
    return {"url": url, "expires_at": expires_at}


@telegram_router.delete("/link", response={204: None})
def telegram_disconnect(request):
    TelegramChat.objects.filter(member=request.auth).delete()
    return 204, None


class TelegramAuth(APIKeyHeader):
    """Telegram repite en cada llamada el secreto que le dimos al registrar el bot."""

    param_name = "X-Telegram-Bot-Api-Secret-Token"

    def authenticate(self, request, key):
        if not telegram.enabled() or not key:
            return None
        return hmac.compare_digest(key.encode(), telegram.webhook_secret().encode()) or None


@telegram_router.post("/webhook", auth=TelegramAuth(), response=dict)
def telegram_webhook(request):
    try:
        update = json.loads(request.body)
    except ValueError as exc:
        raise HttpError(422, "El cuerpo no es un JSON válido") from exc
    # La respuesta viaja en este mismo 200: no hace falta otra llamada a Telegram.
    return telegram.handle_update(update) or {}


# --- Cron ----------------------------------------------------------------------------------


class CronAuth(HttpBearer):
    def authenticate(self, request, token):
        return hmac.compare_digest(token.encode(), settings.CRON_SECRET.encode()) or None


cron_router = Router(auth=CronAuth())


@cron_router.get("/tick", response=dict)
def tick(request):
    return cron.tick()
