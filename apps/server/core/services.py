"""Altas de cuenta e invitaciones."""

from datetime import timedelta

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from ninja.errors import HttpError

from core.models import Invite, Member, Organization, User
from game.defaults import install_defaults

INVITE_LIFETIME = timedelta(days=7)
RESET_LIFETIME = timedelta(hours=24)


def check_password_strength(password: str, *, email: str) -> None:
    if len(password) > 128 or "\x00" in password:
        raise HttpError(422, "Esa contraseña no es válida. Usa hasta 128 caracteres.")
    try:
        validate_password(password, User(email=email))
    except ValidationError as error:
        raise HttpError(422, " ".join(error.messages)) from None


def sign_up(*, company: str, name: str, email: str, password: str) -> Member:
    email = email.lower()
    taken = HttpError(409, "Ya hay una cuenta con ese correo. Entra con tu contraseña.")
    if User.objects.filter(email=email).exists():
        raise taken
    check_password_strength(password, email=email)
    try:
        with transaction.atomic():
            user = User.objects.create_user(email, password)
            org = Organization.objects.create(name=company)
            member = Member.objects.create(
                org=org, user=user, name=name, email=email, role=Member.Role.OWNER
            )
            install_defaults(org)
    except IntegrityError:
        raise taken from None
    return member


def _refuse_shared_account(member: Member) -> None:
    """Una cuenta que también entra a otra organización no se puede tomar desde esta."""
    if Member.objects.filter(user_id=member.user_id).exclude(org_id=member.org_id).exists():
        raise HttpError(
            409,
            "Esta cuenta también pertenece a otra organización, así que su contraseña "
            "no se puede restablecer desde aquí.",
        )


def create_invite(member: Member, *, by: Member) -> Invite:
    """Enlace nuevo de un solo uso; los anteriores sin usar dejan de servir.

    Si la persona ya tiene cuenta, el enlace sirve para poner una contraseña nueva y dura menos.
    Todo se comprueba con la persona bloqueada: su rol o su cuenta podrían estar cambiando.
    """
    with transaction.atomic():
        member = Member.objects.select_for_update(no_key=True).get(pk=member.pk)
        if member.role == Member.Role.OWNER and by.role != Member.Role.OWNER:
            raise HttpError(403, "Sólo alguien con el rol Dirección puede cambiar ese acceso.")
        if not member.is_active:
            raise HttpError(409, "Activa a esta persona antes de invitarla.")
        lifetime = INVITE_LIFETIME
        if member.user_id:
            if member.user_id == by.user_id:
                raise HttpError(409, "Ya entraste con tu cuenta: no necesitas un enlace.")
            _refuse_shared_account(member)
            lifetime = RESET_LIFETIME
        revoke_invites(member)
        return Invite.objects.create(member=member, expires_at=timezone.now() + lifetime)


def revoke_invites(member: Member) -> None:
    Invite.objects.filter(member=member, accepted_at=None).delete()


def open_invite(token: str) -> Invite:
    """Invitación vigente. Si `member.user` existe, el enlace es para restablecer la contraseña."""
    invite = (
        Invite.objects.select_related("member__org", "member__user")
        .filter(
            token=token, accepted_at=None, expires_at__gt=timezone.now(), member__is_active=True
        )
        .first()
    )
    if invite is None:
        raise HttpError(404, "Este enlace ya no sirve. Pide uno nuevo a tu líder.")
    return invite


def accept_invite(token: str, password: str) -> Member:
    """Usa el enlace: crea la cuenta, une una existente o cambia la contraseña, según el caso."""
    try:
        with transaction.atomic():
            # Primero la persona, como en `create_invite`, y se relee el enlace ya con el candado.
            pk = open_invite(token).member_id
            Member.objects.select_for_update(no_key=True).get(pk=pk)
            invite = open_invite(token)
            member = invite.member
            if member.user_id:
                _reset_password(member, password)
            else:
                member.user = _account_for(member.email.lower(), password)
                member.save(update_fields=["user"])
            invite.accepted_at = timezone.now()
            invite.save(update_fields=["accepted_at"])
    except IntegrityError:
        raise HttpError(409, "Esa cuenta se acaba de crear. Vuelve a intentarlo.") from None
    return member


def _account_for(email: str, password: str) -> User:
    """Cuenta nueva o, si el correo ya tiene una, la misma tras comprobar su contraseña."""
    # El candado sobre la cuenta ordena esta unión con un restablecimiento simultáneo.
    user = User.objects.select_for_update(no_key=True).filter(email=email).first()
    if user is None:
        check_password_strength(password, email=email)
        return User.objects.create_user(email, password)
    if not user.is_active or not user.check_password(password):
        raise HttpError(409, "Ya tienes una cuenta con este correo. Escribe tu contraseña actual.")
    return user


def _reset_password(member: Member, password: str) -> None:
    """Cambiar la contraseña cierra las demás sesiones: Django firma cada una con su hash."""
    user = User.objects.select_for_update(no_key=True).get(pk=member.user_id)
    _refuse_shared_account(member)
    if not user.is_active:
        raise HttpError(409, "Esta cuenta está desactivada.")
    check_password_strength(password, email=user.email)
    user.set_password(password)
    user.save(update_fields=["password"])
    member.user = user
