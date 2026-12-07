"""Решения по инциденту. Карточку этот сервис не меняет."""

from datetime import datetime
from decimal import Decimal

from shared.errors import BusinessError
from shared.trace import scenario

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
    existing = store.find_by_assessment(assessment_id)
    if existing is not None:
        return existing
    return store.insert_incident(
        assessment_id,
        detected_at,
        before_commit=lambda incident_id: publish_event("incident.opened", "инцидент", incident_id),
    )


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


def _subject_facts(incident: Incident) -> dict:
    from grpc_gen.internal import operations, risk

    assessment = risk.get_assessment(incident.assessment_id)
    if assessment.subject_type == "операция":
        operation = operations.get_operation(assessment.subject_id)
        amount, currency = operation.amount, operation.currency
    elif assessment.subject_type == "запрос аутентификации":
        request = operations.get_auth_request(assessment.subject_id)
        amount, currency = request.amount, request.currency
    else:
        raise BusinessError("Оценка не связана с операцией")
    return {"amount": amount, "currency": currency, "recommendation": assessment.recommendation}


def release(incident_id: int, user_id: int, actor_role: str, comment: str, amount: str, amount_currency: str, threshold_amount: str, threshold_currency: str, recommendation: str) -> Decision:
    del amount, amount_currency, threshold_amount, threshold_currency, recommendation
    with scenario("снятие приостановки"):
        return _release(incident_id, user_id, actor_role, comment)


def _release(incident_id: int, user_id: int, actor_role: str, comment: str) -> Decision:
    if actor_role != "оператор":
        raise BusinessError("Снять приостановку может оператор")
    from grpc_gen.internal import access, risk

    incident = store.get_incident(incident_id)
    facts = _subject_facts(incident)
    threshold = risk.current_threshold()
    if facts["recommendation"] != "приостановка":
        raise BusinessError("Снять приостановку можно только для рекомендации «приостановка»")
    if incident.status in CLOSED:
        raise BusinessError("Инцидент уже закрыт")
    if facts["currency"] != threshold.currency:
        raise BusinessError("Сумма операции и порог заданы в разных валютах. Сравнение невозможно")
    if Decimal(facts["amount"]) > Decimal(threshold.amount):
        raise BusinessError("Сумма выше порога. Инцидент остаётся аналитику")
    decision = store.insert_decision(
        incident_id,
        user_id,
        "ложное срабатывание",
        _require_comment(comment),
        datetime.now().isoformat(timespec="seconds"),
        before_commit=lambda _decision_id: publish_event("decision.recorded", "инцидент", incident_id, user_id),
    )
    access.add_audit(user_id, "снял приостановку", "инцидент", incident_id)
    return decision


def review(incident_id: int, user_id: int, actor_role: str, outcome: str, comment: str) -> Decision:
    with scenario("разбор инцидента"):
        return _review(incident_id, user_id, actor_role, outcome, comment)


def _review(incident_id: int, user_id: int, actor_role: str, outcome: str, comment: str) -> Decision:
    if actor_role != "аналитик":
        raise BusinessError("Разбор инцидента выполняет аналитик")
    if outcome not in REVIEW:
        raise BusinessError("Итог должен быть: ложное срабатывание, подтверждённое мошенничество или запрос сведений")
    incident = store.get_incident(incident_id)
    if incident.status in CLOSED:
        raise BusinessError("Инцидент уже закрыт")
    from grpc_gen.internal import access

    decision = store.insert_decision(
        incident_id,
        user_id,
        outcome,
        _require_comment(comment),
        datetime.now().isoformat(timespec="seconds"),
        before_commit=lambda _decision_id: publish_event("decision.recorded", "инцидент", incident_id, user_id),
    )
    access.add_audit(user_id, "зафиксировал решение", "инцидент", incident_id)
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
