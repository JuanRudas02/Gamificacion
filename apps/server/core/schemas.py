"""Formas de entrada y salida de cuentas, personas y equipos (espejo de types.ts)."""

import re
from datetime import date, datetime
from typing import Annotated, Any
from uuid import UUID
from zoneinfo import available_timezones

from ninja import Schema
from ninja.errors import ValidationError
from pydantic import EmailStr, StringConstraints, field_validator
from pydantic import ValidationError as PydanticValidationError


def text(maximum: int, minimum: int = 0):
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=minimum, max_length=maximum)
    ]


class Input(Schema):
    @field_validator("*", mode="before")
    @classmethod
    def no_nul(cls, value: Any) -> Any:
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("El texto tiene un carácter no permitido")
        return value


def apply_patch(obj, schema: type[Input], changes: dict[str, Any], *, save: bool = True) -> dict:
    """Valida `changes` sobre el estado actual y guarda sólo lo que cambió.

    Validar el conjunto permite reglas entre campos (inicio < fin) también al editar; guardar sólo
    lo cambiado evita pisar, por ejemplo, unas existencias que un canje acaba de mover.
    """
    current = schema.from_orm(obj).model_dump()
    known = {k: v for k, v in changes.items() if k in schema.model_fields}
    try:
        validated = schema.model_validate({**current, **known}).model_dump()
    except PydanticValidationError as error:
        issues = error.errors(include_url=False, include_input=False)
        raise ValidationError([{**i, "loc": ["body", *i["loc"]]} for i in issues]) from None
    changed = {k: v for k, v in validated.items() if v != current[k]}
    for name, value in changed.items():
        setattr(obj, name, value)
    if save and changed:
        obj.save(update_fields=list(changed))
    return changed


class SignupIn(Input):
    company: text(120, 1)
    name: text(120, 1)
    email: EmailStr
    password: str


class LoginIn(Input):
    email: text(254, 1)
    password: str


class PasswordIn(Input):
    password: str


class OrgIn(Input):
    name: text(120, 1)
    timezone: str
    currency: str

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        if value not in available_timezones():
            raise ValueError("La zona horaria debe ser como America/Bogota")
        return value

    @field_validator("currency")
    @classmethod
    def iso_currency(cls, value: str) -> str:
        value = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", value):
            raise ValueError("La moneda va con tres letras, por ejemplo COP")
        return value


class TeamIn(Input):
    name: text(80, 1)
    color: str = "#0A4D52"

    @field_validator("color")
    @classmethod
    def hex_color(cls, value: str) -> str:
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
            raise ValueError("El color debe verse como #0A4D52")
        return value.upper()


class MemberIn(Input):
    name: text(120, 1)
    email: EmailStr
    role: str = "player"
    team_id: UUID | None = None

    @field_validator("email")
    @classmethod
    def lower_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("role")
    @classmethod
    def known_role(cls, value: str) -> str:
        if value not in ("owner", "manager", "player"):
            raise ValueError("El rol debe ser owner, manager o player")
        return value


class MemberPatch(MemberIn):
    is_active: bool


class OrgOut(Schema):
    id: UUID
    name: str
    timezone: str
    currency: str
    is_demo: bool


class UserOut(Schema):
    id: UUID
    email: str


class MeMemberOut(Schema):
    id: UUID
    name: str
    role: str
    team_id: UUID | None


class MeOut(Schema):
    user: UserOut
    org: OrgOut
    member: MeMemberOut


class InviteOut(Schema):
    org_name: str
    name: str
    email: str
    is_reset: bool


class InviteLinkOut(Schema):
    url: str
    expires_at: datetime


class TeamOut(Schema):
    id: UUID
    name: str
    color: str
    member_count: int


class MemberRowOut(Schema):
    id: UUID
    name: str
    email: str
    role: str
    team_id: UUID | None
    is_active: bool
    has_account: bool
    xp: int
    coins: int
    level: int
    streak_days: int
    last_active_on: date | None
