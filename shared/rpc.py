"""Добавлено для устойчивости вызова: таймаут 5 с и до трёх попыток.

Повторяется только временный сбой сервиса. «Не найдено» и «условие нарушено»
второй раз не отправляются, чтобы не создать повторную запись.
"""

import time

import grpc

from shared.log import logger

TIMEOUT_SECONDS = 5
ATTEMPTS = 3
TRANSIENT = {
    grpc.StatusCode.UNAVAILABLE,
    grpc.StatusCode.DEADLINE_EXCEEDED,
    grpc.StatusCode.ABORTED,
    grpc.StatusCode.RESOURCE_EXHAUSTED,
}


def _name(method) -> str:
    raw = getattr(method, "_method", b"")
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="replace")
    return raw or "вызов"


def invoke(method, request, timeout: int = TIMEOUT_SECONDS, attempts: int = ATTEMPTS):
    """Вызывает метод до успеха или до исчерпания попыток при временной ошибке."""
    name = _name(method)
    last = None
    for attempt in range(1, attempts + 1):
        started = time.perf_counter()
        try:
            result = method(request, timeout=timeout)
        except grpc.RpcError as exc:
            last = exc
            logger().warning(
                "gRPC %s попытка %s из %s, код %s: %s",
                name,
                attempt,
                attempts,
                exc.code().name,
                exc.details() or "без текста",
            )
            if exc.code() not in TRANSIENT or attempt == attempts:
                raise
            time.sleep(0.05 * attempt)
            continue
        logger().info("gRPC %s выполнен за %.3f с, попытка %s", name, time.perf_counter() - started, attempt)
        return result
    raise last
