"""Обработка событий своим сервисом. Открытие инцидента не делает шлюз."""

from shared.errors import BusinessError

from services.incidents import service

STOPPED = {"приостановка", "отклонение", "отказ"}


def handle_event(event: dict) -> None:
    # Добавлено: инцидент открывает этот сервис по событию assessment.completed,
    # а не шлюз GraphQL. Повтор той же оценки второй инцидент не создаёт.
    if not isinstance(event, dict):
        raise BusinessError("Событие не разобрано")
    if event.get("event_type") != "assessment.completed":
        return
    from grpc_gen.internal import risk

    assessment = risk.get_assessment(int(event["object_id"]))
    if assessment.recommendation not in STOPPED:
        return
    if service.find_by_assessment(assessment.id) is not None:
        return
    try:
        service.open_incident(assessment.id, assessment.created_at)
    except BusinessError as exc:
        if "уже открыт" not in str(exc):
            raise
