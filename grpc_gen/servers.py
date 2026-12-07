"""gRPC-серверы сервисов. Ошибки предметной области становятся статусами вызова."""

import os
from concurrent import futures

import grpc

from grpc_gen import mapping as m
from grpc_gen import monitoring_pb2 as pb
from grpc_gen import monitoring_pb2_grpc as rpc
from grpc_gen.caller import ServiceAuthInterceptor
from services.access import service as access
from services.cards import service as cards
from services.incidents import service as incidents
from services.operations import service as operations
from services.risk import service as risk
from shared.errors import BusinessError, NotFoundError
from shared.log import logger


class Running:
    def __init__(self, server, port: int) -> None:
        self.server = server
        self.port = port

    def wait(self) -> None:
        self.server.wait_for_termination()


def guard(context, action):
    # Добавлено: предметная ошибка уходит клиенту статусом gRPC и пишется в журнал.
    # Непредвиденный сбой не маскируется под успешный ответ.
    try:
        return action()
    except NotFoundError as exc:
        logger().info("gRPC NOT_FOUND: %s", exc)
        context.abort(grpc.StatusCode.NOT_FOUND, str(exc))
    except BusinessError as exc:
        logger().info("gRPC FAILED_PRECONDITION: %s", exc)
        context.abort(grpc.StatusCode.FAILED_PRECONDITION, str(exc))
    except Exception:
        logger().exception("необработанная ошибка gRPC")
        raise


class CardsApi(rpc.CardsServiceServicer):
    def ListClients(self, request, context):
        return guard(context, lambda: pb.ClientList(items=[m.client_pb(item) for item in cards.list_clients()]))

    def GetClient(self, request, context):
        return guard(context, lambda: m.client_pb(cards.get_client(request.id)))

    def ListHolders(self, request, context):
        client_id = request.id if request.HasField("id") else None
        return guard(context, lambda: pb.HolderList(items=[m.holder_pb(item) for item in cards.list_holders(client_id)]))

    def GetHolder(self, request, context):
        return guard(context, lambda: m.holder_pb(cards.get_holder(request.id)))

    def ListCards(self, request, context):
        holder_id = request.id if request.HasField("id") else None
        return guard(context, lambda: pb.CardList(items=[m.card_pb(item) for item in cards.list_cards(holder_id)]))

    def GetCard(self, request, context):
        return guard(context, lambda: m.card_pb(cards.get_card(request.id)))

    def ListBlocks(self, request, context):
        return guard(context, lambda: pb.BlockList(items=[m.block_pb(item) for item in cards.list_blocks(request.id)]))

    def BlockCard(self, request, context):
        return guard(
            context,
            lambda: m.block_pb(
                cards.block_card(request.card_id, request.incident_id, request.decision_id, request.user_id, request.reason)
            ),
        )


class OperationsApi(rpc.OperationsServiceServicer):
    def ListChannels(self, request, context):
        return guard(context, lambda: pb.DictionaryList(items=[m.dictionary_pb(item) for item in operations.list_channels()]))

    def GetChannel(self, request, context):
        return guard(context, lambda: m.dictionary_pb(operations.get_channel(request.id)))

    def ListCountries(self, request, context):
        return guard(context, lambda: pb.DictionaryList(items=[m.dictionary_pb(item) for item in operations.list_countries()]))

    def GetCountry(self, request, context):
        return guard(context, lambda: m.dictionary_pb(operations.get_country(request.id)))

    def ListCategories(self, request, context):
        return guard(context, lambda: pb.DictionaryList(items=[m.dictionary_pb(item) for item in operations.list_categories()]))

    def GetCategory(self, request, context):
        return guard(context, lambda: m.dictionary_pb(operations.get_category(request.id)))

    def ListAuthRequests(self, request, context):
        return guard(context, lambda: pb.AuthRequestList(items=[m.auth_pb(item) for item in operations.list_auth_requests()]))

    def GetAuthRequest(self, request, context):
        return guard(context, lambda: m.auth_pb(operations.get_auth_request(request.id)))

    def FindOperationByAuthRequest(self, request, context):
        def action():
            item = operations.find_operation_by_auth_request(request.id)
            reply = pb.OptionalOperation(found=item is not None)
            if item is not None:
                reply.item.CopyFrom(m.operation_pb(item))
            return reply

        return guard(context, action)

    def ListOperations(self, request, context):
        return guard(context, lambda: pb.OperationList(items=[m.operation_pb(item) for item in operations.list_operations()]))

    def GetOperation(self, request, context):
        return guard(context, lambda: m.operation_pb(operations.get_operation(request.id)))

    def RegisterOperation(self, request, context):
        return guard(
            context,
            lambda: m.operation_pb(
                operations.register_operation(
                    request.card_id,
                    request.channel_code,
                    request.country_code,
                    request.category_code if request.HasField("category_code") else None,
                    request.amount,
                    request.currency,
                    request.recipient,
                    request.limit_checked,
                    request.auth_mode if request.HasField("auth_mode") else None,
                    request.auth_result if request.HasField("auth_result") else None,
                    request.device_summary if request.HasField("device_summary") else None,
                    request.merchant_summary if request.HasField("merchant_summary") else None,
                    request.external_verdict if request.HasField("external_verdict") else None,
                )
            ),
        )

    def AddDictionary(self, request, context):
        return guard(
            context,
            lambda: m.dictionary_pb(operations.add_dictionary(request.actor_role, request.kind, request.code, request.name)),
        )

    def RemoveDictionary(self, request, context):
        return guard(
            context,
            lambda: m.dictionary_pb(operations.remove_dictionary(request.actor_role, request.kind, request.item_id)),
        )


class RiskApi(rpc.RiskServiceServicer):
    def ListRules(self, request, context):
        state = request.state if request.HasField("state") else None
        return guard(context, lambda: pb.RuleList(items=[m.rule_pb(item) for item in risk.list_rules(state)]))

    def GetRule(self, request, context):
        return guard(context, lambda: m.rule_pb(risk.get_rule(request.id)))

    def ListAssessments(self, request, context):
        return guard(context, lambda: pb.AssessmentList(items=[m.assessment_pb(item) for item in risk.list_assessments()]))

    def GetAssessment(self, request, context):
        return guard(context, lambda: m.assessment_pb(risk.get_assessment(request.id)))

    def FindAssessment(self, request, context):
        def action():
            item = risk.find_assessment(request.subject_type, request.subject_id)
            reply = pb.OptionalAssessment(found=item is not None)
            if item is not None:
                reply.item.CopyFrom(m.assessment_pb(item))
            return reply

        return guard(context, action)

    def ListHits(self, request, context):
        return guard(context, lambda: pb.RuleHitList(items=[m.hit_pb(item) for item in risk.list_hits(request.id)]))

    def CurrentThreshold(self, request, context):
        return guard(context, lambda: m.threshold_pb(risk.current_threshold()))

    def Assess(self, request, context):
        return guard(
            context,
            lambda: m.assessment_pb(
                risk.assess(
                    request.subject_type,
                    request.subject_id,
                    request.amount,
                    request.currency,
                    request.country_code if request.HasField("country_code") else None,
                    request.category_code if request.HasField("category_code") else None,
                    request.card_status or "действует",
                    request.channel_code if request.HasField("channel_code") else None,
                    request.created_at if request.HasField("created_at") else None,
                    request.limit_checked,
                    request.auth_mode if request.HasField("auth_mode") else None,
                    request.device_summary if request.HasField("device_summary") else None,
                    request.merchant_summary if request.HasField("merchant_summary") else None,
                    request.external_verdict if request.HasField("external_verdict") else None,
                    request.auth_result if request.HasField("auth_result") else None,
                )
            ),
        )

    def ListScoreModels(self, request, context):
        def action():
            reply = pb.ScoreModelList()
            for item in risk.list_score_models():
                reply.items.append(
                    pb.ScoreModel(
                        id=item["id"],
                        algorithm=item["algorithm"],
                        state=item["state"],
                        sample_count=item["sample_count"],
                        created_at=item["created_at"],
                        author_id=item["author_id"],
                    )
                )
            return reply

        return guard(context, action)

    def TrainModel(self, request, context):
        def action():
            samples = []
            for sample in request.samples:
                row = dict(sample.values)
                row["fraud"] = sample.fraud
                samples.append(row)
            created = risk.train_model(request.actor_role, request.author_id, request.algorithm, samples)
            return pb.TrainModelReply(
                id=created["id"],
                algorithm=created["algorithm"],
                state=created["state"],
                sample_count=created["sampleCount"],
            )

        return guard(context, action)

    def ActivateModel(self, request, context):
        def action():
            changed = risk.activate_model(request.actor_role, request.model_id)
            return pb.ActivateModelReply(id=changed["id"], state=changed["state"])

        return guard(context, action)

    def UseRules(self, request, context):
        def action():
            result = risk.use_rules(request.actor_role)
            return pb.UseRulesReply(state=result["state"])

        return guard(context, action)

    def DraftRule(self, request, context):
        return guard(
            context,
            lambda: m.rule_pb(
                risk.draft_rule(
                    request.actor_role,
                    request.author_id,
                    request.condition,
                    request.score_weight,
                    list(request.incident_ids),
                    request.min_amount if request.HasField("min_amount") else None,
                    request.amount_currency if request.HasField("amount_currency") else None,
                    request.country_not if request.HasField("country_not") else None,
                    request.category_code if request.HasField("category_code") else None,
                )
            ),
        )

    def DecideRule(self, request, context):
        return guard(context, lambda: m.rule_pb(risk.decide_rule(request.rule_id, request.actor_id, request.actor_role, request.approved)))

    def SetThreshold(self, request, context):
        return guard(context, lambda: m.threshold_pb(risk.set_threshold(request.actor_id, request.actor_role, request.amount, request.currency)))


class IncidentsApi(rpc.IncidentsServiceServicer):
    def ListIncidents(self, request, context):
        return guard(context, lambda: pb.IncidentList(items=[m.incident_pb(item) for item in incidents.list_incidents()]))

    def GetIncident(self, request, context):
        return guard(context, lambda: m.incident_pb(incidents.get_incident(request.id)))

    def ListDecisions(self, request, context):
        return guard(context, lambda: pb.DecisionList(items=[m.decision_pb(item) for item in incidents.list_decisions(request.id)]))

    def GetDecision(self, request, context):
        return guard(context, lambda: m.decision_pb(incidents.get_decision(request.id)))

    def FindByAssessment(self, request, context):
        def action():
            item = incidents.find_by_assessment(request.id)
            reply = pb.OptionalIncident(found=item is not None)
            if item is not None:
                reply.item.CopyFrom(m.incident_pb(item))
            return reply

        return guard(context, action)

    def OpenIncident(self, request, context):
        return guard(context, lambda: m.incident_pb(incidents.open_incident(request.assessment_id, request.detected_at)))

    def RequireConfirmed(self, request, context):
        return guard(context, lambda: pb.IdList(ids=incidents.require_confirmed(list(request.ids))))

    def Release(self, request, context):
        return guard(
            context,
            lambda: m.decision_pb(
                incidents.release(
                    request.incident_id,
                    request.user_id,
                    request.actor_role,
                    request.comment,
                    request.amount,
                    request.amount_currency,
                    request.threshold_amount,
                    request.threshold_currency,
                    request.recommendation,
                )
            ),
        )

    def Review(self, request, context):
        return guard(
            context,
            lambda: m.decision_pb(
                incidents.review(request.incident_id, request.user_id, request.actor_role, request.outcome, request.comment)
            ),
        )

    def LatestDecision(self, request, context):
        def action():
            item = incidents.latest_decision(request.id)
            reply = pb.OptionalDecision(found=item is not None)
            if item is not None:
                reply.item.CopyFrom(m.decision_pb(item))
            return reply

        return guard(context, action)


class AccessApi(rpc.AccessServiceServicer):
    def ListUsers(self, request, context):
        return guard(context, lambda: pb.UserList(items=[m.user_pb(item) for item in access.list_users()]))

    def Authenticate(self, request, context):
        return guard(context, lambda: m.user_pb(access.authenticate(request.login, request.password)))

    def GetUser(self, request, context):
        return guard(context, lambda: m.user_pb(access.get_user(request.id)))

    def ListAudit(self, request, context):
        user_id = request.user_id if request.HasField("user_id") else None
        return guard(context, lambda: pb.AuditList(items=[m.audit_pb(item) for item in access.list_audit(user_id)]))

    def CreateUser(self, request, context):
        return guard(
            context,
            lambda: m.user_pb(access.create_user(request.actor_id, request.login, request.password, request.role, request.full_name)),
        )

    def UpdateUser(self, request, context):
        return guard(context, lambda: m.user_pb(access.update_user(request.actor_id, request.user_id, request.role, request.full_name)))

    def DisableUser(self, request, context):
        return guard(context, lambda: m.user_pb(access.disable_user(request.actor_id, request.user_id)))

    def AddAudit(self, request, context):
        return guard(context, lambda: m.audit_pb(access.add_audit(request.user_id, request.action, request.object_type, request.object_id)))

    def OpenSession(self, request, context):
        def action():
            token, user = access.open_session(request.login, request.password)
            reply = pb.Session(token=token)
            reply.user.CopyFrom(
                pb.SessionUser(id=user.id, login=user.login, role=user.role, status=user.status, full_name=user.full_name)
            )
            return reply

        return guard(context, action)

    def ResolveSession(self, request, context):
        def action():
            user = access.resolve_session(request.token)
            return pb.SessionUser(id=user.id, login=user.login, role=user.role, status=user.status, full_name=user.full_name)

        return guard(context, action)

    def CloseSession(self, request, context):
        return guard(context, lambda: pb.CloseSessionReply(closed=_closed(request.token)))


def _closed(token: str) -> bool:
    access.close_session(token)
    return True


def serve(name: str, port: int) -> Running:
    if not os.environ.get("GRPC_SERVICE_TOKEN", "").strip():
        raise RuntimeError("Не задан ключ внутренних вызовов GRPC_SERVICE_TOKEN")
    if name == "access" and not os.environ.get("JWT_SECRET", "").strip():
        raise RuntimeError("Не задан секрет JWT. Установите переменную окружения JWT_SECRET")
    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=8),
        interceptors=(ServiceAuthInterceptor(name),),
    )
    binders = {
        "cards": (rpc.add_CardsServiceServicer_to_server, CardsApi()),
        "operations": (rpc.add_OperationsServiceServicer_to_server, OperationsApi()),
        "risk": (rpc.add_RiskServiceServicer_to_server, RiskApi()),
        "incidents": (rpc.add_IncidentsServiceServicer_to_server, IncidentsApi()),
        "access": (rpc.add_AccessServiceServicer_to_server, AccessApi()),
    }
    add, api = binders[name]
    add(api, server)
    bound = server.add_insecure_port(f"127.0.0.1:{port}")
    server.start()
    return Running(server, bound)
