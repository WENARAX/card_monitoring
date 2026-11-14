"""JWT и активная сессия в Redis. Пароль в токен не входит."""

import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
import redis
from graphql import GraphQLError

ALGORITHM = "HS256"
PREFIX = "monitoring:session:"
QUEUE_ROLES = {"оператор", "аналитик", "руководитель"}
RULE_ROLES = {"аналитик", "руководитель"}
HEAD_ROLES = {"руководитель"}
ADMIN_ROLES = {"администратор"}
STAFF_ROLES = {"оператор", "аналитик", "руководитель", "администратор"}

_client = None


class AuthError(Exception):
    pass


@dataclass(frozen=True)
class CurrentUser:
    id: int
    login: str
    role: str
    full_name: str


def ttl_seconds() -> int:
    return int(os.environ.get("SESSION_TTL_SECONDS", "7200"))


def _secret() -> str:
    return os.environ.get("JWT_SECRET", "monitoring-dev-secret")


def redis_client():
    global _client
    if _client is None:
        url = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0")
        if url == "memory":
            import fakeredis

            _client = fakeredis.FakeRedis(decode_responses=True)
        else:
            _client = redis.Redis.from_url(url, decode_responses=True)
    return _client


def build_context(authorization: str | None) -> dict:
    context = {"user": None, "auth_error": None, "token": None}
    if not authorization:
        return context
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        context["auth_error"] = "Сессия недействительна. Войдите снова"
        return context
    token = token.strip()
    context["token"] = token
    try:
        context["user"] = resolve_token(token)
    except AuthError as exc:
        context["auth_error"] = str(exc)
    return context


def require(info, roles: set[str]) -> CurrentUser:
    context = info.context or {}
    user = context.get("user")
    if user is None:
        raise GraphQLError(context.get("auth_error") or "Сессия недействительна. Войдите снова")
    if user.role not in roles:
        raise GraphQLError("Недостаточно прав")
    return user


def start_session(user_id: int, login: str, role: str, full_name: str) -> str:
    jti = uuid.uuid4().hex
    payload = {
        "sub": str(user_id),
        "login": login,
        "role": role,
        "name": full_name,
        "jti": jti,
        "exp": datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds()),
    }
    token = jwt.encode(payload, _secret(), algorithm=ALGORITHM)
    try:
        redis_client().setex(
            PREFIX + jti,
            ttl_seconds(),
            json.dumps(
                {"user_id": user_id, "login": login, "role": role, "full_name": full_name},
                ensure_ascii=False,
            ),
        )
    except redis.RedisError:
        raise AuthError("Сервис сессий недоступен") from None
    return token


def resolve_token(token: str) -> CurrentUser:
    try:
        payload = jwt.decode(token, _secret(), algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise AuthError("Сессия истекла. Войдите снова") from None
    except jwt.PyJWTError:
        raise AuthError("Сессия недействительна. Войдите снова") from None
    jti = payload.get("jti")
    try:
        raw = redis_client().get(PREFIX + jti) if jti else None
    except redis.RedisError:
        raise AuthError("Сервис сессий недоступен") from None
    if not raw:
        raise AuthError("Сессия недействительна. Войдите снова")
    saved = json.loads(raw)
    if str(saved["user_id"]) != str(payload.get("sub")) or saved["role"] != payload.get("role"):
        raise AuthError("Сессия недействительна. Войдите снова")
    return CurrentUser(
        id=int(saved["user_id"]),
        login=saved["login"],
        role=saved["role"],
        full_name=saved["full_name"],
    )


def end_session(token: str) -> None:
    resolve_token(token)
    payload = jwt.decode(token, _secret(), algorithms=[ALGORITHM])
    try:
        redis_client().delete(PREFIX + payload["jti"])
    except redis.RedisError:
        raise AuthError("Сервис сессий недоступен") from None
