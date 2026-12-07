"""Выпуск JWT и активная сессия в Redis. Пароль в токен не входит."""

import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
import redis
from shared.errors import BusinessError

ALGORITHM = "HS256"
PREFIX = "monitoring:session:"
_client = None


@dataclass(frozen=True)
class SessionUser:
    id: int
    login: str
    role: str
    status: str
    full_name: str


def ttl_seconds() -> int:
    return int(os.environ.get("SESSION_TTL_SECONDS", "7200"))


def _secret() -> str:
    secret = os.environ.get("JWT_SECRET", "").strip()
    if not secret:
        raise BusinessError("Не задан секрет JWT. Установите переменную окружения JWT_SECRET")
    return secret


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


def start_session(user_id: int, login: str, role: str, status: str, full_name: str) -> str:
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
                {
                    "user_id": user_id,
                    "login": login,
                    "role": role,
                    "status": status,
                    "full_name": full_name,
                },
                ensure_ascii=False,
            ),
        )
    except redis.RedisError:
        raise BusinessError("Сервис сессий недоступен") from None
    return token


def resolve_session(token: str) -> SessionUser:
    try:
        payload = jwt.decode(token, _secret(), algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise BusinessError("Сессия истекла. Войдите снова") from None
    except jwt.PyJWTError:
        raise BusinessError("Сессия недействительна. Войдите снова") from None
    jti = payload.get("jti")
    try:
        raw = redis_client().get(PREFIX + jti) if jti else None
    except redis.RedisError:
        raise BusinessError("Сервис сессий недоступен") from None
    if not raw:
        raise BusinessError("Сессия недействительна. Войдите снова")
    saved = json.loads(raw)
    if str(saved["user_id"]) != str(payload.get("sub")) or saved["role"] != payload.get("role"):
        raise BusinessError("Сессия недействительна. Войдите снова")
    return SessionUser(
        id=int(saved["user_id"]),
        login=saved["login"],
        role=saved["role"],
        status=saved.get("status") or "действует",
        full_name=saved["full_name"],
    )


def close_session(token: str) -> None:
    resolve_session(token)
    payload = jwt.decode(token, _secret(), algorithms=[ALGORITHM])
    try:
        redis_client().delete(PREFIX + payload["jti"])
    except redis.RedisError:
        raise BusinessError("Сервис сессий недоступен") from None
