"""Оценка по действующим правилам. Проект правила в расчёт не входит."""

from datetime import datetime
from decimal import Decimal

from shared.errors import BusinessError

from services.risk import store
from services.risk.models import Assessment, Rule, RuleHit, Threshold

HIGH = Decimal(40)
SEVERE = Decimal(80)


def list_rules(state: str | None = None) -> list[Rule]:
    rules = store.list_rules()
    if state is None:
        return rules
    return [rule for rule in rules if rule.state == state]


def get_rule(rule_id: int) -> Rule:
    return store.get_rule(rule_id)


def list_assessments() -> list[Assessment]:
    return store.list_assessments()


def get_assessment(assessment_id: int) -> Assessment:
    return store.get_assessment(assessment_id)


def find_assessment(subject_type: str, subject_id: int) -> Assessment | None:
    return store.find_assessment(subject_type, subject_id)


def list_hits(assessment_id: int) -> list[RuleHit]:
    return store.list_hits(assessment_id)


def current_threshold() -> Threshold:
    return store.current_threshold()


def _matches(rule: Rule, amount: str, currency: str, country_code: str | None, category_code: str | None) -> bool:
    if rule.min_amount is not None:
        if currency != (rule.amount_currency or ""):
            return False
        if Decimal(amount) < Decimal(rule.min_amount):
            return False
    if rule.country_not is not None and country_code == rule.country_not:
        return False
    if rule.country_not is not None and not country_code:
        return False
    if rule.category_code is not None and category_code != rule.category_code:
        return False
    return any(value is not None for value in (rule.min_amount, rule.country_not, rule.category_code))


def _recommendation(subject_type: str, score: int) -> str:
    if subject_type == "запрос аутентификации":
        if score >= SEVERE:
            return "отказ"
        if score >= HIGH:
            return "challenge"
        return "frictionless"
    if score >= SEVERE:
        return "отклонение"
    if score >= HIGH:
        return "приостановка"
    return "пропуск"


def assess(
    subject_type: str,
    subject_id: int,
    amount: str,
    currency: str,
    country_code: str | None = None,
    category_code: str | None = None,
    card_status: str = "действует",
) -> Assessment:
    if subject_type not in {"операция", "запрос аутентификации"}:
        raise BusinessError("Оценивается операция или запрос аутентификации")
    now = datetime.now().isoformat(timespec="seconds")
    if card_status == "заблокирована":
        recommendation = "отказ" if subject_type == "запрос аутентификации" else "отклонение"
        return store.save_assessment(subject_type, subject_id, 100, recommendation, now, [])
    hits: list[tuple[int, int]] = []
    score = 0
    for rule in store.list_rules():
        if rule.state != "действует":
            continue
        if _matches(rule, amount, currency, country_code, category_code):
            score += rule.score_weight
            hits.append((rule.id, rule.score_weight))
    return store.save_assessment(
        subject_type,
        subject_id,
        score,
        _recommendation(subject_type, score),
        now,
        hits,
    )


def draft_rule(
    actor_role: str,
    author_id: int,
    condition: str,
    score_weight: int,
    incident_ids: list[int],
    min_amount: str | None = None,
    amount_currency: str | None = None,
    country_not: str | None = None,
    category_code: str | None = None,
) -> Rule:
    if actor_role != "аналитик":
        raise BusinessError("Проект правила готовит аналитик")
    if not condition.strip():
        raise BusinessError("Условие не задано")
    if score_weight <= 0:
        raise BusinessError("Вклад в показатель должен быть больше нуля")
    if not incident_ids:
        raise BusinessError("Нужна ссылка на подтверждённый инцидент")
    return store.save_rule(
        condition.strip(),
        score_weight,
        author_id,
        datetime.now().isoformat(timespec="seconds"),
        min_amount,
        amount_currency,
        country_not,
        category_code,
        incident_ids,
    )


def decide_rule(rule_id: int, actor_id: int, actor_role: str, approved: bool) -> Rule:
    if actor_role != "руководитель":
        raise BusinessError("Утверждать и отклонять правило может только руководитель службы мониторинга")
    rule = store.get_rule(rule_id)
    if rule.state != "проект":
        raise BusinessError("Решение можно принять только по правилу в состоянии «проект»")
    return store.update_rule_state(
        rule_id,
        "действует" if approved else "отклонено",
        actor_id,
        datetime.now().isoformat(timespec="seconds"),
    )


def set_threshold(actor_id: int, actor_role: str, amount: str, currency: str) -> Threshold:
    if actor_role != "руководитель":
        raise BusinessError("Порог задаёт руководитель службы мониторинга")
    if Decimal(amount) < 0:
        raise BusinessError("Порог не может быть отрицательным")
    return store.save_threshold(amount, currency, actor_id, datetime.now().isoformat(timespec="seconds"))


def handlers() -> dict:
    return {
        "list_rules": list_rules,
        "get_rule": get_rule,
        "list_assessments": list_assessments,
        "get_assessment": get_assessment,
        "find_assessment": find_assessment,
        "list_hits": list_hits,
        "current_threshold": current_threshold,
        "assess": assess,
        "draft_rule": draft_rule,
        "decide_rule": decide_rule,
        "set_threshold": set_threshold,
    }
