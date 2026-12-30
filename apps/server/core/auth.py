"""Sesión, CSRF y roles de la API interna.

`request.auth` es siempre un `Member` activo con `org`, `team` y `user` ya cargados.
"""

from django.contrib.auth import login
from ninja.errors import HttpError
from ninja.utils import check_csrf

from core.models import Member

SESSION_MEMBER = "member_id"


def require_csrf(request) -> bool:
    """Autenticador para rutas sin sesión (login, signup, demo, invitación): sólo exige CSRF."""
    if check_csrf(request) is not None:
        raise HttpError(
            403, "Tu sesión del navegador venció. Recarga la página e intenta de nuevo."
        )
    return True


def active_member(user, member_id=None) -> Member | None:
    """La membresía elegida en la sesión o, si ya no sirve, la más reciente que siga activa."""
    members = list(
        Member.objects.filter(user=user, is_active=True)
        .select_related("org", "team", "user")
        .order_by("-created_at")
    )
    chosen = next((m for m in members if str(m.id) == member_id), None)
    return chosen or (members[0] if members else None)


def session_auth(request) -> Member | None:
    """Autenticación de ninja: cookie de sesión de Django + CSRF en métodos que escriben."""
    if not request.user.is_authenticated:
        return None
    member = active_member(request.user, request.session.get(SESSION_MEMBER))
    if member is None:
        return None
    require_csrf(request)
    return member


def start_session(request, member: Member) -> None:
    login(request, member.user, backend="django.contrib.auth.backends.ModelBackend")
    request.session[SESSION_MEMBER] = str(member.id)


def require_manager(request) -> Member:
    if request.auth.role not in (Member.Role.OWNER, Member.Role.MANAGER):
        raise HttpError(403, "Sólo el liderazgo del equipo puede hacer esto.")
    return request.auth


def require_owner(request) -> Member:
    if request.auth.role != Member.Role.OWNER:
        raise HttpError(403, "Sólo alguien con el rol Dirección puede hacer esto.")
    return request.auth
