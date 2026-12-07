"""Проверка вызывающей стороны внутреннего gRPC. Тело запроса само по себе не доказывает роль."""

import os

import grpc
from shared.call_context import staff_token
from shared.errors import BusinessError

_ACCESS = None
_USER_ID_IS_ACTOR = {
    "/monitoring.v1.IncidentsService/Release",
    "/monitoring.v1.IncidentsService/Review",
    "/monitoring.v1.AccessService/AddAudit",
    "/monitoring.v1.CardsService/BlockCard",
}


def _metadata(context) -> dict[str, str]:
    return {key.lower(): value for key, value in context.invocation_metadata()}


def _equals(left: str, right: str) -> bool:
    import hmac

    if len(left) != len(right):
        return False
    return hmac.compare_digest(left, right)


def _service_token(context) -> None:
    expected = os.environ.get("GRPC_SERVICE_TOKEN", "").strip()
    provided = _metadata(context).get("x-service-token", "").strip()
    if not expected or not provided or not _equals(provided, expected):
        context.abort(grpc.StatusCode.UNAUTHENTICATED, "Вызов сервиса не подтверждён")


def _claims(method: str, request):
    role = getattr(request, "actor_role", "") or None
    if method in _USER_ID_IS_ACTOR:
        return int(getattr(request, "user_id", 0) or 0), role
    actor_id = None
    for name in ("actor_id", "author_id"):
        value = getattr(request, name, None)
        if isinstance(value, int) and value:
            actor_id = value
            break
    if actor_id is None and role is None:
        return None
    return actor_id, role


def _bearer(context) -> str | None:
    header = _metadata(context).get("authorization", "")
    if not header.lower().startswith("bearer "):
        return None
    token = header.split(" ", 1)[1].strip()
    return token or None


def _remote_user(token: str):
    global _ACCESS
    from grpc_gen import monitoring_pb2 as pb
    from grpc_gen import monitoring_pb2_grpc as rpc
    from shared.runtime import service_address

    if _ACCESS is None:
        _ACCESS = grpc.insecure_channel(service_address("access"))
    stub = rpc.AccessServiceStub(_ACCESS)
    metadata = (("x-service-token", os.environ.get("GRPC_SERVICE_TOKEN", "").strip()),)
    from shared.rpc import invoke

    def resolve(request, timeout=5):
        return stub.ResolveSession(request, metadata=metadata, timeout=timeout)

    try:
        return invoke(resolve, pb.TokenRequest(token=token))
    except grpc.RpcError as exc:
        raise BusinessError(exc.details() or "Сессия недействительна. Войдите снова") from None


def _user(service_name: str, token: str):
    if service_name == "access":
        from services.access.sessions import resolve_session

        return resolve_session(token)
    return _remote_user(token)


def authorize(service_name: str, method: str, request, context) -> None:
    _service_token(context)
    claims = _claims(method, request)
    if claims is None:
        return
    actor_id, role = claims
    header = _metadata(context).get("authorization", "")
    if not header.lower().startswith("bearer ") or not header.split(" ", 1)[1].strip():
        context.abort(grpc.StatusCode.UNAUTHENTICATED, "Вызов не подтверждён сессией сотрудника")
    token = header.split(" ", 1)[1].strip()
    try:
        user = _user(service_name, token)
    except BusinessError as exc:
        context.abort(grpc.StatusCode.UNAUTHENTICATED, str(exc))
    if actor_id is not None and actor_id != user.id:
        context.abort(grpc.StatusCode.PERMISSION_DENIED, "Идентификатор исполнителя не совпадает с сессией")
    if role is not None and role != user.role:
        context.abort(grpc.StatusCode.PERMISSION_DENIED, "Роль исполнителя не совпадает с сессией")


class ServiceAuthInterceptor(grpc.ServerInterceptor):
    def __init__(self, service_name: str) -> None:
        self.service_name = service_name

    def intercept_service(self, continuation, handler_call_details):
        handler = continuation(handler_call_details)
        if handler is None or handler.unary_unary is None:
            return handler

        def checked(request, context):
            reset = staff_token.set(_bearer(context))
            try:
                authorize(self.service_name, handler_call_details.method, request, context)
                return handler.unary_unary(request, context)
            finally:
                staff_token.reset(reset)

        return grpc.unary_unary_rpc_method_handler(
            checked,
            request_deserializer=handler.request_deserializer,
            response_serializer=handler.response_serializer,
        )
