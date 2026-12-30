"""Webhooks de salida: firma, entrega acotada en tiempo, reintentos y protección SSRF.

`dispatch` corre dentro de la petición que dio los puntos, así que hay un presupuesto de tiempo
por petición (no por evento). Agotado el presupuesto, la entrega queda en cola para el cron.
La entrega es "al menos una vez": quien recibe debe descartar repetidos por `id`.
"""

import hashlib
import hmac
import ipaddress
import json
import logging
import secrets
import socket
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager
from datetime import timedelta

import httpx
from django.core.serializers.json import DjangoJSONEncoder
from django.core.signals import request_started
from django.db import transaction
from django.utils import timezone

from integrations.crypto import decrypt, encrypt
from integrations.models import WebhookDelivery, WebhookEndpoint

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 6
# Espera después de cada intento fallido (el sexto es el último).
BACKOFF = [timedelta(minutes=m) for m in (1, 5, 30, 120, 720)]
REQUEST_BUDGET = 4.0  # segundos de entregas por petición, sumando todos los eventos
ATTEMPT_TIMEOUT = 2.5  # por entrega dentro de una petición
CRON_ATTEMPT_TIMEOUT = 6.0
LEASE = timedelta(minutes=2)  # si el proceso muere a mitad de entrega, el cron la retoma
PARALLEL = 8

_pool = ThreadPoolExecutor(max_workers=PARALLEL, thread_name_prefix="webhook")
_local = threading.local()


class UnsafeUrl(ValueError):
    """La URL no es un destino permitido. El mensaje es apto para mostrar."""


# --- Destinos permitidos -------------------------------------------------------------------

_BLOCKED_NETWORKS = [
    ipaddress.ip_network(n)
    for n in (
        "168.63.129.16/32",  # servicio interno de Azure, aunque la IP es pública
        # Prefijos que esconden una IPv4 dentro de una IPv6.
        "64:ff9b::/96",
        "64:ff9b:1::/48",
        "2001::/32",
        "2002::/16",
        "::/96",
    )
]


def is_public_ip(value: str) -> bool:
    ip = ipaddress.ip_address(value)
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
        return False
    return not any(ip.version == net.version and ip in net for net in _BLOCKED_NETWORKS)


def _lookup(host: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(info[4][0] for info in infos))


def resolve_public(url: str) -> tuple[httpx.URL, str]:
    """Valida la URL y devuelve (url, ip). Hay que conectarse a esa IP, sin volver a resolver."""
    try:
        parsed = httpx.URL(url)
        host = parsed.raw_host.decode("ascii")
    except (httpx.InvalidURL, UnicodeError) as exc:
        raise UnsafeUrl("La URL no es válida") from exc
    if parsed.scheme != "https" or not host:
        raise UnsafeUrl("La URL debe empezar por https://")
    if parsed.userinfo:
        raise UnsafeUrl("La URL no puede llevar usuario ni contraseña")
    try:
        ips = _lookup(host.strip("[]"), parsed.port or 443)
    except (OSError, UnicodeError) as exc:
        raise UnsafeUrl("No encontramos ese dominio. Revisa la URL") from exc
    # Con una sola IP interna se rechaza todo: así no hay suerte en la que quede la mala.
    if not ips or not all(is_public_ip(ip) for ip in ips):
        raise UnsafeUrl("La URL apunta a una red privada y no se puede usar")
    return parsed, ips[0]


def check_url(url: str, timeout: float = 5.0) -> None:
    """Validación al registrar el webhook, con la resolución DNS acotada en tiempo."""
    future = _pool.submit(resolve_public, url)
    try:
        future.result(timeout=timeout)
    except TimeoutError as exc:
        raise UnsafeUrl("El dominio tardó demasiado en responder. Intenta de nuevo") from exc


# --- Firma y envío -------------------------------------------------------------------------


def sign(secret: str, body: bytes, timestamp: int) -> str:
    mac = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256)
    return f"t={timestamp},v1={mac.hexdigest()}"


def _client(timeout: float) -> httpx.Client:
    # trust_env=False: un proxy del entorno volvería a resolver el dominio por su cuenta.
    return httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False)


def _post(client: httpx.Client, url: str, secret: str, delivery_id: str, topic: str, body: bytes):
    """Corre en un hilo del pool: no toca la base de datos. Devuelve el código HTTP."""
    parsed, ip = resolve_public(url)
    host = parsed.raw_host.decode("ascii")
    request = client.build_request(
        "POST",
        parsed.copy_with(host=ip),
        content=body,
        headers={
            "Host": parsed.netloc.decode("ascii"),
            "Content-Type": "application/json",
            "User-Agent": "Racha-Webhooks/1.0",
            "X-Racha-Topic": topic,
            "X-Racha-Delivery": delivery_id,
            "X-Racha-Signature": sign(secret, body, int(time.time())),
        },
        # SNI y verificación del certificado contra el dominio original, no contra la IP.
        extensions={"sni_hostname": host.strip("[]")},
    )
    response = client.send(request, stream=True)  # sólo importa el código; no se lee el cuerpo
    response.close()
    return response.status_code


def _attempt(deliveries: list[WebhookDelivery], timeout: float, *, retry: bool = True) -> int:
    """Intenta entregar en paralelo, en `timeout` segundos en total. Devuelve cuántas llegaron."""
    jobs = []
    for delivery in deliveries:
        client = _client(timeout)
        try:
            secret = decrypt(delivery.endpoint.secret_encrypted)
            body = json.dumps(delivery.body, ensure_ascii=False, separators=(",", ":")).encode()
            future = _pool.submit(
                _post, client, delivery.endpoint.url, secret, str(delivery.pk), delivery.topic, body
            )
        except Exception:
            logger.exception("No se pudo preparar el webhook %s", delivery.pk)
            future = None
        jobs.append((delivery, client, future))

    # httpx limita cada lectura, no el total: el tope real lo pone esta espera.
    wait([future for _, _, future in jobs if future], timeout=timeout)

    delivered = 0
    now = timezone.now()
    for delivery, client, future in jobs:
        status = None
        if future and future.done():
            error = future.exception()
            if error is None:
                status = future.result()
            else:
                logger.info("Webhook %s sin entregar: %s", delivery.pk, type(error).__name__)
        elif future:
            future.cancel()
        client.close()  # corta también las conexiones que siguen colgadas
        delivery.attempts += 1
        delivery.response_status = status
        ok = status is not None and 200 <= status < 300
        if ok:
            delivered += 1
            delivery.delivered_at = now
        if ok or not retry or delivery.attempts >= MAX_ATTEMPTS:
            delivery.next_attempt_at = None
        else:
            delivery.next_attempt_at = now + BACKOFF[delivery.attempts - 1]
        # update() y no save(): si borraron el webhook entretanto, no hay fila y no pasa nada.
        WebhookDelivery.objects.filter(pk=delivery.pk).update(
            attempts=delivery.attempts,
            response_status=status,
            delivered_at=delivery.delivered_at,
            next_attempt_at=delivery.next_attempt_at,
        )
    return delivered


# --- Presupuesto por petición --------------------------------------------------------------


@request_started.connect
def _reset_budget(**_kwargs):
    _local.spent = 0.0


@contextmanager
def queue_only():
    """Dentro del bloque, `dispatch` sólo encola (después se entrega todo junto)."""
    previous = getattr(_local, "queue_only", False)
    _local.queue_only = True
    try:
        yield
    finally:
        _local.queue_only = previous


def _remaining_budget() -> float:
    if getattr(_local, "queue_only", False):
        return 0.0
    return REQUEST_BUDGET - getattr(_local, "spent", 0.0)


@contextmanager
def spend(limit: float):
    """Entrega los segundos que quedan en esta petición (máximo `limit`) y descuenta los usados."""
    started = time.monotonic()
    try:
        yield max(0.0, min(limit, _remaining_budget()))
    finally:
        _local.spent = getattr(_local, "spent", 0.0) + time.monotonic() - started


def _build(endpoint, topic: str, data, next_attempt_at) -> WebhookDelivery:
    delivery_id = uuid.uuid4()
    body = {"id": str(delivery_id), "topic": topic, "created_at": timezone.now(), "data": data}
    return WebhookDelivery(
        id=delivery_id,
        endpoint=endpoint,
        topic=topic,
        body=json.loads(json.dumps(body, cls=DjangoJSONEncoder)),
        next_attempt_at=next_attempt_at,
    )


def dispatch(org, topic: str, data: dict) -> None:
    """Avisa a los webhooks activos de la organización. Nunca lanza excepción."""
    try:
        with transaction.atomic():
            endpoints = list(WebhookEndpoint.objects.filter(org=org, is_active=True))
            if not endpoints:
                return
            budget = min(_remaining_budget(), ATTEMPT_TIMEOUT)
            send_now = budget >= 0.2
            due = timezone.now() + (LEASE if send_now else timedelta())
            deliveries = WebhookDelivery.objects.bulk_create(
                [_build(endpoint, topic, data, due) for endpoint in endpoints]
            )
        if send_now:
            started = time.monotonic()
            try:
                _attempt(deliveries, budget)
            finally:
                spent = getattr(_local, "spent", 0.0)
                _local.spent = spent + time.monotonic() - started
    except Exception:
        logger.exception("Falló el despacho del webhook %s", topic)


def send_test(endpoint: WebhookEndpoint) -> None:
    """Entrega de prueba, sin reintentos."""
    delivery = _build(endpoint, "webhook.test", {"message": "Hola desde Racha"}, None)
    delivery.save(force_insert=True)
    _attempt([delivery], CRON_ATTEMPT_TIMEOUT, retry=False)


def retry_pending(deadline: float, org=None) -> dict:
    """Entrega lo que está en cola y vencido, hasta `deadline` (reloj monotónico)."""
    result = {"attempted": 0, "delivered": 0}
    queue = WebhookDelivery.objects.filter(endpoint__is_active=True)
    if org is not None:
        queue = queue.filter(endpoint__org=org)
    while (remaining := deadline - time.monotonic()) > 1:
        now = timezone.now()
        candidates = list(
            queue.filter(next_attempt_at__lte=now)
            .select_related("endpoint")
            .order_by("next_attempt_at")[:PARALLEL]
        )
        if not candidates:
            break
        # Reserva fila por fila: si dos procesos coinciden, sólo uno se queda con cada entrega.
        claimed = [
            d
            for d in candidates
            if WebhookDelivery.objects.filter(pk=d.pk, next_attempt_at=d.next_attempt_at).update(
                next_attempt_at=now + LEASE
            )
        ]
        if claimed:
            result["attempted"] += len(claimed)
            result["delivered"] += _attempt(claimed, min(remaining, CRON_ATTEMPT_TIMEOUT))
    return result


def create_endpoint(org, url: str) -> tuple[WebhookEndpoint, str]:
    secret = "whsec_" + secrets.token_urlsafe(32)
    endpoint = WebhookEndpoint.objects.create(org=org, url=url, secret_encrypted=encrypt(secret))
    return endpoint, secret
