"""Сборка ответов для сценариев из записки. К таблицам сервисов этот модуль не обращается."""

import json
from dataclasses import dataclass
from decimal import Decimal

from graphql_api.clients.grpc_clients import build_clients
from shared.errors import BusinessError, NotFoundError

CLIENTS = build_clients()
STOPPED = {"приостановка", "отклонение", "отказ"}


@dataclass(frozen=True)
class FiredRule:
    id: int
    condition: str
    weight: int
    state: str


@dataclass(frozen=True)
class DecisionView:
    outcome: str
    comment: str
    created_at: str
    author_name: str
    author_role: str


@dataclass(frozen=True)
class BlockView:
    reason: str
    blocked_at: str
    author_name: str
    author_role: str


@dataclass(frozen=True)
class HistoryItem:
    amount: str
    currency: str
    created_at: str
    channel_name: str
    recipient: str


@dataclass(frozen=True)
class IncidentQueueItem:
    id: int
    status: str
    detected_at: str
    amount: str
    currency: str
    channel_code: str
    channel_name: str
    recipient: str
    score: int
    recommendation: str
    masked_pan: str
    operation_id: int | None


@dataclass(frozen=True)
class OperationCard:
    id: int
    amount: str
    currency: str
    created_at: str
    recipient: str
    limit_checked: bool
    channel_name: str
    country_name: str
    category_name: str | None
    masked_pan: str
    card_status: str
    payment_system: str
    holder_name: str
    client_name: str
    auth_mode: str | None
    auth_result: str | None
    score: int
    recommendation: str
    score_source: str
    fired_rules: list[FiredRule]
    decisions: list[DecisionView]
    blocks: list[BlockView]
    history: list[HistoryItem]


@dataclass(frozen=True)
class RuleView:
    id: int
    condition: str
    score_weight: int
    state: str
    created_at: str
    decided_at: str | None
    author_name: str
    approver_name: str | None


@dataclass(frozen=True)
class MoneyTotal:
    currency: str
    amount: str


@dataclass(frozen=True)
class ActionResult:
    message: str


@dataclass(frozen=True)
class ScoreModelView:
    id: int
    algorithm: str
    state: str
    sample_count: int
    created_at: str
    author_name: str


@dataclass(frozen=True)
class StaffView:
    id: int
    login: str
    role: str
    status: str
    full_name: str


@dataclass(frozen=True)
class DictionaryView:
    id: int
    code: str
    name: str


@dataclass(frozen=True)
class Dictionaries:
    channels: list[DictionaryView]
    countries: list[DictionaryView]
    categories: list[DictionaryView]


@dataclass(frozen=True)
class MonitoredCard:
    id: int
    masked_pan: str
    status: str
    payment_system: str
    holder_name: str
    card_type: str


@dataclass(frozen=True)
class ThresholdView:
    amount: str
    currency: str


@dataclass(frozen=True)
class AuditView:
    id: int
    action: str
    object_type: str
    object_id: int
    created_at: str
    user_name: str


@dataclass(frozen=True)
class Report:
    incident_count: int
    stopped_amounts: list[MoneyTotal]
    false_positive_share: str | None
    notice: str | None
    channel_name: str | None
    fired_rules: list[FiredRule]


def incident_queue(
    status: str | None = None,
    channel_code: str | None = None,
    min_amount: str | None = None,
    max_amount: str | None = None,
    sort_by: str = "detectedAt",
    descending: bool = True,
    search: str | None = None,
) -> list[IncidentQueueItem]:
    keys = {
        "detectedAt": lambda item: item.detected_at,
        "amount": lambda item: Decimal(item.amount),
        "score": lambda item: item.score,
    }
    if sort_by not in keys:
        raise BusinessError("Сортировка возможна по detectedAt, amount или score")
    items = []
    for incident in CLIENTS.incidents.list_incidents():
        facts = _incident_facts(incident)
        if status is not None and incident.status != status:
            continue
        if channel_code is not None and facts["channel_code"] != channel_code:
            continue
        amount = Decimal(facts["amount"])
        if min_amount is not None and amount < Decimal(min_amount):
            continue
        if max_amount is not None and amount > Decimal(max_amount):
            continue
        if search is not None and search.strip():
            needle = search.casefold().strip()
            haystack = f"{facts['recipient']} {facts['card'].masked_pan}".casefold()
            if needle not in haystack:
                continue
        items.append(
            IncidentQueueItem(
                id=incident.id,
                status=incident.status,
                detected_at=incident.detected_at,
                amount=facts["amount"],
                currency=facts["currency"],
                channel_code=facts["channel_code"],
                channel_name=facts["channel_name"],
                recipient=facts["recipient"],
                score=facts["assessment"].score,
                recommendation=facts["assessment"].recommendation,
                masked_pan=facts["card"].masked_pan,
                operation_id=facts["operation_id"],
            )
        )
    return sorted(items, key=keys[sort_by], reverse=descending)


def get_operation_card(operation_id: int) -> OperationCard:
    operation = CLIENTS.operations.get_operation(operation_id)
    card = CLIENTS.cards.get_card(operation.card_id)
    holder = CLIENTS.cards.get_holder(card.holder_id)
    client = CLIENTS.cards.get_client(card.client_id)
    channel = CLIENTS.operations.get_channel(operation.channel_id)
    country = CLIENTS.operations.get_country(operation.country_id)
    category = (
        CLIENTS.operations.get_category(operation.category_id)
        if operation.category_id is not None
        else None
    )
    auth_mode = None
    auth_result = None
    if operation.auth_request_id is not None:
        auth_request = CLIENTS.operations.get_auth_request(operation.auth_request_id)
        auth_mode = auth_request.mode
        auth_result = auth_request.result
    assessment = CLIENTS.risk.find_assessment("операция", operation.id)
    if assessment is None:
        raise NotFoundError(f"Оценка операции {operation.id} не найдена")
    incident = _incident_for_assessment(assessment.id)
    decisions = _decision_views(incident.id) if incident is not None else []
    return OperationCard(
        id=operation.id,
        amount=operation.amount,
        currency=operation.currency,
        created_at=operation.created_at,
        recipient=operation.recipient,
        limit_checked=bool(operation.limit_checked),
        channel_name=channel.name,
        country_name=country.name,
        category_name=category.name if category is not None else None,
        masked_pan=card.masked_pan,
        card_status=card.status,
        payment_system=card.payment_system,
        holder_name=holder.full_name,
        client_name=client.name,
        auth_mode=auth_mode,
        auth_result=auth_result,
        score=assessment.score,
        recommendation=assessment.recommendation,
        score_source=assessment.score_source,
        fired_rules=_fired_rules(assessment.id),
        decisions=decisions,
        blocks=_block_views(card.id),
        history=_history(card.id, operation.id),
    )


def list_rules(state: str | None = None) -> list[RuleView]:
    return [_rule_view(item) for item in CLIENTS.risk.list_rules(state)]


def get_rule(rule_id: int) -> RuleView:
    return _rule_view(CLIENTS.risk.get_rule(rule_id))


def build_report(channel_code: str | None = None) -> Report:
    channel_name = None
    if channel_code is not None:
        channel_name = _channel_by_code(channel_code).name
    included = []
    for incident in CLIENTS.incidents.list_incidents():
        facts = _incident_facts(incident)
        if channel_name is not None and facts["channel_name"] != channel_name:
            continue
        included.append((incident, facts))
    if not included:
        return Report(
            incident_count=0,
            stopped_amounts=[],
            false_positive_share=None,
            notice="За период нет инцидентов",
            channel_name=channel_name,
            fired_rules=[],
        )
    false_count = sum(1 for incident, _facts in included if incident.status == "ложное срабатывание")
    totals: dict[str, Decimal] = {}
    fired: dict[int, FiredRule] = {}
    for incident, facts in included:
        if incident.status != "ложное срабатывание" and facts["assessment"].recommendation in STOPPED:
            currency = facts["currency"]
            totals[currency] = totals.get(currency, Decimal("0.00")) + Decimal(facts["amount"])
        for rule in _fired_rules(facts["assessment"].id):
            fired[rule.id] = rule
    share = (Decimal(false_count) / Decimal(len(included))).quantize(Decimal("0.01"))
    return Report(
        incident_count=len(included),
        stopped_amounts=[
            MoneyTotal(currency=code, amount=f"{amount.quantize(Decimal('0.01'))}")
            for code, amount in sorted(totals.items())
        ],
        false_positive_share=f"{share}",
        notice=None,
        channel_name=channel_name,
        fired_rules=list(fired.values()),
    )


def _incident_facts(incident) -> dict:
    assessment = CLIENTS.risk.get_assessment(incident.assessment_id)
    if assessment.subject_type == "операция":
        operation = CLIENTS.operations.get_operation(assessment.subject_id)
        channel = CLIENTS.operations.get_channel(operation.channel_id)
        card = CLIENTS.cards.get_card(operation.card_id)
        return {
            "assessment": assessment,
            "amount": operation.amount,
            "currency": operation.currency,
            "channel_code": channel.code,
            "channel_name": channel.name,
            "recipient": operation.recipient,
            "card": card,
            "operation_id": operation.id,
        }
    if assessment.subject_type == "запрос аутентификации":
        request = CLIENTS.operations.get_auth_request(assessment.subject_id)
        card = CLIENTS.cards.get_card(request.card_id)
        linked = CLIENTS.operations.find_operation_by_auth_request(request.id)
        return {
            "assessment": assessment,
            "amount": request.amount,
            "currency": request.currency,
            "channel_code": "internet",
            "channel_name": "интернет",
            "recipient": request.merchant_summary,
            "card": card,
            "operation_id": None if linked is None else linked.id,
        }
    raise NotFoundError(f"Оценка {assessment.id} не связана с операцией или запросом аутентификации")


def _incident_for_assessment(assessment_id: int):
    return CLIENTS.incidents.find_by_assessment(assessment_id)


def _fired_rules(assessment_id: int) -> list[FiredRule]:
    rules = []
    for hit in CLIENTS.risk.list_hits(assessment_id):
        rule = CLIENTS.risk.get_rule(hit.rule_id)
        rules.append(FiredRule(id=rule.id, condition=rule.condition, weight=hit.weight, state=rule.state))
    return rules


def _decision_views(incident_id: int) -> list[DecisionView]:
    views = []
    for decision in CLIENTS.incidents.list_decisions(incident_id):
        author = CLIENTS.access.get_user(decision.user_id)
        views.append(
            DecisionView(
                outcome=decision.outcome,
                comment=decision.comment,
                created_at=decision.created_at,
                author_name=author.full_name,
                author_role=author.role,
            )
        )
    return views


def _block_views(card_id: int) -> list[BlockView]:
    views = []
    for block in CLIENTS.cards.list_blocks(card_id):
        author = CLIENTS.access.get_user(block.user_id)
        views.append(
            BlockView(
                reason=block.reason,
                blocked_at=block.blocked_at,
                author_name=author.full_name,
                author_role=author.role,
            )
        )
    return views


def _history(card_id: int, current_operation_id: int) -> list[HistoryItem]:
    items = []
    for operation in CLIENTS.operations.list_operations():
        if operation.card_id != card_id or operation.id == current_operation_id:
            continue
        channel = CLIENTS.operations.get_channel(operation.channel_id)
        items.append(
            HistoryItem(
                amount=operation.amount,
                currency=operation.currency,
                created_at=operation.created_at,
                channel_name=channel.name,
                recipient=operation.recipient,
            )
        )
    return items


def _rule_view(rule) -> RuleView:
    author = CLIENTS.access.get_user(rule.author_id)
    approver_name = None
    if rule.approver_id is not None:
        approver_name = CLIENTS.access.get_user(rule.approver_id).full_name
    return RuleView(
        id=rule.id,
        condition=rule.condition,
        score_weight=rule.score_weight,
        state=rule.state,
        created_at=rule.created_at,
        decided_at=rule.decided_at,
        author_name=author.full_name,
        approver_name=approver_name,
    )


def _channel_by_code(code: str):
    for channel in CLIENTS.operations.list_channels():
        if channel.code == code:
            return channel
    raise NotFoundError(f"Канал {code} не найден")


def _actor(actor_id: int, role: str):
    user = CLIENTS.access.get_user(actor_id)
    if user.status != "действует":
        raise BusinessError("Учётная запись отключена")
    if user.role != role:
        raise BusinessError("Сессия недействительна. Войдите снова")
    return user


def current_user(user_id: int, role: str) -> StaffView:
    return StaffView(**_actor(user_id, role).__dict__)


def _queue_item(incident_id: int) -> IncidentQueueItem:
    for item in incident_queue():
        if item.id == incident_id:
            return item
    raise NotFoundError(f"Инцидент {incident_id} не найден")


def receive_operation(
    card_id: int,
    channel_code: str,
    country_code: str,
    amount: str,
    currency: str,
    recipient: str,
    limit_checked: bool,
    category_code: str | None = None,
    auth_mode: str | None = None,
    auth_result: str | None = None,
    device_summary: str | None = None,
    merchant_summary: str | None = None,
    external_verdict: str | None = None,
) -> OperationCard:
    card = CLIENTS.cards.get_card(card_id)
    operation = CLIENTS.operations.register_operation(
        card_id=card_id,
        channel_code=channel_code,
        country_code=country_code,
        category_code=category_code,
        amount=amount,
        currency=currency,
        recipient=recipient,
        limit_checked=limit_checked,
        auth_mode=auth_mode,
        auth_result=auth_result,
        device_summary=device_summary,
        merchant_summary=merchant_summary,
        external_verdict=external_verdict,
    )
    assessment = CLIENTS.risk.assess(
        subject_type="операция",
        subject_id=operation.id,
        amount=operation.amount,
        currency=operation.currency,
        country_code=country_code,
        category_code=category_code,
        card_status=card.status,
        channel_code=channel_code,
        created_at=operation.created_at,
        limit_checked=limit_checked,
        auth_mode=auth_mode,
        device_summary=device_summary,
        merchant_summary=merchant_summary,
        external_verdict=external_verdict,
    )
    if assessment.recommendation in STOPPED:
        CLIENTS.incidents.open_incident(assessment.id, assessment.created_at)
    return get_operation_card(operation.id)


def release_suspension(current, incident_id: int, comment: str) -> IncidentQueueItem:
    actor = _actor(current.id, current.role)
    incident = CLIENTS.incidents.get_incident(incident_id)
    facts = _incident_facts(incident)
    threshold = CLIENTS.risk.current_threshold()
    CLIENTS.incidents.release(
        incident_id=incident_id,
        user_id=actor.id,
        actor_role=actor.role,
        comment=comment,
        amount=facts["amount"],
        amount_currency=facts["currency"],
        threshold_amount=threshold.amount,
        threshold_currency=threshold.currency,
    )
    CLIENTS.access.add_audit(actor.id, "снял приостановку", "инцидент", incident_id)
    return _queue_item(incident_id)


def review_incident(current, incident_id: int, outcome: str, comment: str) -> IncidentQueueItem:
    actor = _actor(current.id, current.role)
    CLIENTS.incidents.review(incident_id, actor.id, actor.role, outcome, comment)
    CLIENTS.access.add_audit(actor.id, "зафиксировал решение", "инцидент", incident_id)
    return _queue_item(incident_id)


def block_card(current, incident_id: int) -> ActionResult:
    actor = _actor(current.id, current.role)
    if actor.role != "аналитик":
        raise BusinessError("Блокировку карточки выполняет аналитик")
    decision = CLIENTS.incidents.latest_decision(incident_id)
    if decision is None or decision.outcome != "подтверждённое мошенничество":
        raise BusinessError("Блокировка возможна только после подтверждённого мошенничества")
    incident = CLIENTS.incidents.get_incident(incident_id)
    card = _incident_facts(incident)["card"]
    CLIENTS.cards.block_card(card.id, incident.id, decision.id, actor.id, decision.comment)
    CLIENTS.access.add_audit(actor.id, "заблокировал карточку", "карточка", card.id)
    return ActionResult(message="Карточка заблокирована")


def draft_rule(current, condition: str, score_weight: int, incident_ids: list[int], min_amount: str | None = None, amount_currency: str | None = None, country_not: str | None = None, category_code: str | None = None) -> RuleView:
    actor = _actor(current.id, current.role)
    CLIENTS.incidents.require_confirmed(incident_ids)
    rule = CLIENTS.risk.draft_rule(
        actor.role,
        actor.id,
        condition,
        score_weight,
        incident_ids,
        min_amount,
        amount_currency,
        country_not,
        category_code,
    )
    CLIENTS.access.add_audit(actor.id, "создал проект правила", "правило", rule.id)
    return _rule_view(rule)


def decide_rule(current, rule_id: int, approved: bool) -> RuleView:
    actor = _actor(current.id, current.role)
    rule = CLIENTS.risk.decide_rule(rule_id, actor.id, actor.role, approved)
    CLIENTS.access.add_audit(actor.id, "утвердил правило" if approved else "отклонил правило", "правило", rule.id)
    return _rule_view(rule)


def list_score_models() -> list[ScoreModelView]:
    views = []
    for item in CLIENTS.risk.list_score_models():
        author = CLIENTS.access.get_user(item["author_id"])
        views.append(
            ScoreModelView(
                id=item["id"],
                algorithm=item["algorithm"],
                state=item["state"],
                sample_count=item["sample_count"],
                created_at=item["created_at"],
                author_name=author.full_name,
            )
        )
    return views


def train_model(current, algorithm: str) -> ScoreModelView:
    actor = _actor(current.id, current.role)
    if actor.role != "аналитик":
        raise BusinessError("Проект модели готовит аналитик")
    samples = []
    for incident in CLIENTS.incidents.list_incidents():
        if incident.status == "ложное срабатывание":
            label = 0
        elif incident.status == "подтверждённое мошенничество":
            label = 1
        else:
            continue
        assessment = CLIENTS.risk.get_assessment(incident.assessment_id)
        if not assessment.features_json:
            continue
        features = json.loads(assessment.features_json)
        features["fraud"] = label
        samples.append(features)
    created = CLIENTS.risk.train_model(actor.role, actor.id, algorithm, samples)
    CLIENTS.access.add_audit(actor.id, "создал проект модели", "модель", created["id"])
    return next(item for item in list_score_models() if item.id == created["id"])


def activate_model(current, model_id: int) -> ScoreModelView:
    actor = _actor(current.id, current.role)
    CLIENTS.risk.activate_model(actor.role, model_id)
    CLIENTS.access.add_audit(actor.id, "включил модель", "модель", model_id)
    return next(item for item in list_score_models() if item.id == model_id)


def use_rules(current) -> ActionResult:
    actor = _actor(current.id, current.role)
    CLIENTS.risk.use_rules(actor.role)
    CLIENTS.access.add_audit(actor.id, "оставил правила", "модель", 0)
    return ActionResult(message="Показатель снова считают правила")


def set_threshold(current, amount: str, currency: str) -> ActionResult:
    actor = _actor(current.id, current.role)
    CLIENTS.risk.set_threshold(actor.id, actor.role, amount, currency)
    CLIENTS.access.add_audit(actor.id, "изменил порог", "порог", actor.id)
    return ActionResult(message="Порог обновлён")


def create_staff(current, login: str, password: str, role: str, full_name: str) -> StaffView:
    actor = _actor(current.id, current.role)
    user = CLIENTS.access.create_user(actor.id, login, password, role, full_name)
    return StaffView(**user.__dict__)


def update_staff(current, user_id: int, role: str, full_name: str) -> StaffView:
    actor = _actor(current.id, current.role)
    user = CLIENTS.access.update_user(actor.id, user_id, role, full_name)
    return StaffView(**user.__dict__)


def disable_staff(current, user_id: int) -> StaffView:
    actor = _actor(current.id, current.role)
    user = CLIENTS.access.disable_user(actor.id, user_id)
    return StaffView(**user.__dict__)


def add_dictionary(current, kind: str, code: str, name: str) -> ActionResult:
    actor = _actor(current.id, current.role)
    item = CLIENTS.operations.add_dictionary(actor.role, kind, code, name)
    return ActionResult(message=f"Добавлено значение {item.code}")


def remove_dictionary(current, kind: str, item_id: int) -> ActionResult:
    actor = _actor(current.id, current.role)
    item = CLIENTS.operations.remove_dictionary(actor.role, kind, item_id)
    return ActionResult(message=f"Удалено значение {item.code}")


def login(user_login: str, password: str) -> StaffView:
    user = CLIENTS.access.authenticate(user_login, password)
    return StaffView(**user.__dict__)


def dictionaries() -> Dictionaries:
    def view(item) -> DictionaryView:
        return DictionaryView(id=item.id, code=item.code, name=item.name)

    return Dictionaries(
        channels=[view(item) for item in CLIENTS.operations.list_channels()],
        countries=[view(item) for item in CLIENTS.operations.list_countries()],
        categories=[view(item) for item in CLIENTS.operations.list_categories()],
    )


def monitored_cards() -> list[MonitoredCard]:
    cards = []
    for card in CLIENTS.cards.list_cards():
        holder = CLIENTS.cards.get_holder(card.holder_id)
        cards.append(
            MonitoredCard(
                id=card.id,
                masked_pan=card.masked_pan,
                status=card.status,
                payment_system=card.payment_system,
                holder_name=holder.full_name,
                card_type=card.card_type,
            )
        )
    return cards


def operator_threshold() -> ThresholdView:
    current = CLIENTS.risk.current_threshold()
    return ThresholdView(amount=current.amount, currency=current.currency)


def list_staff() -> list[StaffView]:
    return [StaffView(**user.__dict__) for user in CLIENTS.access.list_users()]


def audit_log(user_id: int | None = None) -> list[AuditView]:
    views = []
    for record in CLIENTS.access.list_audit(user_id):
        user = CLIENTS.access.get_user(record.user_id)
        views.append(
            AuditView(
                id=record.id,
                action=record.action,
                object_type=record.object_type,
                object_id=record.object_id,
                created_at=record.created_at,
                user_name=user.full_name,
            )
        )
    return views

