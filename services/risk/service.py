"""Оценка операции. Без действующей модели показатель считают правила. Проект правила в расчёт не входит."""

import json
from datetime import datetime
from decimal import Decimal, InvalidOperation

from dataclasses import asdict

from shared.cache import drop, get_json, put_json
from shared.errors import BusinessError

from services.risk import store
from services.risk.features import build_features
from services.risk.models import Assessment, Rule, RuleHit, Threshold
from services.risk.training import activate, archive_active, list_models, predict_score, train
from shared.kafka_bus import publish_event

HIGH = Decimal(40)
SEVERE = Decimal(80)
SCORE_LIMIT = 100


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
    # Добавлено: порог оператора кешируется и сбрасывается при set_threshold.
    cached = get_json("threshold")
    if isinstance(cached, dict):
        return Threshold(**cached)
    threshold = store.current_threshold()
    put_json("threshold", asdict(threshold))
    return threshold


def _acting_rules() -> list[Rule]:
    # Добавлено: в кеше только правила «действует». Проект в оценку не попадает.
    cached = get_json("rules:active")
    if isinstance(cached, list):
        return [Rule(**item) for item in cached]
    rules = [rule for rule in store.list_rules() if rule.state == "действует"]
    put_json("rules:active", [asdict(rule) for rule in rules])
    return rules


def _matches(rule: Rule, amount: str, currency: str, country_code: str | None, category_code: str | None) -> bool:
    if rule.min_amount is not None:
        if currency != (rule.amount_currency or ""):
            return False
        try:
            if Decimal(amount) < Decimal(rule.min_amount):
                return False
        except InvalidOperation:
            return False
    if rule.country_not is not None and country_code == rule.country_not:
        return False
    if rule.country_not is not None and not country_code:
        return False
    if rule.category_code is not None and category_code != rule.category_code:
        return False
    return any(value is not None for value in (rule.min_amount, rule.country_not, rule.category_code))


def _normalize_score(score: int) -> int:
    if score < 0:
        return 0
    if score > SCORE_LIMIT:
        return SCORE_LIMIT
    return score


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


def _respect_authentication(
    subject_type: str,
    score: int,
    recommendation: str,
    auth_mode: str | None,
    auth_result: str | None,
) -> tuple[int, str]:
    if subject_type != "операция":
        return score, recommendation
    if auth_mode != "отказ" and auth_result != "отказ":
        return score, recommendation
    if score < int(SEVERE):
        score = int(SEVERE)
    return score, "отклонение"


def _present(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


def _validate_machine_condition(
    min_amount: str | None,
    amount_currency: str | None,
    country_not: str | None,
    category_code: str | None,
) -> tuple[str | None, str | None, str | None, str | None]:
    min_amount = _present(min_amount)
    amount_currency = _present(amount_currency)
    country_not = _present(country_not)
    category_code = _present(category_code)
    if min_amount is None and country_not is None and category_code is None:
        raise BusinessError("Укажите машинно-обрабатываемое условие: минимальную сумму, страну или категорию получателя")
    if min_amount is not None:
        try:
            amount = Decimal(min_amount)
        except InvalidOperation:
            raise BusinessError("Минимальная сумма должна быть числом") from None
        if amount <= 0:
            raise BusinessError("Минимальная сумма должна быть больше нуля")
        if amount_currency is None:
            raise BusinessError("Для минимальной суммы укажите валюту")
    elif amount_currency is not None:
        raise BusinessError("Валюта указана без минимальной суммы")
    return min_amount, amount_currency, country_not, category_code


def _complete(
    subject_type: str,
    subject_id: int,
    score: int,
    created_at: str,
    hits: list[tuple[int, int]],
    score_source: str,
    model_id: int | None,
    features_json: str,
    auth_mode: str | None,
    auth_result: str | None,
) -> Assessment:
    score = _normalize_score(score)
    recommendation = _recommendation(subject_type, score)
    score, recommendation = _respect_authentication(subject_type, score, recommendation, auth_mode, auth_result)
    return _save_assessment(
        subject_type,
        subject_id,
        score,
        recommendation,
        created_at,
        hits,
        score_source,
        model_id,
        features_json,
    )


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
    auth_result: str | None = None,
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
        auth_result,
    )
    features_json = json.dumps(features, ensure_ascii=False)
    if card_status == "заблокирована":
        recommendation = "отказ" if subject_type == "запрос аутентификации" else "отклонение"
        return _save_assessment(
            subject_type, subject_id, 100, recommendation, now, [], "правила", None, features_json
        )
    predicted = predict_score(features)
    if predicted is not None:
        score, model_id = predicted
        return _complete(
            subject_type,
            subject_id,
            score,
            now,
            [],
            "модель",
            model_id,
            features_json,
            auth_mode,
            auth_result,
        )
    hits: list[tuple[int, int]] = []
    score = 0
    for rule in _acting_rules():
        if _matches(rule, amount, currency, country_code, category_code):
            score += rule.score_weight
            hits.append((rule.id, rule.score_weight))
    return _complete(
        subject_type,
        subject_id,
        score,
        now,
        hits,
        "правила",
        None,
        features_json,
        auth_mode,
        auth_result,
    )


def _save_assessment(*args, **kwargs) -> Assessment:
    return store.save_assessment(
        *args,
        before_commit=lambda assessment_id: publish_event("assessment.completed", "оценка", assessment_id),
        **kwargs,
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
    from grpc_gen.internal import access, incidents

    incidents.require_confirmed(incident_ids)
    min_amount, amount_currency, country_not, category_code = _validate_machine_condition(
        min_amount,
        amount_currency,
        country_not,
        category_code,
    )
    rule = store.save_rule(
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
    access.add_audit(author_id, "создал проект правила", "правило", rule.id)
    return rule


def decide_rule(rule_id: int, actor_id: int, actor_role: str, approved: bool) -> Rule:
    if actor_role != "руководитель":
        raise BusinessError("Утверждать и отклонять правило может только руководитель службы мониторинга")
    rule = store.get_rule(rule_id)
    if rule.state != "проект":
        raise BusinessError("Решение можно принять только по правилу в состоянии «проект»")
    if approved:
        _validate_machine_condition(rule.min_amount, rule.amount_currency, rule.country_not, rule.category_code)
    from grpc_gen.internal import access

    rule = store.update_rule_state(
        rule_id,
        "действует" if approved else "отклонено",
        actor_id,
        datetime.now().isoformat(timespec="seconds"),
        before_commit=lambda rule_id: publish_event("rule.changed", "правило", rule_id, actor_id),
    )
    drop("rules:active")
    access.add_audit(actor_id, "утвердил правило" if approved else "отклонил правило", "правило", rule.id)
    return rule


def set_threshold(actor_id: int, actor_role: str, amount: str, currency: str) -> Threshold:
    if actor_role != "руководитель":
        raise BusinessError("Порог задаёт руководитель службы мониторинга")
    if Decimal(amount) < 0:
        raise BusinessError("Порог не может быть отрицательным")
    from grpc_gen.internal import access

    threshold = store.save_threshold(amount, currency, actor_id, datetime.now().isoformat(timespec="seconds"))
    drop("threshold")
    access.add_audit(actor_id, "изменил порог", "порог", actor_id)
    return threshold


def list_score_models() -> list[dict]:
    return list_models()


def _training_samples() -> list[dict]:
    from grpc_gen.internal import incidents

    samples = []
    for incident in incidents.list_incidents():
        if incident.status == "ложное срабатывание":
            label = 0
        elif incident.status == "подтверждённое мошенничество":
            label = 1
        else:
            continue
        assessment = store.get_assessment(incident.assessment_id)
        if not assessment.features_json:
            continue
        features = json.loads(assessment.features_json)
        features["fraud"] = label
        samples.append(features)
    return samples


def train_model(actor_role: str, author_id: int, algorithm: str, samples: list[dict] | None = None) -> dict:
    del samples
    if actor_role != "аналитик":
        raise BusinessError("Проект модели готовит аналитик")
    from grpc_gen.internal import access

    created = train(
        algorithm,
        _training_samples(),
        author_id,
        before_commit=lambda model_id: publish_event("model.changed", "модель", model_id, author_id),
    )
    access.add_audit(author_id, "создал проект модели", "модель", created["id"])
    return created


def _session_user_id() -> int:
    from shared.call_context import staff_token

    from grpc_gen.internal import access

    token = staff_token.get()
    if not token:
        raise BusinessError("Вызов не подтверждён сессией сотрудника")
    return access.resolve_session(token).id


def activate_model(actor_role: str, model_id: int) -> dict:
    if actor_role != "руководитель":
        raise BusinessError("Версию модели включает руководитель службы мониторинга")
    from grpc_gen.internal import access

    changed = activate(
        model_id,
        before_commit=lambda changed_id: publish_event("model.changed", "модель", changed_id, 0),
    )
    access.add_audit(_session_user_id(), "включил модель", "модель", model_id)
    return changed


def use_rules(actor_role: str) -> dict:
    if actor_role != "руководитель":
        raise BusinessError("Вернуться к правилам может руководитель службы мониторинга")
    from grpc_gen.internal import access

    archive_active(before_commit=lambda _model_id: publish_event("model.changed", "модель", 0))
    access.add_audit(_session_user_id(), "оставил правила", "модель", 0)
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
