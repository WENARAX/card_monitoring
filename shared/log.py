"""Добавлен общий журнал вызовов, событий Kafka и ошибок.

В каждой строке есть номер текущего сценария из shared.trace,
чтобы по одному приёму или блокировке найти все связанные записи.
"""

import logging

from shared.trace import current


class _ScenarioFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.scenario = current()
        return True


def logger() -> logging.Logger:
    log = logging.getLogger("monitoring")
    if not log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(scenario)s] %(message)s", "%H:%M:%S"))
        handler.addFilter(_ScenarioFilter())
        log.addHandler(handler)
        log.setLevel(logging.INFO)
        log.propagate = False
    return log
