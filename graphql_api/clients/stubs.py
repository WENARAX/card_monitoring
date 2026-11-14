"""Заглушки клиентов. Вызывают отдельно запущенный сервис по HTTP, не по gRPC и не через его базу."""

from services.access.models import AuditRecord, User
from services.cards.models import Block, Card, Client, Holder
from services.incidents.models import Decision, Incident
from services.operations.models import AuthRequest, DictionaryItem, Operation
from services.risk.models import Assessment, Rule, RuleHit, Threshold
from shared.rpc import call
from shared.runtime import service_url


def _one(service: str, method: str, model, **kwargs):
    data = call(service_url(service), method, kwargs)
    if data is None:
        return None
    return model(**data)


def _many(service: str, method: str, model, **kwargs):
    data = call(service_url(service), method, kwargs)
    return [model(**item) for item in data]


class StubCardsClient:
    def list_clients(self):
        return _many("cards", "list_clients", Client)

    def get_client(self, client_id: int):
        return _one("cards", "get_client", Client, client_id=client_id)

    def list_holders(self, client_id: int | None = None):
        return _many("cards", "list_holders", Holder, client_id=client_id)

    def get_holder(self, holder_id: int):
        return _one("cards", "get_holder", Holder, holder_id=holder_id)

    def list_cards(self, holder_id: int | None = None):
        return _many("cards", "list_cards", Card, holder_id=holder_id)

    def get_card(self, card_id: int):
        return _one("cards", "get_card", Card, card_id=card_id)

    def list_blocks(self, card_id: int):
        return _many("cards", "list_blocks", Block, card_id=card_id)

    def block_card(self, card_id: int, incident_id: int, decision_id: int, user_id: int, reason: str):
        return _one(
            "cards",
            "block_card",
            Block,
            card_id=card_id,
            incident_id=incident_id,
            decision_id=decision_id,
            user_id=user_id,
            reason=reason,
        )


class StubOperationsClient:
    def list_channels(self):
        return _many("operations", "list_channels", DictionaryItem)

    def get_channel(self, item_id: int):
        return _one("operations", "get_channel", DictionaryItem, item_id=item_id)

    def list_countries(self):
        return _many("operations", "list_countries", DictionaryItem)

    def get_country(self, item_id: int):
        return _one("operations", "get_country", DictionaryItem, item_id=item_id)

    def list_categories(self):
        return _many("operations", "list_categories", DictionaryItem)

    def get_category(self, item_id: int):
        return _one("operations", "get_category", DictionaryItem, item_id=item_id)

    def list_auth_requests(self):
        return _many("operations", "list_auth_requests", AuthRequest)

    def get_auth_request(self, request_id: int):
        return _one("operations", "get_auth_request", AuthRequest, request_id=request_id)

    def find_operation_by_auth_request(self, request_id: int):
        return _one("operations", "find_operation_by_auth_request", Operation, request_id=request_id)

    def list_operations(self):
        return _many("operations", "list_operations", Operation)

    def get_operation(self, operation_id: int):
        return _one("operations", "get_operation", Operation, operation_id=operation_id)

    def register_operation(self, **kwargs):
        return _one("operations", "register_operation", Operation, **kwargs)

    def add_dictionary(self, actor_role: str, kind: str, code: str, name: str):
        return _one(
            "operations",
            "add_dictionary",
            DictionaryItem,
            actor_role=actor_role,
            kind=kind,
            code=code,
            name=name,
        )

    def remove_dictionary(self, actor_role: str, kind: str, item_id: int):
        return _one(
            "operations",
            "remove_dictionary",
            DictionaryItem,
            actor_role=actor_role,
            kind=kind,
            item_id=item_id,
        )


class StubRiskClient:
    def list_rules(self, state: str | None = None):
        return _many("risk", "list_rules", Rule, state=state)

    def get_rule(self, rule_id: int):
        return _one("risk", "get_rule", Rule, rule_id=rule_id)

    def list_assessments(self):
        return _many("risk", "list_assessments", Assessment)

    def get_assessment(self, assessment_id: int):
        return _one("risk", "get_assessment", Assessment, assessment_id=assessment_id)

    def find_assessment(self, subject_type: str, subject_id: int):
        return _one("risk", "find_assessment", Assessment, subject_type=subject_type, subject_id=subject_id)

    def list_hits(self, assessment_id: int):
        return _many("risk", "list_hits", RuleHit, assessment_id=assessment_id)

    def current_threshold(self):
        return _one("risk", "current_threshold", Threshold)

    def assess(self, **kwargs):
        return _one("risk", "assess", Assessment, **kwargs)

    def draft_rule(self, actor_role, author_id, condition, score_weight, incident_ids, min_amount=None, amount_currency=None, country_not=None, category_code=None):
        return _one(
            "risk",
            "draft_rule",
            Rule,
            actor_role=actor_role,
            author_id=author_id,
            condition=condition,
            score_weight=score_weight,
            incident_ids=incident_ids,
            min_amount=min_amount,
            amount_currency=amount_currency,
            country_not=country_not,
            category_code=category_code,
        )

    def decide_rule(self, rule_id: int, actor_id: int, actor_role: str, approved: bool):
        return _one(
            "risk",
            "decide_rule",
            Rule,
            rule_id=rule_id,
            actor_id=actor_id,
            actor_role=actor_role,
            approved=approved,
        )

    def set_threshold(self, actor_id: int, actor_role: str, amount: str, currency: str):
        return _one(
            "risk",
            "set_threshold",
            Threshold,
            actor_id=actor_id,
            actor_role=actor_role,
            amount=amount,
            currency=currency,
        )


class StubIncidentsClient:
    def list_incidents(self):
        return _many("incidents", "list_incidents", Incident)

    def get_incident(self, incident_id: int):
        return _one("incidents", "get_incident", Incident, incident_id=incident_id)

    def list_decisions(self, incident_id: int):
        return _many("incidents", "list_decisions", Decision, incident_id=incident_id)

    def get_decision(self, decision_id: int):
        return _one("incidents", "get_decision", Decision, decision_id=decision_id)

    def find_by_assessment(self, assessment_id: int):
        return _one("incidents", "find_by_assessment", Incident, assessment_id=assessment_id)

    def open_incident(self, assessment_id: int, detected_at: str):
        return _one(
            "incidents",
            "open_incident",
            Incident,
            assessment_id=assessment_id,
            detected_at=detected_at,
        )

    def require_confirmed(self, incident_ids: list[int]):
        return call(service_url("incidents"), "require_confirmed", {"incident_ids": incident_ids})

    def release(self, **kwargs):
        return _one("incidents", "release", Decision, **kwargs)

    def review(self, incident_id: int, user_id: int, actor_role: str, outcome: str, comment: str):
        return _one(
            "incidents",
            "review",
            Decision,
            incident_id=incident_id,
            user_id=user_id,
            actor_role=actor_role,
            outcome=outcome,
            comment=comment,
        )

    def latest_decision(self, incident_id: int):
        return _one("incidents", "latest_decision", Decision, incident_id=incident_id)


class StubAccessClient:
    def list_users(self):
        return _many("access", "list_users", User)

    def authenticate(self, login: str, password: str):
        return _one("access", "authenticate", User, login=login, password=password)

    def get_user(self, user_id: int):
        return _one("access", "get_user", User, user_id=user_id)

    def list_audit(self, user_id: int | None = None):
        return _many("access", "list_audit", AuditRecord, user_id=user_id)

    def create_user(self, actor_id: int, login: str, password: str, role: str, full_name: str):
        return _one(
            "access",
            "create_user",
            User,
            actor_id=actor_id,
            login=login,
            password=password,
            role=role,
            full_name=full_name,
        )

    def update_user(self, actor_id: int, user_id: int, role: str, full_name: str):
        return _one(
            "access",
            "update_user",
            User,
            actor_id=actor_id,
            user_id=user_id,
            role=role,
            full_name=full_name,
        )

    def disable_user(self, actor_id: int, user_id: int):
        return _one("access", "disable_user", User, actor_id=actor_id, user_id=user_id)

    def add_audit(self, user_id: int, action: str, object_type: str, object_id: int):
        return _one(
            "access",
            "add_audit",
            AuditRecord,
            user_id=user_id,
            action=action,
            object_type=object_type,
            object_id=object_id,
        )


class Clients:
    def __init__(self) -> None:
        self.cards = StubCardsClient()
        self.operations = StubOperationsClient()
        self.risk = StubRiskClient()
        self.incidents = StubIncidentsClient()
        self.access = StubAccessClient()


def build_clients() -> Clients:
    return Clients()
