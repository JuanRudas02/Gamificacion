"""Conexiones con el exterior: llaves de API, CRM y webhooks de salida."""

from django.db import models

from core.models import BaseModel, Member, Organization


class ApiKey(BaseModel):
    """La llave completa sólo se muestra al crearla; se guarda su SHA-256."""

    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="api_keys")
    name = models.CharField(max_length=80)
    prefix = models.CharField(max_length=16)
    key_hash = models.CharField(max_length=64, unique=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)


class CrmConnection(BaseModel):
    class Provider(models.TextChoices):
        HUBSPOT = "hubspot"
        PIPEDRIVE = "pipedrive"

    class Status(models.TextChoices):
        OK = "ok"
        ERROR = "error"

    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="crm_connections")
    provider = models.CharField(max_length=12, choices=Provider.choices)
    token_encrypted = models.TextField()  # Fernet
    cursor = models.DateTimeField()  # se sincroniza lo modificado desde aquí
    status = models.CharField(max_length=6, choices=Status.choices, default=Status.OK)
    last_error = models.CharField(max_length=300, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    # Reclamo: mientras no venza, un solo proceso sincroniza. Vence solo si ese proceso muere.
    claimed_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["org", "provider"], name="crm_org_provider")]


class InboundHook(BaseModel):
    """Enlace secreto por herramienta: quien lo tiene puede registrar actividad, nada más."""

    class Provider(models.TextChoices):
        GOHIGHLEVEL = "gohighlevel"
        N8N = "n8n"
        ZAPIER = "zapier"
        MAKE = "make"
        OTHER = "webhook"

    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="inbound_hooks")
    provider = models.CharField(max_length=12, choices=Provider.choices)
    token_hash = models.CharField(max_length=64, unique=True)  # para buscarlo
    token_encrypted = models.TextField()  # para volver a mostrarlo: se pega en varios flujos
    last_received_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True)  # vacío = lo último entró bien

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["org", "provider"], name="hook_org_provider")
        ]


class WebhookEndpoint(BaseModel):
    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="webhooks")
    url = models.URLField(max_length=500)
    secret_encrypted = models.TextField()
    is_active = models.BooleanField(default=True)


class WebhookDelivery(BaseModel):
    endpoint = models.ForeignKey(
        WebhookEndpoint, on_delete=models.CASCADE, related_name="deliveries"
    )
    topic = models.CharField(max_length=40)
    body = models.JSONField()
    attempts = models.PositiveSmallIntegerField(default=0)
    response_status = models.PositiveSmallIntegerField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    next_attempt_at = models.DateTimeField(null=True, blank=True)  # null = no reintentar

    class Meta:
        indexes = [models.Index(fields=["next_attempt_at"])]


class TelegramChat(BaseModel):
    """El chat privado donde una persona recibe sus avisos. Sólo se guarda su número."""

    member = models.OneToOneField(Member, on_delete=models.CASCADE, related_name="telegram")
    chat_id = models.BigIntegerField(db_index=True)
    summary_on = models.DateField()  # último día (local) en que se revisó su resumen


class TelegramCode(BaseModel):
    """Código de un solo uso que une a la persona con su chat."""

    member = models.OneToOneField(Member, on_delete=models.CASCADE, related_name="telegram_code")
    code_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()


class TelegramMessage(BaseModel):
    """Avisos por enviar. Se borran al entregarse."""

    chat = models.ForeignKey(TelegramChat, on_delete=models.CASCADE, related_name="messages")
    text = models.TextField()
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(db_index=True)
