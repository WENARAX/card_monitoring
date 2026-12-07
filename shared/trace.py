"""Добавлен номер бизнес-сценария на время одной операции.

with scenario("приём операции") пишет в журнал начало, конец или текст сбоя.
Тот же номер попадает в строки gRPC и обработки события Kafka.
"""

import uuid
from contextlib import contextmanager
from contextvars import ContextVar

_scenario: ContextVar[str] = ContextVar("scenario", default="-")


def current() -> str:
    return _scenario.get()


@contextmanager
def scenario(name: str):
    from shared.log import logger

    token = _scenario.set(f"{name}-{uuid.uuid4().hex[:8]}")
    log = logger()
    log.info("сценарий начат")
    try:
        yield
        log.info("сценарий завершён")
    except Exception as exc:
        log.error("сценарий прерван: %s", exc)
        raise
    finally:
        _scenario.reset(token)
