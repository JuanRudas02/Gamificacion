"""API pública (/api/v1). Los textos de aquí son la documentación que lee quien integra."""

import logging
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models.functions import Lower
from ninja import Field, Router, Schema
from ninja.errors import HttpError
from ninja.security import APIKeyHeader
from pydantic import AfterValidator, EmailStr, ValidationError

from core.models import Member
from core.schemas import Input, text
from game import clock, selectors
from game.engine import claim_unmatched, ingest_event, level_for
from game.schemas import EventResultOut, LeaderboardRow, check_event_type
from integrations import inbound
from integrations.keys import authenticate_key

logger = logging.getLogger(__name__)

MAX_BATCH = 100


class ApiKeyAuth(APIKeyHeader):
    param_name = "X-API-Key"

    def authenticate(self, request, key):
        row = authenticate_key(key)
        if row is None:
            raise HttpError(401, "Falta la cabecera X-API-Key o la llave no es válida")
        return row


router = Router(auth=ApiKeyAuth())


class ErrorOut(Schema):
    detail: Any = Field(description="Qué pasó y qué hacer")


# --- Eventos -------------------------------------------------------------------------------


class EventIn(Input):
    external_id: text(200, 1) = Field(
        description="Id del hecho en tu sistema. Enviar dos veces el mismo no suma dos veces.",
        examples=["deal-1042-won"],
    )
    type: Annotated[text(60, 1), AfterValidator(check_event_type)] = Field(
        description="Tipo de evento: minúsculas separadas por puntos. Los más usados: "
        "`call.logged`, `email.sent`, `meeting.booked`, `meeting.held`, `lead.created`, "
        "`proposal.sent`, `deal.won`. Da puntos si hay una regla para ese tipo.",
        examples=["deal.won"],
    )
    player_email: EmailStr = Field(
        description="Correo de quien lo logró. Si no está en el equipo, el evento se guarda "
        "con estado `unmatched`.",
        examples=["laura@tuempresa.com"],
    )
    title: text(200) = Field(
        "", description="Lo que se muestra en el feed", examples=["Contrato Alpina"]
    )
    amount: float | None = Field(
        None,
        ge=0,
        lt=1e13,
        allow_inf_nan=False,
        description="Monto en la moneda de tu organización",
        examples=[12500000],
    )
    occurred_at: datetime | None = Field(
        None,
        description="Cuándo pasó, en ISO 8601. Por defecto, ahora. Máximo 30 días atrás.",
    )
    data: dict[str, Any] = Field(
        default_factory=dict, description="Datos adicionales que quieras conservar"
    )


class BatchIn(Schema):
    # Cada ítem se valida por separado para que uno malo no tumbe a los demás.
    events: list[Any] = Field(
        min_length=1,
        max_length=MAX_BATCH,
        description="De 1 a 100 eventos, cada uno con los campos de `POST /events`",
        examples=[
            [
                {
                    "external_id": "call-881",
                    "type": "call.logged",
                    "player_email": "laura@tuempresa.com",
                },
                {
                    "external_id": "deal-1042-won",
                    "type": "deal.won",
                    "player_email": "laura@tuempresa.com",
                    "title": "Contrato Alpina",
                    "amount": 12500000,
                },
            ]
        ],
    )


class BatchItemOut(Schema):
    index: int = Field(description="Posición en la lista enviada")
    external_id: str | None
    ok: bool
    result: EventResultOut | None = None
    error: str | None = Field(None, description="Motivo si `ok` es falso")


class BatchOut(Schema):
    results: list[BatchItemOut]


def ingest(org, event: EventIn):
    return ingest_event(
        org,
        source="api",
        external_id=event.external_id,
        type=event.type,
        player_email=event.player_email,
        title=event.title,
        amount=event.amount,
        occurred_at=event.occurred_at,
        payload=event.data,
    )


def describe(exc: ValidationError) -> str:
    from config.api import validation_detail  # config.api importa este módulo

    issues = exc.errors(include_url=False, include_input=False)
    return validation_detail([{**issue, "loc": ("body", *issue["loc"])} for issue in issues])


@router.post(
    "/events",
    response={200: EventResultOut, 401: ErrorOut, 422: ErrorOut},
    tags=["Eventos"],
    summary="Enviar un evento",
)
def create_event(request, event: EventIn):
    """Registra un hecho comercial y reparte los puntos al instante.

    Es seguro reintentar: con el mismo `external_id` la respuesta trae `duplicate: true` y no se
    suman puntos otra vez.

    `status`: `scored` dio puntos · `no_rule` ninguna regla activa aplicó · `unmatched` no hay
    una persona activa con ese correo.
    """
    return ingest(request.auth.org, event)


@router.post(
    "/events/batch",
    response={200: BatchOut, 401: ErrorOut, 422: ErrorOut},
    tags=["Eventos"],
    summary="Enviar hasta 100 eventos",
)
def create_events(request, batch: BatchIn):
    """Procesa cada evento por separado y en orden. Responde 200 aunque alguno falle.

    Revisa `ok` en cada resultado; puedes reenviar el lote completo sin duplicar puntos.
    """
    results = []
    for index, raw in enumerate(batch.events):
        external_id = raw.get("external_id") if isinstance(raw, dict) else None
        item = BatchItemOut(
            index=index,
            external_id=external_id if isinstance(external_id, str) else None,
            ok=False,
        )
        try:
            outcome = ingest(request.auth.org, EventIn.model_validate(raw))
            item.result = EventResultOut.from_orm(outcome)
            item.ok = True
        except ValidationError as exc:
            item.error = describe(exc)
        except HttpError as exc:
            item.error = str(exc)
        except Exception:
            logger.exception("Falló un evento del lote")
            item.error = "No pudimos guardar este evento. Envíalo de nuevo"
        results.append(item)
    return {"results": results}


# --- Enlaces para herramientas sin código --------------------------------------------------


def receive(request, token: str, event_type: str = ""):
    hook = inbound.find_hook(token)
    if hook is None:
        raise HttpError(404, "Este enlace no existe o se cambió. Copia el actual desde Racha")
    try:
        body = inbound.read_body(request)
        fields = inbound.translate(hook, body, event_type)
        try:
            event = EventIn.model_validate(fields)
        except ValidationError as exc:
            raise HttpError(422, describe(exc)) from exc
        result = ingest_event(
            hook.org,
            source=hook.provider,
            external_id=event.external_id,
            type=event.type,
            player_email=event.player_email,
            title=event.title,
            amount=event.amount,
            occurred_at=event.occurred_at,
        )
    except HttpError as exc:
        inbound.record(hook, str(exc))
        raise
    inbound.record(hook)
    return result


HOOK_RESPONSES = {200: EventResultOut, 404: ErrorOut, 422: ErrorOut}


@router.post(
    "/hooks/{token}/{event_type}",
    auth=None,
    response=HOOK_RESPONSES,
    tags=["Enlaces"],
    summary="Recibir desde GoHighLevel, n8n, Zapier o Make",
)
def receive_typed(request, token: str, event_type: str):
    """El tipo de evento va en la dirección, así que la herramienta sólo envía sus datos.

    No lleva `X-API-Key`: el enlace es el secreto. Acepta JSON o formulario y entiende los campos
    de `POST /events`, sus nombres en español (`vendedor`, `monto`, `titulo`, `id`, `fecha`) y los
    que envía GoHighLevel.
    """
    return receive(request, token, event_type)


@router.post(
    "/hooks/{token}",
    auth=None,
    response=HOOK_RESPONSES,
    tags=["Enlaces"],
    summary="Recibir con el tipo de evento en los datos",
)
def receive_untyped(request, token: str):
    """Igual que el anterior, con el tipo en el campo `type`, `evento` o `tipo`."""
    return receive(request, token)


# --- Personas ------------------------------------------------------------------------------


class PlayerIn(Input):
    email: EmailStr = Field(examples=["laura@tuempresa.com"])
    name: text(120, 1) | None = Field(
        None, description="Obligatorio al crear", examples=["Laura Gómez"]
    )
    team: text(80, 1) | None = Field(
        None,
        description="Nombre de un equipo que ya exista en Racha. `null` lo deja sin equipo.",
        examples=["Bogotá"],
    )
    is_active: bool | None = Field(
        None, description="`false` lo saca del juego sin borrar su historia"
    )


class PlayerOut(Schema):
    id: UUID
    email: str
    name: str
    team: str | None
    is_active: bool
    xp: int
    coins: int
    level: int
    level_name: str
    streak_days: int


def player_out(member: Member, today) -> PlayerOut:
    level = level_for(member.xp)
    return PlayerOut(
        id=member.pk,
        email=member.email,
        name=member.name,
        team=member.team.name if member.team else None,
        is_active=member.is_active,
        xp=member.xp,
        coins=member.coins,
        level=level.number,
        level_name=level.name,
        streak_days=clock.live_streak(member, today),
    )


def by_email(org, email: str):
    return (
        Member.objects.alias(email_lower=Lower("email"))
        .filter(org=org, email_lower=email.strip().lower())
        .select_related("team")
    )


@router.get(
    "/players",
    response={200: list[PlayerOut], 401: ErrorOut},
    tags=["Personas"],
    summary="Listar personas",
)
def list_players(request):
    """Todas las personas de tu organización, por nombre, incluidas las inactivas."""
    org = request.auth.org
    today = clock.local_date(org)
    members = Member.objects.filter(org=org).select_related("team").order_by("name", "pk")
    return [player_out(member, today) for member in members]


@router.get(
    "/players/{email}",
    response={200: PlayerOut, 401: ErrorOut, 404: ErrorOut},
    tags=["Personas"],
    summary="Consultar una persona",
)
def get_player(request, email: str):
    org = request.auth.org
    member = by_email(org, email).first()
    if member is None:
        raise HttpError(404, "No hay nadie con ese correo en tu equipo")
    return player_out(member, clock.local_date(org))


@router.post(
    "/players",
    response={200: PlayerOut, 401: ErrorOut, 409: ErrorOut, 422: ErrorOut},
    tags=["Personas"],
    summary="Crear o actualizar una persona",
)
def upsert_player(request, data: PlayerIn):
    """Busca por correo: si existe, cambia sólo los campos enviados; si no, la crea.

    Las personas nuevas entran con rol de vendedor. El rol se cambia desde Racha.
    """
    org = request.auth.org
    sent = data.model_dump(exclude_unset=True)
    changes = {k: sent[k] for k in ("name", "is_active") if sent.get(k) is not None}
    if "team" in sent:
        changes["team"] = None
        if data.team:
            changes["team"] = org.teams.filter(name__iexact=data.team).order_by("name").first()
            if changes["team"] is None:
                raise HttpError(422, f"No existe el equipo «{data.team}». Créalo primero en Racha")

    member = by_email(org, data.email).first()
    if member is None:
        if "name" not in changes:
            raise HttpError(422, "Falta el nombre para crear a esta persona")
        try:
            with transaction.atomic():
                member = Member.objects.create(org=org, email=data.email.lower(), **changes)
            changes = {}
        except IntegrityError:  # otra petición la creó mientras tanto
            member = by_email(org, data.email).get()
    if changes.get("is_active") is False and member.role == Member.Role.OWNER:
        raise HttpError(409, "No se puede desactivar a alguien con el rol Dirección")
    if changes:
        for name, value in changes.items():
            setattr(member, name, value)
        member.save(update_fields=list(changes))
    claim_unmatched(member)
    return player_out(member, clock.local_date(org))


# --- Ranking -------------------------------------------------------------------------------


class RankedPlayer(Schema):
    email: str
    name: str
    team: str | None
    level: int


class RankingRow(Schema):
    rank: int
    player: RankedPlayer
    xp: int = Field(description="Puntos ganados en el periodo")
    streak_days: int
    deals_won: int
    amount_won: float


@router.get(
    "/leaderboard",
    response={200: list[RankingRow], 401: ErrorOut, 422: ErrorOut},
    tags=["Ranking"],
    summary="Consultar el ranking",
)
def get_leaderboard(request, period: Literal["week", "month", "all"] = "week"):
    """Ranking de la semana (desde el lunes), del mes o histórico, en tu zona horaria."""
    org = request.auth.org
    emails = dict(Member.objects.filter(org=org).values_list("pk", "email"))
    rows = [LeaderboardRow.model_validate(r) for r in selectors.leaderboard(org, period)]
    return [
        RankingRow(
            rank=row.rank,
            player=RankedPlayer(
                email=emails.get(row.player.id, ""),
                name=row.player.name,
                team=row.player.team_name,
                level=row.player.level,
            ),
            xp=row.xp,
            streak_days=row.streak_days,
            deals_won=row.deals_won,
            amount_won=row.amount_won,
        )
        for row in rows
    ]
