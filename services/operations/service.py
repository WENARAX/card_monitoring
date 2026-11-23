"""Приём сообщения и справочники. Оценку риска этот сервис не вызывает."""

from datetime import datetime
from decimal import Decimal

from shared.errors import BusinessError, NotFoundError

from services.operations import store
from services.operations.models import AuthRequest, DictionaryItem, Operation
from shared.kafka_bus import publish_event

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
    if Decimal(amount) <= 0:
        raise BusinessError("Сумма должна быть больше нуля")
    if not recipient.strip():
        raise BusinessError("Укажите получателя")
    channel = store.find_dictionary("channels", channel_code)
    country = store.find_dictionary("countries", country_code)
    if channel is None:
        raise NotFoundError(f"Канал {channel_code} не найден")
    if country is None:
        raise NotFoundError(f"Страна {country_code} не найдена")
    category_id = None
    if category_code:
        category = store.find_dictionary("categories", category_code)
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
    operation = store.register(
        {
            "card_id": card_id,
            "channel_id": channel.id,
            "country_id": country.id,
            "category_id": category_id,
            "amount": amount,
            "currency": currency,
            "recipient": recipient.strip(),
            "limit_checked": 1 if limit_checked else 0,
            "created_at": now,
        },
        auth,
    )
    publish_event("operation.registered", "операция", operation.id)
    return operation


def add_dictionary(actor_role: str, kind: str, code: str, name: str) -> DictionaryItem:
    if actor_role != "администратор":
        raise BusinessError("Справочники ведёт администратор")
    table = TABLES.get(kind)
    if table is None:
        raise BusinessError("Неизвестный справочник")
    if not code.strip() or not name.strip():
        raise BusinessError("Код и наименование справочника обязательны")
    return store.insert_dictionary(table, code.strip(), name.strip())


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
