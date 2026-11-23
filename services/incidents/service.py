"""Решения по инциденту. Карточку этот сервис не меняет."""

from datetime import datetime
from decimal import Decimal

from shared.errors import BusinessError

from services.incidents import store
from services.incidents.models import Decision, Incident
from shared.kafka_bus import publish_event

CLOSED = {"ложное срабатывание", "подтверждённое мошенничество"}
REVIEW = {"ложное срабатывание", "подтверждённое мошенничество", "запрос сведений"}


def list_incidents() -> list[Incident]:
    return store.list_incidents()


def get_incident(incident_id: int) -> Incident:
    return store.get_incident(incident_id)


def list_decisions(incident_id: int) -> list[Decision]:
    return store.list_decisions(incident_id)


def get_decision(decision_id: int) -> Decision:
    return store.get_decision(decision_id)


def find_by_assessment(assessment_id: int) -> Incident | None:
    return store.find_by_assessment(assessment_id)


def open_incident(assessment_id: int, detected_at: str) -> Incident:
    incident = store.insert_incident(assessment_id, detected_at)
    publish_event("incident.opened", "инцидент", incident.id)
    return incident


def require_confirmed(incident_ids: list[int]) -> list[int]:
    if not incident_ids:
        raise BusinessError("Нужна ссылка на подтверждённый инцидент")
    for incident_id in incident_ids:
        incident = store.get_incident(incident_id)
        if incident.status != "подтверждённое мошенничество":
            raise BusinessError(f"Инцидент {incident_id} не подтверждён как мошенничество")
    return incident_ids


def _require_comment(comment: str) -> str:
    if not comment or not comment.strip():
        raise BusinessError("Комментарий обязателен")
    return comment.strip()


def release(incident_id: int, user_id: int, actor_role: str, comment: str, amount: str, amount_currency: str, threshold_amount: str, threshold_currency: str) -> Decision:
    if actor_role != "оператор":
        raise BusinessError("Снять приостановку может оператор")
    incident = store.get_incident(incident_id)
    if incident.status in CLOSED:
        raise BusinessError("Инцидент уже закрыт")
    if amount_currency != threshold_currency:
        raise BusinessError("Сумма операции и порог заданы в разных валютах. Сравнение невозможно")
    if Decimal(amount) > Decimal(threshold_amount):
        raise BusinessError("Сумма выше порога. Инцидент остаётся аналитику")
    decision = store.insert_decision(
        incident_id,
        user_id,
        "ложное срабатывание",
        _require_comment(comment),
        datetime.now().isoformat(timespec="seconds"),
    )
    publish_event("decision.recorded", "инцидент", incident_id, user_id)
    return decision


def review(incident_id: int, user_id: int, actor_role: str, outcome: str, comment: str) -> Decision:
    if actor_role != "аналитик":
        raise BusinessError("Разбор инцидента выполняет аналитик")
    if outcome not in REVIEW:
        raise BusinessError("Итог должен быть: ложное срабатывание, подтверждённое мошенничество или запрос сведений")
    incident = store.get_incident(incident_id)
    if incident.status in CLOSED:
        raise BusinessError("Инцидент уже закрыт")
    decision = store.insert_decision(
        incident_id,
        user_id,
        outcome,
        _require_comment(comment),
        datetime.now().isoformat(timespec="seconds"),
    )
    publish_event("decision.recorded", "инцидент", incident_id, user_id)
    return decision


def latest_decision(incident_id: int) -> Decision | None:
    decisions = store.list_decisions(incident_id)
    if not decisions:
        return None
    return decisions[-1]


def handlers() -> dict:
    return {
        "list_incidents": list_incidents,
        "get_incident": get_incident,
        "list_decisions": list_decisions,
        "get_decision": get_decision,
        "find_by_assessment": find_by_assessment,
        "open_incident": open_incident,
        "require_confirmed": require_confirmed,
        "release": release,
        "review": review,
        "latest_decision": latest_decision,
    }
