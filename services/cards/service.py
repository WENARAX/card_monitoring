"""Блокировка карточки проверяет инцидент и полномочия сама, а не доверяет полям вызова."""

from dataclasses import asdict
from datetime import datetime

from services.cards import store
from services.cards.models import Block, Card, Client, Holder
from shared.cache import drop, get_json, put_json
from shared.errors import BusinessError
from shared.kafka_bus import publish_event
from shared.trace import scenario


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
    # Добавлено: карточка читается из Redis. После блокировки ключ сбрасывается.
    key = f"card:{card_id}"
    cached = get_json(key)
    if isinstance(cached, dict):
        return Card(**cached)
    card = store.get_card(card_id)
    put_json(key, asdict(card))
    return card


def list_blocks(card_id: int) -> list[Block]:
    return store.list_blocks(card_id)


def _confirmed_block(incident_id: int, user_id: int) -> tuple[int, int, str]:
    from grpc_gen.internal import access, incidents, operations, risk

    user = access.get_user(user_id)
    if user.status != "действует" or user.role != "аналитик":
        raise BusinessError("Блокировку карточки выполняет аналитик")
    incident = incidents.get_incident(incident_id)
    decision = incidents.latest_decision(incident_id)
    if decision is None or decision.outcome != "подтверждённое мошенничество":
        raise BusinessError("Блокировка возможна только после подтверждённого мошенничества")
    assessment = risk.get_assessment(incident.assessment_id)
    if assessment.subject_type != "операция":
        raise BusinessError("Блокировка относится к операции по карточке")
    operation = operations.get_operation(assessment.subject_id)
    return operation.card_id, decision.id, decision.comment


def block_card(card_id: int, incident_id: int, decision_id: int, user_id: int, reason: str) -> Block:
    del card_id, decision_id, reason
    with scenario("блокировка карточки"):
        card_id, decision_id, reason = _confirmed_block(incident_id, user_id)
        from grpc_gen.internal import access

        block = store.block_card(
            card_id,
            incident_id,
            decision_id,
            user_id,
            reason,
            datetime.now().isoformat(timespec="seconds"),
            before_commit=lambda _block_id: publish_event("card.blocked", "карточка", card_id, user_id),
        )
        drop(f"card:{card_id}")
        access.add_audit(user_id, "заблокировал карточку", "карточка", card_id)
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
