"""Контекст запроса шлюза. Выпуск JWT и Redis выполняет Access Service."""

import hmac
import os
from dataclasses import dataclass

from graphql import GraphQLError
from shared.call_context import staff_token
from shared.errors import BusinessError

QUEUE_ROLES = {"оператор", "аналитик", "руководитель"}
RULE_ROLES = {"аналитик", "руководитель"}
HEAD_ROLES = {"руководитель"}
ADMIN_ROLES = {"администратор"}
STAFF_ROLES = {"оператор", "аналитик", "руководитель", "администратор"}


class AuthError(Exception):
    pass


@dataclass(frozen=True)
class CurrentUser:
    id: int
    login: str
    role: str
    full_name: str


def build_context(authorization: str | None, contour_token: str | None = None) -> dict:
    staff_token.set(None)
    context = {"user": None, "auth_error": None, "token": None, "contour_token": contour_token}
    if not authorization:
        return context
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        context["auth_error"] = "Сессия недействительна. Войдите снова"
        return context
    token = token.strip()
    context["token"] = token
    try:
        from graphql_api.clients.grpc_clients import GrpcAccessClient

        user = GrpcAccessClient().resolve_session(token)
    except BusinessError as exc:
        context["auth_error"] = str(exc)
        return context
    context["user"] = CurrentUser(id=user.id, login=user.login, role=user.role, full_name=user.full_name)
    staff_token.set(token)
    return context


def require(info, roles: set[str]) -> CurrentUser:
    context = info.context or {}
    user = context.get("user")
    if user is None:
        raise GraphQLError(context.get("auth_error") or "Сессия недействительна. Войдите снова")
    if user.role not in roles:
        raise GraphQLError("Недостаточно прав")
    return user


def require_contour(info) -> None:
    expected = os.environ.get("CONTOUR_TOKEN", "").strip()
    if not expected:
        raise GraphQLError("Не задан ключ внешнего контура. Установите переменную окружения CONTOUR_TOKEN")
    provided = str((info.context or {}).get("contour_token") or "").strip()
    if not provided or len(provided) != len(expected) or not hmac.compare_digest(provided, expected):
        raise GraphQLError("Внешний контур не подтверждён")


def end_session(token: str) -> None:
    from graphql_api.clients.grpc_clients import GrpcAccessClient

    try:
        GrpcAccessClient().close_session(token)
    except BusinessError as exc:
        raise AuthError(str(exc)) from None


def clear_context(info) -> None:
    context = info.context
    if isinstance(context, dict):
        context["user"] = None
        context["token"] = None
        context["auth_error"] = "Сессия недействительна. Войдите снова"
    staff_token.set(None)
