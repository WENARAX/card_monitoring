"""Бизнес-операции сервиса карточек. Чужие базы не читает."""

from datetime import datetime

from services.cards import store
from services.cards.models import Block, Card, Client, Holder
from shared.kafka_bus import publish_event


def list_clients() -> list[Client]:
    return store.list_clients()


def get_client(client_id: int) -> Client:
    return store.get_client(client_id)


def list_holders(client_id: int | None = None) -> list[Holder]:
    return store.list_holders(client_id)


def get_holder(holder_id: int) -> Holder:
    return store.get_holder(holder_id)


def list_cards(holder_id: int | None = None) -> list[Card]:
    return store.list_cards(holder_id)


def get_card(card_id: int) -> Card:
    return store.get_card(card_id)


def list_blocks(card_id: int) -> list[Block]:
    return store.list_blocks(card_id)


def block_card(card_id: int, incident_id: int, decision_id: int, user_id: int, reason: str) -> Block:
    block = store.block_card(
        card_id,
        incident_id,
        decision_id,
        user_id,
        reason,
        datetime.now().isoformat(timespec="seconds"),
    )
    publish_event("card.blocked", "карточка", block.card_id, user_id)
    return block


def handlers() -> dict:
    return {
        "list_clients": list_clients,
        "get_client": get_client,
        "list_holders": list_holders,
        "get_holder": get_holder,
        "list_cards": list_cards,
        "get_card": get_card,
        "list_blocks": list_blocks,
        "block_card": block_card,
    }
