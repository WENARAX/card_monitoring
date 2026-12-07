"""Вызовы между сервисами. Шлюз в этой цепочке не участвует."""

import os

import grpc

from grpc_gen import mapping as m
from grpc_gen import monitoring_pb2 as pb
from grpc_gen import monitoring_pb2_grpc as rpc
from shared.call_context import staff_token
from shared.errors import BusinessError, NotFoundError
from shared.rpc import invoke
from shared.runtime import service_address

_CHANNELS: dict[str, grpc.Channel] = {}


class _Auth(grpc.UnaryUnaryClientInterceptor):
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
        _CHANNELS[address] = grpc.intercept_channel(grpc.insecure_channel(address), _Auth())
    return _CHANNELS[address]


def _call(method, request):
    # Добавлено: вызов сервиса сервисом идёт через invoke (таймаут и повтор).
    # Статусы gRPC снова становятся NotFoundError и BusinessError.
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


class CardsClient:
    def __init__(self) -> None:
        self._stub = None

    @property
    def stub(self):
        if self._stub is None:
            self._stub = rpc.CardsServiceStub(_channel("cards"))
        return self._stub

    def get_card(self, card_id: int):
        return m.card_dc(_call(self.stub.GetCard, pb.IdRequest(id=card_id)))


class OperationsClient:
    def __init__(self) -> None:
        self._stub = None

    @property
    def stub(self):
        if self._stub is None:
            self._stub = rpc.OperationsServiceStub(_channel("operations"))
        return self._stub

    def get_operation(self, operation_id: int):
        return m.operation_dc(_call(self.stub.GetOperation, pb.IdRequest(id=operation_id)))

    def get_auth_request(self, request_id: int):
        return m.auth_dc(_call(self.stub.GetAuthRequest, pb.IdRequest(id=request_id)))


class RiskClient:
    def __init__(self) -> None:
        self._stub = None

    @property
    def stub(self):
        if self._stub is None:
            self._stub = rpc.RiskServiceStub(_channel("risk"))
        return self._stub

    def get_assessment(self, assessment_id: int):
        return m.assessment_dc(_call(self.stub.GetAssessment, pb.IdRequest(id=assessment_id)))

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


class IncidentsClient:
    def __init__(self) -> None:
        self._stub = None

    @property
    def stub(self):
        if self._stub is None:
            self._stub = rpc.IncidentsServiceStub(_channel("incidents"))
        return self._stub

    def get_incident(self, incident_id: int):
        return m.incident_dc(_call(self.stub.GetIncident, pb.IdRequest(id=incident_id)))

    def list_incidents(self):
        return [m.incident_dc(item) for item in _call(self.stub.ListIncidents, pb.Void()).items]

    def find_by_assessment(self, assessment_id: int):
        reply = _call(self.stub.FindByAssessment, pb.IdRequest(id=assessment_id))
        if not reply.found:
            return None
        return m.incident_dc(reply.item)

    def latest_decision(self, incident_id: int):
        reply = _call(self.stub.LatestDecision, pb.IdRequest(id=incident_id))
        if not reply.found:
            return None
        return m.decision_dc(reply.item)

    def require_confirmed(self, incident_ids: list[int]) -> list[int]:
        reply = _call(self.stub.RequireConfirmed, pb.IdList(ids=list(incident_ids)))
        return list(reply.ids)


class AccessClient:
    def __init__(self) -> None:
        self._stub = None

    @property
    def stub(self):
        if self._stub is None:
            self._stub = rpc.AccessServiceStub(_channel("access"))
        return self._stub

    def get_user(self, user_id: int):
        return m.user_dc(_call(self.stub.GetUser, pb.IdRequest(id=user_id)))

    def resolve_session(self, token: str):
        return m.user_dc(_call(self.stub.ResolveSession, pb.TokenRequest(token=token)))

    def add_audit(self, user_id: int, action: str, object_type: str, object_id: int):
        return m.audit_dc(
            _call(
                self.stub.AddAudit,
                pb.AddAuditRequest(user_id=user_id, action=action, object_type=object_type, object_id=object_id),
            )
        )


cards = CardsClient()
operations = OperationsClient()
risk = RiskClient()
incidents = IncidentsClient()
access = AccessClient()
