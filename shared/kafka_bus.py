"""Добавлена устойчивая работа с Kafka.

Публикация ждёт подтверждения брокера 5 с и иначе считается ошибкой.
Потребитель подтверждает смещение только после успешной обработки:
при сбое сообщение читается снова, а обрыв брокера приводит к переподключению.
"""

import json
import os
import threading
import time
import uuid
from datetime import datetime

from kafka import KafkaConsumer, KafkaProducer
from kafka.errors import KafkaError

from shared.errors import BusinessError
from shared.log import logger
from shared.trace import scenario

_producer = None
_producer_lock = threading.Lock()


def bootstrap() -> str:
    return os.environ.get("KAFKA_BOOTSTRAP", "127.0.0.1:9092")


def topic() -> str:
    return os.environ.get("KAFKA_TOPIC", "monitoring.events")


def _producer_client() -> KafkaProducer:
    global _producer
    with _producer_lock:
        if _producer is None:
            try:
                _producer = KafkaProducer(
                    bootstrap_servers=bootstrap(),
                    acks="all",
                    retries=2,
                    request_timeout_ms=4000,
                    max_block_ms=4000,
                    value_serializer=lambda value: json.dumps(value, ensure_ascii=False).encode("utf-8"),
                )
            except KafkaError as exc:
                logger().error("брокер событий недоступен: %s", exc)
                raise BusinessError("Брокер событий недоступен") from exc
        return _producer


def publish_event(event_type: str, object_type: str, object_id: int, user_id: int = 0) -> None:
    event = {
        "event_id": uuid.uuid4().hex,
        "event_type": event_type,
        "object_type": object_type,
        "object_id": int(object_id),
        "user_id": int(user_id),
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    log = logger()
    try:
        future = _producer_client().send(topic(), event)
        future.get(timeout=5)
    except KafkaError as exc:
        log.error("событие %s %s не доставлено: %s", event_type, object_id, exc)
        raise BusinessError("Событие не доставлено в брокер") from exc
    except Exception as exc:
        log.error("событие %s %s не доставлено: %s", event_type, object_id, exc)
        raise BusinessError("Событие не доставлено в брокер") from exc
    log.info("событие опубликовано %s %s id=%s", event_type, object_type, event["event_id"])


def deliver(consumer, partition, message, callback) -> bool:
    """Подтверждает смещение только после успешного callback. Ошибка оставляет сообщение к повтору."""
    payload = message.value if isinstance(message.value, dict) else {}
    title = f"событие {payload.get('event_type') or 'неизвестно'}"
    log = logger()
    try:
        with scenario(title):
            log.info(
                "событие получено id=%s объект=%s смещение=%s",
                payload.get("event_id") or "-",
                payload.get("object_id"),
                message.offset,
            )
            callback(message.value)
    except Exception as exc:
        log.error("событие не обработано, смещение %s будет повторено: %s", message.offset, exc)
        consumer.seek(partition, message.offset)
        return False
    log.info("событие обработано, смещение %s подтверждено", message.offset)
    consumer.commit()
    return True


def start_consumer(callback, group: str | None = None) -> threading.Thread:
    group_id = group or os.environ.get("KAFKA_GROUP", "monitoring-access")

    def loop() -> None:
        while True:
            consumer = None
            try:
                consumer = KafkaConsumer(
                    topic(),
                    bootstrap_servers=bootstrap(),
                    group_id=group_id,
                    auto_offset_reset="earliest",
                    enable_auto_commit=False,
                    value_deserializer=lambda raw: json.loads(raw.decode("utf-8")),
                )
                while True:
                    batches = consumer.poll(timeout_ms=1000, max_records=1)
                    for partition, messages in batches.items():
                        for message in messages:
                            if not deliver(consumer, partition, message, callback):
                                time.sleep(1)
            except Exception as exc:
                logger().error("потребитель событий переподключается: %s", exc)
                time.sleep(1)
            finally:
                if consumer is not None:
                    try:
                        consumer.close()
                    except Exception:
                        pass

    thread = threading.Thread(target=loop, name=f"kafka-{group_id}", daemon=True)
    thread.start()
    return thread
