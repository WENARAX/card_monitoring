"""Оценка операции. Без действующей модели показатель считают правила. Проект правила в расчёт не входит."""

import json
from datetime import datetime
from decimal import Decimal

from shared.errors import BusinessError

from services.risk import store
from services.risk.features import build_features
from services.risk.models import Assessment, Rule, RuleHit, Threshold
from services.risk.training import activate, archive_active, list_models, predict_score, train
from shared.kafka_bus import publish_event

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
    channel_code: str | None = None,
    created_at: str | None = None,
    limit_checked: bool = False,
    auth_mode: str | None = None,
    device_summary: str | None = None,
    merchant_summary: str | None = None,
    external_verdict: str | None = None,
) -> Assessment:
    if subject_type not in {"операция", "запрос аутентификации"}:
        raise BusinessError("Оценивается операция или запрос аутентификации")
    now = created_at or datetime.now().isoformat(timespec="seconds")
    features = build_features(
        amount,
        currency,
        country_code,
        category_code,
        card_status,
        channel_code,
        now,
        limit_checked,
        auth_mode,
        device_summary,
        merchant_summary,
        external_verdict,
    )
    features_json = json.dumps(features, ensure_ascii=False)
    if card_status == "заблокирована":
        recommendation = "отказ" if subject_type == "запрос аутентификации" else "отклонение"
        return _emit(
            store.save_assessment(
                subject_type, subject_id, 100, recommendation, now, [], "правила", None, features_json
            )
        )
    predicted = predict_score(features)
    if predicted is not None:
        score, model_id = predicted
        return _emit(
            store.save_assessment(
                subject_type,
                subject_id,
                score,
                _recommendation(subject_type, score),
                now,
                [],
                "модель",
                model_id,
                features_json,
            )
        )
    hits: list[tuple[int, int]] = []
    score = 0
    for rule in store.list_rules():
        if rule.state != "действует":
            continue
        if _matches(rule, amount, currency, country_code, category_code):
            score += rule.score_weight
            hits.append((rule.id, rule.score_weight))
    return _emit(
        store.save_assessment(
            subject_type,
            subject_id,
            score,
            _recommendation(subject_type, score),
            now,
            hits,
            "правила",
            None,
            features_json,
        )
    )


def _emit(assessment: Assessment) -> Assessment:
    publish_event("assessment.completed", "оценка", assessment.id)
    return assessment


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
    rule = store.update_rule_state(
        rule_id,
        "действует" if approved else "отклонено",
        actor_id,
        datetime.now().isoformat(timespec="seconds"),
    )
    publish_event("rule.changed", "правило", rule.id, actor_id)
    return rule


def set_threshold(actor_id: int, actor_role: str, amount: str, currency: str) -> Threshold:
    if actor_role != "руководитель":
        raise BusinessError("Порог задаёт руководитель службы мониторинга")
    if Decimal(amount) < 0:
        raise BusinessError("Порог не может быть отрицательным")
    return store.save_threshold(amount, currency, actor_id, datetime.now().isoformat(timespec="seconds"))


def list_score_models() -> list[dict]:
    return list_models()


def train_model(actor_role: str, author_id: int, algorithm: str, samples: list[dict]) -> dict:
    if actor_role != "аналитик":
        raise BusinessError("Проект модели готовит аналитик")
    created = train(algorithm, samples, author_id)
    publish_event("model.changed", "модель", created["id"], author_id)
    return created


def activate_model(actor_role: str, model_id: int) -> dict:
    if actor_role != "руководитель":
        raise BusinessError("Версию модели включает руководитель службы мониторинга")
    changed = activate(model_id)
    publish_event("model.changed", "модель", changed["id"], 0)
    return changed


def use_rules(actor_role: str) -> dict:
    if actor_role != "руководитель":
        raise BusinessError("Вернуться к правилам может руководитель службы мониторинга")
    archive_active()
    publish_event("model.changed", "модель", 0)
    return {"state": "правила"}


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
        "list_score_models": list_score_models,
        "train_model": train_model,
        "activate_model": activate_model,
        "use_rules": use_rules,
        "draft_rule": draft_rule,
        "decide_rule": decide_rule,
        "set_threshold": set_threshold,
    }
