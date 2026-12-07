"""gRPC-клиенты внутренних сервисов."""

import os
from dataclasses import dataclass

import grpc

from grpc_gen import mapping as m
from grpc_gen import monitoring_pb2 as pb
from grpc_gen import monitoring_pb2_grpc as rpc
from shared.call_context import staff_token
from shared.errors import BusinessError, NotFoundError
from shared.rpc import invoke
from shared.runtime import service_address

_CHANNELS = {}


class _ClientAuth(grpc.UnaryUnaryClientInterceptor):
    def intercept_unary_unary(self, continuation, client_call_details, request):
        metadata = list(client_call_details.metadata or [])
        metadata.append(("x-service-token", os.environ.get("GRPC_SERVICE_TOKEN", "").strip()))
        staff = staff_token.get()
        if staff:
            metadata.append(("authorization", f"Bearer {staff}"))
        return continuation(client_call_details._replace(metadata=metadata), request)


def _channel(name: str):
    address = service_address(name)
    if address not in _CHANNELS:
        _CHANNELS[address] = grpc.intercept_channel(grpc.insecure_channel(address), _ClientAuth())
    return _CHANNELS[address]


def _call(method, request):
    try:
        return invoke(method, request)
    except grpc.RpcError as exc:
        details = exc.details() or "ошибка вызова сервиса"
        if exc.code() == grpc.StatusCode.NOT_FOUND:
            raise NotFoundError(details) from None
        if exc.code() in (
            grpc.StatusCode.FAILED_PRECONDITION,
            grpc.StatusCode.UNAUTHENTICATED,
            grpc.StatusCode.PERMISSION_DENIED,
        ):
            raise BusinessError(details) from None
        raise BusinessError("Сервис недоступен") from None


def _opt(request, name: str, value):
    if value is not None:
        setattr(request, name, value)
    return request


class GrpcCardsClient:
    def __init__(self) -> None:
        self.stub = rpc.CardsServiceStub(_channel("cards"))

    def list_clients(self):
        return [m.client_dc(item) for item in _call(self.stub.ListClients, pb.Void()).items]

    def get_client(self, client_id: int):
        return m.client_dc(_call(self.stub.GetClient, pb.IdRequest(id=client_id)))

    def list_holders(self, client_id: int | None = None):
        request = pb.OptionalIdRequest()
        _opt(request, "id", client_id)
        return [m.holder_dc(item) for item in _call(self.stub.ListHolders, request).items]

    def get_holder(self, holder_id: int):
        return m.holder_dc(_call(self.stub.GetHolder, pb.IdRequest(id=holder_id)))

    def list_cards(self, holder_id: int | None = None):
        request = pb.OptionalIdRequest()
        _opt(request, "id", holder_id)
        return [m.card_dc(item) for item in _call(self.stub.ListCards, request).items]

    def get_card(self, card_id: int):
        return m.card_dc(_call(self.stub.GetCard, pb.IdRequest(id=card_id)))

    def list_blocks(self, card_id: int):
        return [m.block_dc(item) for item in _call(self.stub.ListBlocks, pb.IdRequest(id=card_id)).items]

    def block_card(self, card_id: int, incident_id: int, decision_id: int, user_id: int, reason: str):
        return m.block_dc(
            _call(
                self.stub.BlockCard,
                pb.BlockCardRequest(
                    card_id=card_id,
                    incident_id=incident_id,
                    decision_id=decision_id,
                    user_id=user_id,
                    reason=reason,
                ),
            )
        )


class GrpcOperationsClient:
    def __init__(self) -> None:
        self.stub = rpc.OperationsServiceStub(_channel("operations"))

    def list_channels(self):
        return [m.dictionary_dc(item) for item in _call(self.stub.ListChannels, pb.Void()).items]

    def get_channel(self, item_id: int):
        return m.dictionary_dc(_call(self.stub.GetChannel, pb.IdRequest(id=item_id)))

    def list_countries(self):
        return [m.dictionary_dc(item) for item in _call(self.stub.ListCountries, pb.Void()).items]

    def get_country(self, item_id: int):
        return m.dictionary_dc(_call(self.stub.GetCountry, pb.IdRequest(id=item_id)))

    def list_categories(self):
        return [m.dictionary_dc(item) for item in _call(self.stub.ListCategories, pb.Void()).items]

    def get_category(self, item_id: int):
        return m.dictionary_dc(_call(self.stub.GetCategory, pb.IdRequest(id=item_id)))

    def list_auth_requests(self):
        return [m.auth_dc(item) for item in _call(self.stub.ListAuthRequests, pb.Void()).items]

    def get_auth_request(self, request_id: int):
        return m.auth_dc(_call(self.stub.GetAuthRequest, pb.IdRequest(id=request_id)))

    def find_operation_by_auth_request(self, request_id: int):
        reply = _call(self.stub.FindOperationByAuthRequest, pb.IdRequest(id=request_id))
        if not reply.found:
            return None
        return m.operation_dc(reply.item)

    def list_operations(self):
        return [m.operation_dc(item) for item in _call(self.stub.ListOperations, pb.Void()).items]

    def get_operation(self, operation_id: int):
        return m.operation_dc(_call(self.stub.GetOperation, pb.IdRequest(id=operation_id)))

    def register_operation(self, **kwargs):
        request = pb.RegisterOperationRequest(
            card_id=kwargs["card_id"],
            channel_code=kwargs["channel_code"],
            country_code=kwargs["country_code"],
            amount=kwargs["amount"],
            currency=kwargs["currency"],
            recipient=kwargs["recipient"],
            limit_checked=kwargs["limit_checked"],
        )
        for name in ("category_code", "auth_mode", "auth_result", "device_summary", "merchant_summary", "external_verdict"):
            _opt(request, name, kwargs.get(name))
        return m.operation_dc(_call(self.stub.RegisterOperation, request))

    def add_dictionary(self, actor_role: str, kind: str, code: str, name: str):
        return m.dictionary_dc(
            _call(
                self.stub.AddDictionary,
                pb.DictionaryChangeRequest(actor_role=actor_role, kind=kind, code=code, name=name),
            )
        )

    def remove_dictionary(self, actor_role: str, kind: str, item_id: int):
        return m.dictionary_dc(
            _call(
                self.stub.RemoveDictionary,
                pb.DictionaryChangeRequest(actor_role=actor_role, kind=kind, item_id=item_id),
            )
        )


class GrpcRiskClient:
    def __init__(self) -> None:
        self.stub = rpc.RiskServiceStub(_channel("risk"))

    def list_rules(self, state: str | None = None):
        request = pb.ListRulesRequest()
        _opt(request, "state", state)
        return [m.rule_dc(item) for item in _call(self.stub.ListRules, request).items]

    def get_rule(self, rule_id: int):
        return m.rule_dc(_call(self.stub.GetRule, pb.IdRequest(id=rule_id)))

    def list_assessments(self):
        return [m.assessment_dc(item) for item in _call(self.stub.ListAssessments, pb.Void()).items]

    def get_assessment(self, assessment_id: int):
        return m.assessment_dc(_call(self.stub.GetAssessment, pb.IdRequest(id=assessment_id)))

    def find_assessment(self, subject_type: str, subject_id: int):
        reply = _call(self.stub.FindAssessment, pb.FindAssessmentRequest(subject_type=subject_type, subject_id=subject_id))
        if not reply.found:
            return None
        return m.assessment_dc(reply.item)

    def list_hits(self, assessment_id: int):
        return [m.hit_dc(item) for item in _call(self.stub.ListHits, pb.IdRequest(id=assessment_id)).items]

    def current_threshold(self):
        return m.threshold_dc(_call(self.stub.CurrentThreshold, pb.Void()))

    def assess(self, **kwargs):
        request = pb.AssessRequest(
            subject_type=kwargs["subject_type"],
            subject_id=kwargs["subject_id"],
            amount=kwargs["amount"],
            currency=kwargs["currency"],
            card_status=kwargs.get("card_status") or "действует",
            limit_checked=bool(kwargs.get("limit_checked", False)),
        )
        for name in (
            "country_code",
            "category_code",
            "channel_code",
            "created_at",
            "auth_mode",
            "auth_result",
            "device_summary",
            "merchant_summary",
            "external_verdict",
        ):
            _opt(request, name, kwargs.get(name))
        return m.assessment_dc(_call(self.stub.Assess, request))

    def list_score_models(self):
        reply = _call(self.stub.ListScoreModels, pb.Void())
        return [
            {
                "id": item.id,
                "algorithm": item.algorithm,
                "state": item.state,
                "sample_count": item.sample_count,
                "created_at": item.created_at,
                "author_id": item.author_id,
            }
            for item in reply.items
        ]

    def train_model(self, actor_role: str, author_id: int, algorithm: str, samples: list[dict]):
        request = pb.TrainModelRequest(actor_role=actor_role, author_id=author_id, algorithm=algorithm)
        for sample in samples:
            values = {key: float(value) for key, value in sample.items() if key != "fraud"}
            request.samples.append(pb.TrainSample(values=values, fraud=int(sample["fraud"])))
        reply = _call(self.stub.TrainModel, request)
        return {"id": reply.id, "algorithm": reply.algorithm, "state": reply.state, "sampleCount": reply.sample_count}

    def activate_model(self, actor_role: str, model_id: int):
        reply = _call(self.stub.ActivateModel, pb.ActivateModelRequest(actor_role=actor_role, model_id=model_id))
        return {"id": reply.id, "state": reply.state}

    def use_rules(self, actor_role: str):
        reply = _call(self.stub.UseRules, pb.UseRulesRequest(actor_role=actor_role))
        return {"state": reply.state}

    def draft_rule(self, actor_role, author_id, condition, score_weight, incident_ids, min_amount=None, amount_currency=None, country_not=None, category_code=None):
        request = pb.DraftRuleRequest(
            actor_role=actor_role,
            author_id=author_id,
            condition=condition,
            score_weight=score_weight,
            incident_ids=list(incident_ids),
        )
        _opt(request, "min_amount", min_amount)
        _opt(request, "amount_currency", amount_currency)
        _opt(request, "country_not", country_not)
        _opt(request, "category_code", category_code)
        return m.rule_dc(_call(self.stub.DraftRule, request))

    def decide_rule(self, rule_id: int, actor_id: int, actor_role: str, approved: bool):
        return m.rule_dc(
            _call(
                self.stub.DecideRule,
                pb.DecideRuleRequest(rule_id=rule_id, actor_id=actor_id, actor_role=actor_role, approved=approved),
            )
        )

    def set_threshold(self, actor_id: int, actor_role: str, amount: str, currency: str):
        return m.threshold_dc(
            _call(
                self.stub.SetThreshold,
                pb.SetThresholdRequest(actor_id=actor_id, actor_role=actor_role, amount=amount, currency=currency),
            )
        )


class GrpcIncidentsClient:
    def __init__(self) -> None:
        self.stub = rpc.IncidentsServiceStub(_channel("incidents"))

    def list_incidents(self):
        return [m.incident_dc(item) for item in _call(self.stub.ListIncidents, pb.Void()).items]

    def get_incident(self, incident_id: int):
        return m.incident_dc(_call(self.stub.GetIncident, pb.IdRequest(id=incident_id)))

    def list_decisions(self, incident_id: int):
        return [m.decision_dc(item) for item in _call(self.stub.ListDecisions, pb.IdRequest(id=incident_id)).items]

    def get_decision(self, decision_id: int):
        return m.decision_dc(_call(self.stub.GetDecision, pb.IdRequest(id=decision_id)))

    def find_by_assessment(self, assessment_id: int):
        reply = _call(self.stub.FindByAssessment, pb.IdRequest(id=assessment_id))
        if not reply.found:
            return None
        return m.incident_dc(reply.item)

    def open_incident(self, assessment_id: int, detected_at: str):
        return m.incident_dc(
            _call(self.stub.OpenIncident, pb.OpenIncidentRequest(assessment_id=assessment_id, detected_at=detected_at))
        )

    def require_confirmed(self, incident_ids: list[int]):
        reply = _call(self.stub.RequireConfirmed, pb.IdList(ids=list(incident_ids)))
        return list(reply.ids)

    def release(self, **kwargs):
        return m.decision_dc(_call(self.stub.Release, pb.ReleaseRequest(**kwargs)))

    def review(self, incident_id: int, user_id: int, actor_role: str, outcome: str, comment: str):
        return m.decision_dc(
            _call(
                self.stub.Review,
                pb.ReviewRequest(
                    incident_id=incident_id,
                    user_id=user_id,
                    actor_role=actor_role,
                    outcome=outcome,
                    comment=comment,
                ),
            )
        )

    def latest_decision(self, incident_id: int):
        reply = _call(self.stub.LatestDecision, pb.IdRequest(id=incident_id))
        if not reply.found:
            return None
        return m.decision_dc(reply.item)


@dataclass(frozen=True)
class RemoteUser:
    id: int
    login: str
    role: str
    status: str
    full_name: str


def _remote_user(message) -> RemoteUser:
    return RemoteUser(
        id=message.id,
        login=message.login,
        role=message.role,
        status=message.status,
        full_name=message.full_name,
    )


class GrpcAccessClient:
    def __init__(self) -> None:
        self.stub = rpc.AccessServiceStub(_channel("access"))

    def list_users(self):
        return [m.user_dc(item) for item in _call(self.stub.ListUsers, pb.Void()).items]

    def authenticate(self, login: str, password: str):
        return m.user_dc(_call(self.stub.Authenticate, pb.AuthenticateRequest(login=login, password=password)))

    def get_user(self, user_id: int):
        return m.user_dc(_call(self.stub.GetUser, pb.IdRequest(id=user_id)))

    def list_audit(self, user_id: int | None = None):
        request = pb.AuditQuery()
        _opt(request, "user_id", user_id)
        return [m.audit_dc(item) for item in _call(self.stub.ListAudit, request).items]

    def create_user(self, actor_id: int, login: str, password: str, role: str, full_name: str):
        return m.user_dc(
            _call(
                self.stub.CreateUser,
                pb.CreateUserRequest(actor_id=actor_id, login=login, password=password, role=role, full_name=full_name),
            )
        )

    def update_user(self, actor_id: int, user_id: int, role: str, full_name: str):
        return m.user_dc(
            _call(
                self.stub.UpdateUser,
                pb.UpdateUserRequest(actor_id=actor_id, user_id=user_id, role=role, full_name=full_name),
            )
        )

    def disable_user(self, actor_id: int, user_id: int):
        return m.user_dc(_call(self.stub.DisableUser, pb.DisableUserRequest(actor_id=actor_id, user_id=user_id)))

    def add_audit(self, user_id: int, action: str, object_type: str, object_id: int):
        return m.audit_dc(
            _call(
                self.stub.AddAudit,
                pb.AddAuditRequest(user_id=user_id, action=action, object_type=object_type, object_id=object_id),
            )
        )

    def open_session(self, login: str, password: str) -> tuple[str, RemoteUser]:
        reply = _call(self.stub.OpenSession, pb.OpenSessionRequest(login=login, password=password))
        return reply.token, _remote_user(reply.user)

    def resolve_session(self, token: str) -> RemoteUser:
        return _remote_user(_call(self.stub.ResolveSession, pb.TokenRequest(token=token)))

    def close_session(self, token: str) -> None:
        _call(self.stub.CloseSession, pb.TokenRequest(token=token))


class Clients:
    def __init__(self) -> None:
        self.cards = GrpcCardsClient()
        self.operations = GrpcOperationsClient()
        self.risk = GrpcRiskClient()
        self.incidents = GrpcIncidentsClient()
        self.access = GrpcAccessClient()


def build_clients() -> Clients:
    return Clients()
