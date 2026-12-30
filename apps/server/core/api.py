"""Rutas de cuenta, organización, personas y equipos."""

import time
from typing import Any
from uuid import UUID

from django.conf import settings
from django.contrib.auth import authenticate, logout
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.middleware.csrf import get_token
from ninja import Body, Router
from ninja.errors import HttpError

from core import services
from core.auth import (
    active_member,
    require_csrf,
    require_manager,
    require_owner,
    session_auth,
    start_session,
)
from core.models import Member, Organization, Team
from core.ratelimit import client_ip, hit, reset
from core.schemas import (
    InviteLinkOut,
    InviteOut,
    LoginIn,
    MemberIn,
    MemberPatch,
    MemberRowOut,
    MeOut,
    OrgIn,
    OrgOut,
    PasswordIn,
    SignupIn,
    TeamIn,
    TeamOut,
    apply_patch,
)
from game import selectors
from game.clock import local_date
from game.demo import create_demo_org
from game.engine import claim_unmatched
from integrations.cron import delete_expired_demos

router = Router(tags=["cuenta"], auth=session_auth)
Changes = dict[str, Any]
MINUTE, HOUR = 60, 3600
MAX_DEMOS = 60


def me_of(member: Member) -> dict:
    return {"user": member.user, "org": member.org, "member": member}


# --- Sesión ------------------------------------------------------------------------------------


@router.get("/auth/csrf", auth=None, response={204: None})
def csrf(request):
    get_token(request)  # hace que el middleware envíe la cookie csrftoken
    return HttpResponse(status=204)


@router.post("/auth/signup", auth=require_csrf, response=MeOut)
def signup(request, data: SignupIn):
    hit("signup", client_ip(request), limit=20, seconds=HOUR)
    member = services.sign_up(**data.dict())
    start_session(request, member)
    return me_of(member)


def _limit_password_guesses(request, email: str) -> str:
    """Topes comunes a toda ruta que compruebe la contraseña de una cuenta existente."""
    ip = client_ip(request)
    who = f"{ip}|{email}"
    hit("login-ip", ip, limit=100, seconds=15 * MINUTE)
    hit("login-account", email, limit=50, seconds=15 * MINUTE)
    hit("login", who, limit=8, seconds=15 * MINUTE)
    return who


@router.post("/auth/login", auth=require_csrf, response=MeOut)
def login(request, data: LoginIn):
    email = data.email.lower()
    who = _limit_password_guesses(request, email)
    user = authenticate(request, username=email, password=data.password)
    if user is None:
        raise HttpError(401, "El correo o la contraseña no coinciden.")
    member = active_member(user)
    if member is None:
        raise HttpError(403, "Tu acceso está desactivado. Habla con quien lidera tu equipo.")
    reset("login", who)
    start_session(request, member)
    return me_of(member)


@router.post("/auth/logout", response={204: None})
def end_session(request):
    logout(request)
    return HttpResponse(status=204)


@router.post("/auth/demo", auth=require_csrf, response=MeOut)
def demo(request):
    if not settings.DEMO_ENABLED:
        raise HttpError(404, "La demo no está disponible.")
    hit("demo", client_ip(request), limit=15, seconds=HOUR)
    hit("demo-day", client_ip(request), limit=20, seconds=24 * HOUR)
    # Cada demo ocupa unos 3 MB. Sin un tope de demos vivas, cualquiera llenaría la base.
    if Organization.objects.filter(is_demo=True).count() >= MAX_DEMOS:
        delete_expired_demos(time.monotonic() + 5)
        if Organization.objects.filter(is_demo=True).count() >= MAX_DEMOS:
            raise HttpError(503, "Hay muchas demos abiertas. Intenta más tarde o crea tu cuenta.")
    member = create_demo_org()
    start_session(request, member)
    return me_of(member)


@router.get("/auth/me", response=MeOut)
def me(request):
    return me_of(request.auth)


@router.get("/auth/invite/{token}", auth=None, response=InviteOut)
def invite(request, token: str):
    member = services.open_invite(token).member
    return {
        "org_name": member.org.name,
        "name": member.name,
        # Al restablecer importa el correo con el que entra, que puede no ser el del CRM.
        "email": member.user.email if member.user else member.email,
        "is_reset": member.user is not None,
    }


@router.post("/auth/invite/{token}", auth=require_csrf, response=MeOut)
def accept_invite(request, token: str, data: PasswordIn):
    hit("invite-ip", client_ip(request), limit=100, seconds=15 * MINUTE)
    hit("invite", token, limit=10, seconds=15 * MINUTE)
    invited, who = services.open_invite(token).member, None
    if invited.user_id is None:
        # Si el correo ya tiene cuenta, aquí se comprueba su contraseña. Quien lidera puede pedir
        # enlaces sin fin, así que el tope por enlace no basta: cuenta como intento de entrar.
        who = _limit_password_guesses(request, invited.email.lower())
    member = services.accept_invite(token, data.password)
    if who:
        reset("login", who)
    start_session(request, member)
    return me_of(member)


# --- Organización y equipos --------------------------------------------------------------------


@router.patch("/org", response=OrgOut)
def update_org(request, data: Changes = Body(...)):  # noqa: B008
    org = require_owner(request).org
    apply_patch(org, OrgIn, data)
    return org


def _team(request, team_id: UUID) -> Team:
    team = selectors.teams(request.auth.org).filter(pk=team_id).first()
    if team is None:
        raise HttpError(404, "No encontramos ese equipo.")
    return team


def _save_unique(save, message: str):
    try:
        with transaction.atomic():
            return save()
    except IntegrityError:
        raise HttpError(409, message) from None


TEAM_TAKEN = "Ya hay un equipo con ese nombre."
EMAIL_TAKEN = "Ya hay una persona con ese correo en tu equipo."


@router.get("/teams", response=list[TeamOut])
def teams(request):
    return selectors.teams(request.auth.org)


@router.post("/teams", response=TeamOut)
def create_team(request, data: TeamIn):
    org = require_manager(request).org
    team = _save_unique(lambda: Team.objects.create(org=org, **data.dict()), TEAM_TAKEN)
    team.member_count = 0
    return team


@router.patch("/teams/{team_id}", response=TeamOut)
def update_team(request, team_id: UUID, data: Changes = Body(...)):  # noqa: B008
    require_manager(request)
    team = _team(request, team_id)
    _save_unique(lambda: apply_patch(team, TeamIn, data), TEAM_TAKEN)
    return team


@router.delete("/teams/{team_id}", response={204: None})
def delete_team(request, team_id: UUID):
    require_manager(request)
    _team(request, team_id).delete()
    return HttpResponse(status=204)


# --- Personas ----------------------------------------------------------------------------------


def _member(request, member_id: UUID) -> Member:
    member = Member.objects.filter(pk=member_id, org_id=request.auth.org_id).first()
    if member is None:
        raise HttpError(404, "No encontramos a esa persona.")
    return member


def _guard_owner(request, *roles: str) -> None:
    """Nadie se asciende solo: sólo una persona dueña toca o nombra a otra dueña."""
    if Member.Role.OWNER in roles and request.auth.role != Member.Role.OWNER:
        raise HttpError(403, "Sólo alguien con el rol Dirección puede cambiar ese acceso.")


def _row(member: Member, request) -> dict:
    return selectors.member_row(member, local_date(request.auth.org))


@router.get("/members", response=list[MemberRowOut])
def members(request):
    org = require_manager(request).org
    rows = Member.objects.filter(org=org).order_by("-is_active", "name", "id")
    return [_row(m, request) for m in rows]


@router.post("/members", response=MemberRowOut)
def create_member(request, data: MemberIn):
    org = require_manager(request).org
    _guard_owner(request, data.role)
    if data.team_id:
        _team(request, data.team_id)
    member = _save_unique(lambda: Member.objects.create(org=org, **data.dict()), EMAIL_TAKEN)
    claim_unmatched(member)
    return _row(member, request)


@router.patch("/members/{member_id}", response=MemberRowOut)
def update_member(request, member_id: UUID, data: Changes = Body(...)):  # noqa: B008
    me = require_manager(request)
    member = _member(request, member_id)
    _guard_owner(request, member.role)

    def save():
        # Candado sobre las dueñas: dos cambios a la vez no pueden dejar la cuenta sin ninguna.
        owners = Member.objects.select_for_update(no_key=True).order_by("pk")
        owners = {
            m.pk for m in owners.filter(org_id=me.org_id, role=Member.Role.OWNER, is_active=True)
        }
        changed = apply_patch(member, MemberPatch, data, save=False)
        _guard_owner(request, member.role)
        if changed.get("team_id"):
            _team(request, changed["team_id"])
        if member.pk == me.pk and not member.is_active:
            raise HttpError(409, "No puedes desactivar tu propio acceso.")
        still_owner = member.role == Member.Role.OWNER and member.is_active
        if owners == {member.pk} and not still_owner:
            raise HttpError(
                409, "La cuenta necesita al menos una persona activa con el rol Dirección."
            )
        if changed:
            member.save(update_fields=list(changed))
        ascended = changed.get("role") == Member.Role.OWNER
        if ascended or "email" in changed or not member.is_active:
            # Un enlace que conoce un manager no puede acabar abriendo la cuenta de una dueña, ni
            # el que se envió a un correo equivocado servir para quien se corrigió.
            services.revoke_invites(member)

    _save_unique(save, EMAIL_TAKEN)
    claim_unmatched(member)
    return _row(member, request)


@router.post("/members/{member_id}/invite", response=InviteLinkOut)
def invite_member(request, member_id: UUID):
    """Enlace para crear la cuenta o, si ya la tiene, para poner una contraseña nueva."""
    me = require_manager(request)
    invite = services.create_invite(_member(request, member_id), by=me)
    # El origen ya lo validó el control CSRF; detrás de un proxy es más fiel que el Host.
    path = f"/invitacion/{invite.token}"
    origin = request.headers.get("Origin", "").rstrip("/")
    url = origin + path if origin.startswith("http") else request.build_absolute_uri(path)
    return {"url": url, "expires_at": invite.expires_at}
