"""Преобразование сообщений protobuf и объектов сервисов."""

from grpc_gen import monitoring_pb2 as pb
from services.access.models import AuditRecord, User
from services.cards.models import Block, Card, Client, Holder
from services.incidents.models import Decision, Incident
from services.operations.models import AuthRequest, DictionaryItem, Operation
from services.risk.models import Assessment, Rule, RuleHit, Threshold


def _opt_str(message, name: str):
    return getattr(message, name) if message.HasField(name) else None


def _opt_int(message, name: str):
    return getattr(message, name) if message.HasField(name) else None


def _set_opt_str(message, name: str, value: str | None) -> None:
    if value is not None:
        setattr(message, name, value)


def _set_opt_int(message, name: str, value: int | None) -> None:
    if value is not None:
        setattr(message, name, value)


def client_pb(item: Client) -> pb.Client:
    return pb.Client(id=item.id, name=item.name)


def client_dc(message) -> Client:
    return Client(id=message.id, name=message.name)


def holder_pb(item: Holder) -> pb.Holder:
    return pb.Holder(id=item.id, client_id=item.client_id, full_name=item.full_name)


def holder_dc(message) -> Holder:
    return Holder(id=message.id, client_id=message.client_id, full_name=message.full_name)


def card_pb(item: Card) -> pb.Card:
    return pb.Card(
        id=item.id,
        client_id=item.client_id,
        holder_id=item.holder_id,
        masked_pan=item.masked_pan,
        expiry=item.expiry,
        card_type=item.card_type,
        payment_system=item.payment_system,
        status=item.status,
    )


def card_dc(message) -> Card:
    return Card(
        id=message.id,
        client_id=message.client_id,
        holder_id=message.holder_id,
        masked_pan=message.masked_pan,
        expiry=message.expiry,
        card_type=message.card_type,
        payment_system=message.payment_system,
        status=message.status,
    )


def block_pb(item: Block) -> pb.Block:
    return pb.Block(
        id=item.id,
        card_id=item.card_id,
        incident_id=item.incident_id,
        decision_id=item.decision_id,
        user_id=item.user_id,
        reason=item.reason,
        blocked_at=item.blocked_at,
    )


def block_dc(message) -> Block:
    return Block(
        id=message.id,
        card_id=message.card_id,
        incident_id=message.incident_id,
        decision_id=message.decision_id,
        user_id=message.user_id,
        reason=message.reason,
        blocked_at=message.blocked_at,
    )


def dictionary_pb(item: DictionaryItem) -> pb.DictionaryItem:
    return pb.DictionaryItem(id=item.id, code=item.code, name=item.name)


def dictionary_dc(message) -> DictionaryItem:
    return DictionaryItem(id=message.id, code=message.code, name=message.name)


def auth_pb(item: AuthRequest) -> pb.AuthRequest:
    message = pb.AuthRequest(
        id=item.id,
        card_id=item.card_id,
        amount=item.amount,
        currency=item.currency,
        mode=item.mode,
        result=item.result,
        device_summary=item.device_summary,
        merchant_summary=item.merchant_summary,
        created_at=item.created_at,
    )
    _set_opt_str(message, "external_verdict", item.external_verdict)
    return message


def auth_dc(message) -> AuthRequest:
    return AuthRequest(
        id=message.id,
        card_id=message.card_id,
        amount=message.amount,
        currency=message.currency,
        mode=message.mode,
        result=message.result,
        device_summary=message.device_summary,
        merchant_summary=message.merchant_summary,
        external_verdict=_opt_str(message, "external_verdict"),
        created_at=message.created_at,
    )


def operation_pb(item: Operation) -> pb.Operation:
    message = pb.Operation(
        id=item.id,
        card_id=item.card_id,
        channel_id=item.channel_id,
        country_id=item.country_id,
        amount=item.amount,
        currency=item.currency,
        recipient=item.recipient,
        limit_checked=item.limit_checked,
        created_at=item.created_at,
    )
    _set_opt_int(message, "auth_request_id", item.auth_request_id)
    _set_opt_int(message, "category_id", item.category_id)
    return message


def operation_dc(message) -> Operation:
    return Operation(
        id=message.id,
        card_id=message.card_id,
        auth_request_id=_opt_int(message, "auth_request_id"),
        channel_id=message.channel_id,
        country_id=message.country_id,
        category_id=_opt_int(message, "category_id"),
        amount=message.amount,
        currency=message.currency,
        recipient=message.recipient,
        limit_checked=message.limit_checked,
        created_at=message.created_at,
    )


def rule_pb(item: Rule) -> pb.Rule:
    message = pb.Rule(
        id=item.id,
        condition=item.condition,
        score_weight=item.score_weight,
        state=item.state,
        author_id=item.author_id,
        created_at=item.created_at,
    )
    _set_opt_int(message, "approver_id", item.approver_id)
    _set_opt_str(message, "decided_at", item.decided_at)
    _set_opt_str(message, "min_amount", item.min_amount)
    _set_opt_str(message, "amount_currency", item.amount_currency)
    _set_opt_str(message, "country_not", item.country_not)
    _set_opt_str(message, "category_code", item.category_code)
    return message


def rule_dc(message) -> Rule:
    return Rule(
        id=message.id,
        condition=message.condition,
        score_weight=message.score_weight,
        state=message.state,
        author_id=message.author_id,
        approver_id=_opt_int(message, "approver_id"),
        created_at=message.created_at,
        decided_at=_opt_str(message, "decided_at"),
        min_amount=_opt_str(message, "min_amount"),
        amount_currency=_opt_str(message, "amount_currency"),
        country_not=_opt_str(message, "country_not"),
        category_code=_opt_str(message, "category_code"),
    )


def assessment_pb(item: Assessment) -> pb.Assessment:
    message = pb.Assessment(
        id=item.id,
        subject_type=item.subject_type,
        subject_id=item.subject_id,
        score=item.score,
        recommendation=item.recommendation,
        created_at=item.created_at,
        score_source=item.score_source,
        features_json=item.features_json or "",
    )
    _set_opt_int(message, "model_id", item.model_id)
    return message


def assessment_dc(message) -> Assessment:
    return Assessment(
        id=message.id,
        subject_type=message.subject_type,
        subject_id=message.subject_id,
        score=message.score,
        recommendation=message.recommendation,
        created_at=message.created_at,
        score_source=message.score_source or "правила",
        model_id=_opt_int(message, "model_id"),
        features_json=message.features_json,
    )


def hit_pb(item: RuleHit) -> pb.RuleHit:
    return pb.RuleHit(id=item.id, rule_id=item.rule_id, assessment_id=item.assessment_id, weight=item.weight)


def hit_dc(message) -> RuleHit:
    return RuleHit(id=message.id, rule_id=message.rule_id, assessment_id=message.assessment_id, weight=message.weight)


def threshold_pb(item: Threshold) -> pb.Threshold:
    return pb.Threshold(id=item.id, amount=item.amount, currency=item.currency, user_id=item.user_id, set_at=item.set_at)


def threshold_dc(message) -> Threshold:
    return Threshold(id=message.id, amount=message.amount, currency=message.currency, user_id=message.user_id, set_at=message.set_at)


def incident_pb(item: Incident) -> pb.Incident:
    return pb.Incident(id=item.id, assessment_id=item.assessment_id, status=item.status, detected_at=item.detected_at)


def incident_dc(message) -> Incident:
    return Incident(id=message.id, assessment_id=message.assessment_id, status=message.status, detected_at=message.detected_at)


def decision_pb(item: Decision) -> pb.Decision:
    return pb.Decision(
        id=item.id,
        incident_id=item.incident_id,
        user_id=item.user_id,
        outcome=item.outcome,
        comment=item.comment,
        created_at=item.created_at,
    )


def decision_dc(message) -> Decision:
    return Decision(
        id=message.id,
        incident_id=message.incident_id,
        user_id=message.user_id,
        outcome=message.outcome,
        comment=message.comment,
        created_at=message.created_at,
    )


def user_pb(item: User) -> pb.User:
    return pb.User(id=item.id, login=item.login, role=item.role, status=item.status, full_name=item.full_name)


def user_dc(message) -> User:
    return User(id=message.id, login=message.login, role=message.role, status=message.status, full_name=message.full_name)


def audit_pb(item: AuditRecord) -> pb.AuditRecord:
    return pb.AuditRecord(
        id=item.id,
        user_id=item.user_id,
        action=item.action,
        object_type=item.object_type,
        object_id=item.object_id,
        created_at=item.created_at,
    )


def audit_dc(message) -> AuditRecord:
    return AuditRecord(
        id=message.id,
        user_id=message.user_id,
        action=message.action,
        object_type=message.object_type,
        object_id=message.object_id,
        created_at=message.created_at,
    )
