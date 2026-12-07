"""Добавлен кеш частых чтений в Redis на 120 с.

Ключ monitoring:cache: не путается с сессией входа monitoring:session:.
Если Redis недоступен, сценарий продолжается чтением своей базы.
Очередь и отчёт сюда не кладутся: они зависят от свежего инцидента.
"""

import json

import redis

from shared.log import logger

PREFIX = "monitoring:cache:"
TTL_SECONDS = 120


def _client():
    from services.access.sessions import redis_client

    return redis_client()


def get_json(key: str):
    try:
        raw = _client().get(PREFIX + key)
    except redis.RedisError as exc:
        logger().warning("кеш не прочитан %s: %s", key, exc)
        return None
    if raw is None:
        return None
    logger().info("данные взяты из кеша: %s", key)
    return json.loads(raw)


def put_json(key: str, value, ttl: int = TTL_SECONDS) -> None:
    try:
        _client().setex(PREFIX + key, ttl, json.dumps(value, ensure_ascii=False))
    except redis.RedisError as exc:
        logger().warning("кеш не записан %s: %s", key, exc)
        return
    logger().info("данные записаны в кеш: %s", key)


def drop(key: str) -> None:
    try:
        _client().delete(PREFIX + key)
    except redis.RedisError as exc:
        logger().warning("кеш не сброшен %s: %s", key, exc)
        return
    logger().info("кеш сброшен: %s", key)
