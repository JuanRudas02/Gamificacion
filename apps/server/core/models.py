"""Espacios de trabajo, personas y equipos."""

import secrets
import uuid

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models.functions import Lower


class BaseModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra):
        if not email:
            raise ValueError("El correo es obligatorio")
        user = self.model(email=email.strip().lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra):
        extra.update(is_staff=True, is_superuser=True)
        return self.create_user(email, password, **extra)


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = None
    email = models.EmailField(unique=True)
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = UserManager()


class Organization(BaseModel):
    name = models.CharField(max_length=120)
    timezone = models.CharField(max_length=64, default="America/Bogota")
    currency = models.CharField(max_length=3, default="COP")
    is_demo = models.BooleanField(default=False)


class Team(BaseModel):
    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="teams")
    name = models.CharField(max_length=80)
    color = models.CharField(max_length=7, default="#0A4D52")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["org", "name"], name="team_org_name")]


class Member(BaseModel):
    """Una persona dentro de una organización. Sin `user` hasta que acepta la invitación."""

    class Role(models.TextChoices):
        OWNER = "owner"
        MANAGER = "manager"
        PLAYER = "player"

    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="memberships"
    )
    team = models.ForeignKey(
        Team, null=True, blank=True, on_delete=models.SET_NULL, related_name="members"
    )
    name = models.CharField(max_length=120)
    # Llave de cruce con el CRM: el correo del dueño del negocio.
    email = models.EmailField()
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.PLAYER)
    is_active = models.BooleanField(default=True)
    # Saldos materializados: SÓLO los modifica game.engine, siempre junto a un LedgerEntry.
    xp = models.PositiveIntegerField(default=0)  # nunca baja por canjes; define el nivel
    coins = models.IntegerField(default=0)  # saldo canjeable
    streak_days = models.PositiveIntegerField(default=0)
    best_streak = models.PositiveIntegerField(default=0)
    last_active_on = models.DateField(null=True, blank=True)  # en la zona de la organización

    class Meta:
        constraints = [
            models.UniqueConstraint("org", Lower("email"), name="member_org_email"),
        ]
        indexes = [models.Index(fields=["org", "-xp"])]


def invite_token():
    return secrets.token_urlsafe(32)


class Invite(BaseModel):
    """Enlace de un solo uso para que un Member cree su cuenta."""

    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="invites")
    token = models.CharField(max_length=64, unique=True, default=invite_token)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)


class RateLimit(models.Model):
    """Intentos por ventana. Vive en la base: en serverless no hay memoria común."""

    key = models.CharField(max_length=64, primary_key=True)
    hits = models.PositiveIntegerField()
    resets_at = models.BigIntegerField()  # época en segundos
