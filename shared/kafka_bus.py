"""Публикация и чтение событий Kafka. Это не заглушка: нужен брокер на KAFKA_BOOTSTRAP."""

import json
import os
import threading
import uuid
from datetime import datetime

from kafka import KafkaConsumer, KafkaProducer
from kafka.errors import KafkaError

from shared.errors import BusinessError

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
    try:
        future = _producer_client().send(topic(), event)
        future.get(timeout=5)
    except KafkaError as exc:
        raise BusinessError("Событие не доставлено в брокер") from exc
    except Exception as exc:
        raise BusinessError("Событие не доставлено в брокер") from exc


def start_consumer(callback) -> threading.Thread:
    def loop() -> None:
        consumer = KafkaConsumer(
            topic(),
            bootstrap_servers=bootstrap(),
            group_id=os.environ.get("KAFKA_GROUP", "monitoring-access"),
            auto_offset_reset="earliest",
            value_deserializer=lambda raw: json.loads(raw.decode("utf-8")),
        )
        for message in consumer:
            callback(message.value)

    thread = threading.Thread(target=loop, name="kafka-consumer", daemon=True)
    thread.start()
    return thread
