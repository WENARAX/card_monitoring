"""Приём операции: карточка, сохранение, оценка риска. Инцидент открывает сервис инцидентов по событию."""

import time
from dataclasses import asdict
from datetime import datetime
from decimal import Decimal

from shared.cache import drop, get_json, put_json
from shared.errors import BusinessError, NotFoundError
from shared.trace import scenario

from services.operations import store
from services.operations.models import AuthRequest, DictionaryItem, Operation
from shared.kafka_bus import publish_event

STOPPED = {"приостановка", "отклонение", "отказ"}

TABLES = {"channel": "channels", "country": "countries", "category": "categories"}
COLUMN = {"channel": "channel_id", "country": "country_id", "category": "category_id"}


def list_channels() -> list[DictionaryItem]:
    return store.list_channels()


def get_channel(item_id: int) -> DictionaryItem:
    return store.get_channel(item_id)


def list_countries() -> list[DictionaryItem]:
    return store.list_countries()


def get_country(item_id: int) -> DictionaryItem:
    return store.get_country(item_id)


def list_categories() -> list[DictionaryItem]:
    return store.list_categories()


def get_category(item_id: int) -> DictionaryItem:
    return store.get_category(item_id)


def list_auth_requests() -> list[AuthRequest]:
    return store.list_auth_requests()


def get_auth_request(request_id: int) -> AuthRequest:
    return store.get_auth_request(request_id)


def find_operation_by_auth_request(request_id: int) -> Operation | None:
    return store.find_operation_by_auth_request(request_id)


def list_operations() -> list[Operation]:
    return store.list_operations()


def get_operation(operation_id: int) -> Operation:
    return store.get_operation(operation_id)


def _dictionary(table: str, code: str) -> DictionaryItem | None:
    # Добавлено: канал, страна и категория берутся из кеша. Сброс — при правке справочника.
    key = f"dict:{table}:{code}"
    cached = get_json(key)
    if isinstance(cached, dict):
        return DictionaryItem(**cached)
    item = store.find_dictionary(table, code)
    if item is not None:
        put_json(key, asdict(item))
    return item


def register_operation(
    card_id: int,
    channel_code: str,
    country_code: str,
    category_code: str | None,
    amount: str,
    currency: str,
    recipient: str,
    limit_checked: bool,
    auth_mode: str | None = None,
    auth_result: str | None = None,
    device_summary: str | None = None,
    merchant_summary: str | None = None,
    external_verdict: str | None = None,
) -> Operation:
    with scenario("приём операции"):
        return _register_operation(
            card_id,
            channel_code,
            country_code,
            category_code,
            amount,
            currency,
            recipient,
            limit_checked,
            auth_mode,
            auth_result,
            device_summary,
            merchant_summary,
            external_verdict,
        )


def _register_operation(
    card_id: int,
    channel_code: str,
    country_code: str,
    category_code: str | None,
    amount: str,
    currency: str,
    recipient: str,
    limit_checked: bool,
    auth_mode: str | None = None,
    auth_result: str | None = None,
    device_summary: str | None = None,
    merchant_summary: str | None = None,
    external_verdict: str | None = None,
) -> Operation:
    if Decimal(amount) <= 0:
        raise BusinessError("Сумма должна быть больше нуля")
    if not recipient.strip():
        raise BusinessError("Укажите получателя")
    channel = _dictionary("channels", channel_code)
    country = _dictionary("countries", country_code)
    if channel is None:
        raise NotFoundError(f"Канал {channel_code} не найден")
    if country is None:
        raise NotFoundError(f"Страна {country_code} не найдена")
    category_id = None
    if category_code:
        category = _dictionary("categories", category_code)
        if category is None:
            raise NotFoundError(f"Категория получателя {category_code} не найдена")
        category_id = category.id
    now = datetime.now().isoformat(timespec="seconds")
    auth = None
    if channel.code == "internet":
        if auth_mode not in {"frictionless", "challenge", "отказ"}:
            raise BusinessError("Для интернета нужен режим аутентификации: frictionless, challenge или отказ")
        auth = {
            "card_id": card_id,
            "amount": amount,
            "currency": currency,
            "mode": auth_mode,
            "result": auth_result or "успех",
            "device_summary": device_summary or "",
            "merchant_summary": merchant_summary or recipient,
            "external_verdict": external_verdict,
            "created_at": now,
        }
    elif auth_mode:
        raise BusinessError("Режим аутентификации относится только к интернет-операции")
    from grpc_gen.internal import cards, incidents, risk

    card = cards.get_card(card_id)
    payload = {
        "card_id": card_id,
        "channel_id": channel.id,
        "country_id": country.id,
        "category_id": category_id,
        "amount": amount,
        "currency": currency,
        "recipient": recipient.strip(),
        "limit_checked": 1 if limit_checked else 0,
        "created_at": now,
    }
    done: dict = {}

    def before_commit(operation_id: int) -> None:
        publish_event("operation.registered", "операция", operation_id)
        done["assessment"] = risk.assess(
            subject_type="операция",
            subject_id=operation_id,
            amount=amount,
            currency=currency,
            country_code=country_code,
            category_code=category_code,
            card_status=card.status,
            channel_code=channel_code,
            created_at=now,
            limit_checked=limit_checked,
            auth_mode=auth_mode,
            auth_result=auth_result,
            device_summary=device_summary,
            merchant_summary=merchant_summary,
            external_verdict=external_verdict,
        )

    operation = store.register(payload, auth, before_commit=before_commit)
    assessment = done["assessment"]
    if assessment.recommendation in STOPPED:
        _await_incident(incidents, assessment.id)
    return operation


def _await_incident(incidents, assessment_id: int) -> None:
    # Добавлено: приём не считается успешным, пока по событию не открыт инцидент.
    # Ожидание ограничено 8 с, иначе операция завершается ошибкой.
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if incidents.find_by_assessment(assessment_id) is not None:
            return
        time.sleep(0.05)
    raise BusinessError("Инцидент по оценке не открыт")


def add_dictionary(actor_role: str, kind: str, code: str, name: str) -> DictionaryItem:
    if actor_role != "администратор":
        raise BusinessError("Справочники ведёт администратор")
    table = TABLES.get(kind)
    if table is None:
        raise BusinessError("Неизвестный справочник")
    if not code.strip() or not name.strip():
        raise BusinessError("Код и наименование справочника обязательны")
    item = store.insert_dictionary(table, code.strip(), name.strip())
    drop(f"dict:{table}:{item.code}")
    return item


def remove_dictionary(actor_role: str, kind: str, item_id: int) -> DictionaryItem:
    if actor_role != "администратор":
        raise BusinessError("Справочники ведёт администратор")
    table = TABLES.get(kind)
    column = COLUMN.get(kind)
    if table is None or column is None:
        raise BusinessError("Неизвестный справочник")
    if store.references(column, item_id):
        raise BusinessError("На значение ссылается операция. Удаление отклонено")
    current = {
        "channel": store.get_channel,
        "country": store.get_country,
        "category": store.get_category,
    }[kind](item_id)
    store.delete_dictionary(table, item_id)
    drop(f"dict:{table}:{current.code}")
    return current


def handlers() -> dict:
    return {
        "list_channels": list_channels,
        "get_channel": get_channel,
        "list_countries": list_countries,
        "get_country": get_country,
        "list_categories": list_categories,
        "get_category": get_category,
        "list_auth_requests": list_auth_requests,
        "get_auth_request": get_auth_request,
        "find_operation_by_auth_request": find_operation_by_auth_request,
        "list_operations": list_operations,
        "get_operation": get_operation,
        "register_operation": register_operation,
        "add_dictionary": add_dictionary,
        "remove_dictionary": remove_dictionary,
    }
