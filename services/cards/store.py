from db.scripts import read_sql
from shared.db import session
from shared.errors import BusinessError, NotFoundError

from .models import Block, Card, Client, Holder

SERVICE = "cards"
SCHEMA = read_sql("cards.sql")
SEED = read_sql("cards_seed.sql")


def ensure() -> None:
    with session(SERVICE) as connection:
        connection.executescript(SCHEMA)
        count = connection.execute("SELECT COUNT(*) FROM clients").fetchone()[0]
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


def list_clients() -> list[Client]:
    return [Client(**dict(row)) for row in _all("SELECT * FROM clients ORDER BY id")]


def get_client(client_id: int) -> Client:
    row = _one("SELECT * FROM clients WHERE id = ?", (client_id,), f"Клиент {client_id} не найден")
    return Client(**dict(row))


def list_holders(client_id: int | None = None) -> list[Holder]:
    if client_id is None:
        rows = _all("SELECT * FROM holders ORDER BY id")
    else:
        rows = _all("SELECT * FROM holders WHERE client_id = ? ORDER BY id", (client_id,))
    return [Holder(**dict(row)) for row in rows]


def get_holder(holder_id: int) -> Holder:
    row = _one("SELECT * FROM holders WHERE id = ?", (holder_id,), f"Держатель {holder_id} не найден")
    return Holder(**dict(row))


def list_cards(holder_id: int | None = None) -> list[Card]:
    if holder_id is None:
        rows = _all("SELECT * FROM cards ORDER BY id")
    else:
        rows = _all("SELECT * FROM cards WHERE holder_id = ? ORDER BY id", (holder_id,))
    return [Card(**dict(row)) for row in rows]


def get_card(card_id: int) -> Card:
    row = _one("SELECT * FROM cards WHERE id = ?", (card_id,), f"Карточка {card_id} не найдена")
    return Card(**dict(row))


def list_blocks(card_id: int) -> list[Block]:
    rows = _all("SELECT * FROM blocks WHERE card_id = ? ORDER BY id", (card_id,))
    return [Block(**dict(row)) for row in rows]


def block_card(card_id: int, incident_id: int, decision_id: int, user_id: int, reason: str, blocked_at: str, before_commit=None) -> Block:
    if not reason.strip():
        raise BusinessError("Укажите причину блокировки")
    with session(SERVICE) as connection:
        card = connection.execute("SELECT status FROM cards WHERE id = ?", (card_id,)).fetchone()
        if card is None:
            raise NotFoundError(f"Карточка {card_id} не найдена")
        if card["status"] == "заблокирована":
            raise BusinessError("Карточка уже заблокирована")
        new_id = connection.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM blocks").fetchone()[0]
        connection.execute(
            """
            INSERT INTO blocks (id, card_id, incident_id, decision_id, user_id, reason, blocked_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (new_id, card_id, incident_id, decision_id, user_id, reason.strip(), blocked_at),
        )
        connection.execute("UPDATE cards SET status = 'заблокирована' WHERE id = ?", (card_id,))
        if before_commit is not None:
            before_commit(new_id)
    return list_blocks(card_id)[-1]
