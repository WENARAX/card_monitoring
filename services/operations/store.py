from db.scripts import read_sql
from shared.db import session
from shared.errors import BusinessError, NotFoundError

from .models import AuthRequest, DictionaryItem, Operation

SERVICE = "operations"
SCHEMA = read_sql("operations.sql")
SEED = read_sql("operations_seed.sql")


def ensure() -> None:
    with session(SERVICE) as connection:
        connection.executescript(SCHEMA)
        count = connection.execute("SELECT COUNT(*) FROM channels").fetchone()[0]
        if count == 0:
            connection.executescript(SEED)


def _one(sql: str, params: tuple, message: str):
    ensure()
    with session(SERVICE) as connection:
        row = connection.execute(sql, params).fetchone()
    if row is None:
        raise NotFoundError(message)
    return row


def _all(sql: str, params: tuple = ()):
    ensure()
    with session(SERVICE) as connection:
        return connection.execute(sql, params).fetchall()


def _dict_items(table: str) -> list[DictionaryItem]:
    return [DictionaryItem(**dict(row)) for row in _all(f"SELECT * FROM {table} ORDER BY id")]


def list_channels() -> list[DictionaryItem]:
    return _dict_items("channels")


def get_channel(item_id: int) -> DictionaryItem:
    row = _one("SELECT * FROM channels WHERE id = ?", (item_id,), f"Канал {item_id} не найден")
    return DictionaryItem(**dict(row))


def list_countries() -> list[DictionaryItem]:
    return _dict_items("countries")


def get_country(item_id: int) -> DictionaryItem:
    row = _one("SELECT * FROM countries WHERE id = ?", (item_id,), f"Страна {item_id} не найдена")
    return DictionaryItem(**dict(row))


def list_categories() -> list[DictionaryItem]:
    return _dict_items("categories")


def get_category(item_id: int) -> DictionaryItem:
    row = _one(
        "SELECT * FROM categories WHERE id = ?",
        (item_id,),
        f"Категория получателя {item_id} не найдена",
    )
    return DictionaryItem(**dict(row))


def list_auth_requests() -> list[AuthRequest]:
    return [AuthRequest(**dict(row)) for row in _all("SELECT * FROM auth_requests ORDER BY id")]


def get_auth_request(request_id: int) -> AuthRequest:
    row = _one(
        "SELECT * FROM auth_requests WHERE id = ?",
        (request_id,),
        f"Запрос аутентификации {request_id} не найден",
    )
    return AuthRequest(**dict(row))


def find_operation_by_auth_request(request_id: int) -> Operation | None:
    ensure()
    with session(SERVICE) as connection:
        row = connection.execute(
            "SELECT * FROM operations WHERE auth_request_id = ?",
            (request_id,),
        ).fetchone()
    if row is None:
        return None
    return Operation(**dict(row))


def list_operations() -> list[Operation]:
    return [Operation(**dict(row)) for row in _all("SELECT * FROM operations ORDER BY id")]


def get_operation(operation_id: int) -> Operation:
    row = _one(
        "SELECT * FROM operations WHERE id = ?",
        (operation_id,),
        f"Операция {operation_id} не найдена",
    )
    return Operation(**dict(row))


def find_dictionary(table: str, code: str) -> DictionaryItem | None:
    ensure()
    with session(SERVICE) as connection:
        row = connection.execute(f"SELECT * FROM {table} WHERE code = ?", (code,)).fetchone()
    if row is None:
        return None
    return DictionaryItem(**dict(row))


def references(column: str, item_id: int) -> int:
    ensure()
    with session(SERVICE) as connection:
        return connection.execute(
            f"SELECT COUNT(*) FROM operations WHERE {column} = ?",
            (item_id,),
        ).fetchone()[0]


def insert_dictionary(table: str, code: str, name: str) -> DictionaryItem:
    with session(SERVICE) as connection:
        exists = connection.execute(f"SELECT id FROM {table} WHERE code = ?", (code,)).fetchone()
        if exists is not None:
            raise BusinessError("Такое значение справочника уже есть")
        new_id = connection.execute(f"SELECT COALESCE(MAX(id), 0) + 1 FROM {table}").fetchone()[0]
        connection.execute(
            f"INSERT INTO {table} (id, code, name) VALUES (?, ?, ?)",
            (new_id, code, name),
        )
    return DictionaryItem(id=new_id, code=code, name=name)


def delete_dictionary(table: str, item_id: int) -> None:
    with session(SERVICE) as connection:
        row = connection.execute(f"SELECT id FROM {table} WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            raise NotFoundError("Значение справочника не найдено")
        connection.execute(f"DELETE FROM {table} WHERE id = ?", (item_id,))


def register(operation: dict, auth_request: dict | None, before_commit=None) -> Operation:
    with session(SERVICE) as connection:
        auth_id = None
        if auth_request is not None:
            auth_id = connection.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM auth_requests").fetchone()[0]
            connection.execute(
                """
                INSERT INTO auth_requests (
                    id, card_id, amount, currency, mode, result, device_summary,
                    merchant_summary, external_verdict, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    auth_id,
                    auth_request["card_id"],
                    auth_request["amount"],
                    auth_request["currency"],
                    auth_request["mode"],
                    auth_request["result"],
                    auth_request["device_summary"],
                    auth_request["merchant_summary"],
                    auth_request["external_verdict"],
                    auth_request["created_at"],
                ),
            )
        new_id = connection.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM operations").fetchone()[0]
        connection.execute(
            """
            INSERT INTO operations (
                id, card_id, auth_request_id, channel_id, country_id, category_id,
                amount, currency, recipient, limit_checked, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_id,
                operation["card_id"],
                auth_id,
                operation["channel_id"],
                operation["country_id"],
                operation["category_id"],
                operation["amount"],
                operation["currency"],
                operation["recipient"],
                operation["limit_checked"],
                operation["created_at"],
            ),
        )
        if before_commit is not None:
            before_commit(new_id)
    return get_operation(new_id)
