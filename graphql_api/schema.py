import strawberry
from graphql import GraphQLError
from strawberry.types import Info

from graphql_api.services import monitoring
from graphql_api.sessions import (
    ADMIN_ROLES,
    HEAD_ROLES,
    QUEUE_ROLES,
    RULE_ROLES,
    STAFF_ROLES,
    clear_context,
    require,
    require_contour,
)
from shared.errors import BusinessError, NotFoundError


def call(loader):
    try:
        return loader()
    except (NotFoundError, BusinessError) as exc:
        raise GraphQLError(str(exc)) from None


def actor(info: Info, roles: set[str]):
    current = require(info, roles)
    return call(lambda: monitoring.current_user(current.id, current.role))


@strawberry.type
class FiredRuleType:
    id: int
    condition: str
    weight: int
    state: str

    @classmethod
    def from_dto(cls, item) -> "FiredRuleType":
        return cls(id=item.id, condition=item.condition, weight=item.weight, state=item.state)


@strawberry.type
class DecisionViewType:
    outcome: str
    comment: str
    created_at: str
    author_name: str
    author_role: str


@strawberry.type
class BlockViewType:
    reason: str
    blocked_at: str
    author_name: str
    author_role: str


@strawberry.type
class HistoryItemType:
    amount: str
    currency: str
    created_at: str
    channel_name: str
    recipient: str


@strawberry.type
class IncidentQueueItemType:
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

    @classmethod
    def from_dto(cls, item) -> "IncidentQueueItemType":
        return cls(**item.__dict__)


@strawberry.type
class OperationCardType:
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
    fired_rules: list[FiredRuleType]
    decisions: list[DecisionViewType]
    blocks: list[BlockViewType]
    history: list[HistoryItemType]

    @classmethod
    def from_dto(cls, item) -> "OperationCardType":
        return cls(
            id=item.id,
            amount=item.amount,
            currency=item.currency,
            created_at=item.created_at,
            recipient=item.recipient,
            limit_checked=item.limit_checked,
            channel_name=item.channel_name,
            country_name=item.country_name,
            category_name=item.category_name,
            masked_pan=item.masked_pan,
            card_status=item.card_status,
            payment_system=item.payment_system,
            holder_name=item.holder_name,
            client_name=item.client_name,
            auth_mode=item.auth_mode,
            auth_result=item.auth_result,
            score=item.score,
            recommendation=item.recommendation,
            score_source=item.score_source,
            fired_rules=[FiredRuleType.from_dto(rule) for rule in item.fired_rules],
            decisions=[DecisionViewType(**decision.__dict__) for decision in item.decisions],
            blocks=[BlockViewType(**block.__dict__) for block in item.blocks],
            history=[HistoryItemType(**entry.__dict__) for entry in item.history],
        )


@strawberry.type
class RuleViewType:
    id: int
    condition: str
    score_weight: int
    state: str
    created_at: str
    decided_at: str | None
    author_name: str
    approver_name: str | None

    @classmethod
    def from_dto(cls, item) -> "RuleViewType":
        return cls(**item.__dict__)


@strawberry.type
class MoneyTotalType:
    currency: str
    amount: str


@strawberry.type
class ReportType:
    incident_count: int
    stopped_amounts: list[MoneyTotalType]
    false_positive_share: str | None
    notice: str | None
    channel_name: str | None
    fired_rules: list[FiredRuleType]

    @classmethod
    def from_dto(cls, item) -> "ReportType":
        return cls(
            incident_count=item.incident_count,
            stopped_amounts=[MoneyTotalType(currency=row.currency, amount=row.amount) for row in item.stopped_amounts],
            false_positive_share=item.false_positive_share,
            notice=item.notice,
            channel_name=item.channel_name,
            fired_rules=[FiredRuleType.from_dto(rule) for rule in item.fired_rules],
        )


@strawberry.type
class ActionResultType:
    message: str


@strawberry.type
class ScoreModelType:
    id: int
    algorithm: str
    state: str
    sample_count: int
    created_at: str
    author_name: str

    @classmethod
    def from_dto(cls, item) -> "ScoreModelType":
        return cls(**item.__dict__)


@strawberry.type
class StaffType:
    id: int
    login: str
    role: str
    status: str
    full_name: str

    @classmethod
    def from_dto(cls, item) -> "StaffType":
        return cls(**item.__dict__)


@strawberry.type
class DictionaryItemType:
    id: int
    code: str
    name: str


@strawberry.type
class DictionariesType:
    channels: list[DictionaryItemType]
    countries: list[DictionaryItemType]
    categories: list[DictionaryItemType]

    @classmethod
    def from_dto(cls, item) -> "DictionariesType":
        def view(row) -> DictionaryItemType:
            return DictionaryItemType(id=row.id, code=row.code, name=row.name)

        return cls(
            channels=[view(row) for row in item.channels],
            countries=[view(row) for row in item.countries],
            categories=[view(row) for row in item.categories],
        )


@strawberry.type
class MonitoredCardType:
    id: int
    masked_pan: str
    status: str
    payment_system: str
    holder_name: str
    card_type: str

    @classmethod
    def from_dto(cls, item) -> "MonitoredCardType":
        return cls(**item.__dict__)


@strawberry.type
class ThresholdType:
    amount: str
    currency: str


@strawberry.type
class AuditType:
    id: int
    action: str
    object_type: str
    object_id: int
    created_at: str
    user_name: str

    @classmethod
    def from_dto(cls, item) -> "AuditType":
        return cls(**item.__dict__)


@strawberry.type
class LoginResultType:
    token: str
    user: StaffType


@strawberry.type
class IntakeCardType:
    id: int
    masked_pan: str
    status: str

    @classmethod
    def from_dto(cls, item) -> "IntakeCardType":
        return cls(id=item.id, masked_pan=item.masked_pan, status=item.status)


@strawberry.type
class ContourResultType:
    id: int
    score: int
    recommendation: str


@strawberry.type
class IntakeFormType:
    channels: list[DictionaryItemType]
    countries: list[DictionaryItemType]
    categories: list[DictionaryItemType]
    cards: list[IntakeCardType]


@strawberry.type
class Query:
    @strawberry.field(description="Очередь инцидентов оператора, аналитика и руководителя")
    def incident_queue(
        self,
        info: Info,
        status: str | None = None,
        channel_code: str | None = None,
        min_amount: str | None = None,
        max_amount: str | None = None,
        sort_by: str = "detectedAt",
        descending: bool = True,
        search: str | None = None,
    ) -> list[IncidentQueueItemType]:
        actor(info, QUEUE_ROLES)
        return call(
            lambda: [
                IncidentQueueItemType.from_dto(item)
                for item in monitoring.incident_queue(
                    status, channel_code, min_amount, max_amount, sort_by, descending, search
                )
            ]
        )

    @strawberry.field(description="Карточка операции: режим аутентификации, показатель, правила и история")
    def operation_card(self, info: Info, id: int) -> OperationCardType | None:
        actor(info, QUEUE_ROLES)
        return call(lambda: OperationCardType.from_dto(monitoring.get_operation_card(id)))

    @strawberry.field(description="Правила оценки: проект, действующее и отклонённое")
    def rules(self, info: Info, state: str | None = None) -> list[RuleViewType]:
        actor(info, RULE_ROLES)
        return [RuleViewType.from_dto(item) for item in monitoring.list_rules(state)]

    @strawberry.field
    def rule(self, info: Info, id: int) -> RuleViewType | None:
        actor(info, RULE_ROLES)
        return call(lambda: RuleViewType.from_dto(monitoring.get_rule(id)))

    @strawberry.field(description="Отчёт руководителя по решениям. Отдельной таблицы отчёта нет")
    def report(self, info: Info, channel_code: str | None = None) -> ReportType:
        actor(info, HEAD_ROLES)
        return call(lambda: ReportType.from_dto(monitoring.build_report(channel_code)))

    @strawberry.field(description="Сотрудники службы мониторинга")
    def staff(self, info: Info) -> list[StaffType]:
        actor(info, ADMIN_ROLES)
        return [StaffType.from_dto(item) for item in monitoring.list_staff()]

    @strawberry.field(description="Журнал действий")
    def audit_log(self, info: Info, user_id: int | None = None) -> list[AuditType]:
        actor(info, ADMIN_ROLES)
        return [AuditType.from_dto(item) for item in monitoring.audit_log(user_id)]

    @strawberry.field(description="Справочники каналов, стран и категорий получателя")
    def dictionaries(self, info: Info) -> DictionariesType:
        actor(info, STAFF_ROLES)
        return call(lambda: DictionariesType.from_dto(monitoring.dictionaries()))

    @strawberry.field(description="Карточки службы мониторинга. Полный номер не отдаётся")
    def monitored_cards(self, info: Info) -> list[MonitoredCardType]:
        actor(info, STAFF_ROLES)
        return call(lambda: [MonitoredCardType.from_dto(item) for item in monitoring.monitored_cards()])

    @strawberry.field(description="Версии модели показателя. В расчёте участвует только одна со состоянием «действует»")
    def score_models(self, info: Info) -> list[ScoreModelType]:
        actor(info, RULE_ROLES)
        return [ScoreModelType.from_dto(item) for item in monitoring.list_score_models()]

    @strawberry.field(description="Действующий порог суммы, до которого оператор снимает приостановку")
    def operator_threshold(self, info: Info) -> ThresholdType:
        actor(info, HEAD_ROLES)
        return call(lambda: ThresholdType(**monitoring.operator_threshold().__dict__))

    @strawberry.field(description="Справочники и маски карточек для доверенного внешнего контура. Имена держателей не отдаются")
    def intake_form(self, info: Info) -> IntakeFormType:
        require_contour(info)
        form = monitoring.dictionaries()
        return IntakeFormType(
            channels=[DictionaryItemType(id=item.id, code=item.code, name=item.name) for item in form.channels],
            countries=[DictionaryItemType(id=item.id, code=item.code, name=item.name) for item in form.countries],
            categories=[DictionaryItemType(id=item.id, code=item.code, name=item.name) for item in form.categories],
            cards=[IntakeCardType.from_dto(item) for item in monitoring.intake_cards()],
        )


@strawberry.type
class Mutation:
    @strawberry.mutation(description="Вход сотрудника. Токен выпускает Access Service, пароль не возвращается")
    def login(self, user_login: str, password: str) -> LoginResultType | None:
        token, user = call(lambda: monitoring.login(user_login, password))
        return LoginResultType(token=token, user=StaffType.from_dto(user))

    @strawberry.mutation(description="Завершает активную сессию и снимает пользователя с контекста запроса")
    def logout(self, info: Info) -> ActionResultType | None:
        require(info, STAFF_ROLES)
        token = (info.context or {}).get("token")
        call(lambda: monitoring.logout(token))
        clear_context(info)
        return ActionResultType(message="Сессия завершена")

    @strawberry.mutation(description="Приём сообщения доверенного внешнего контура. Подробная карточка не отдаётся")
    def receive_operation(
        self,
        info: Info,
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
    ) -> ContourResultType | None:
        require_contour(info)
        card = call(
            lambda: monitoring.receive_operation(
                card_id,
                channel_code,
                country_code,
                amount,
                currency,
                recipient,
                limit_checked,
                category_code,
                auth_mode,
                auth_result,
                device_summary,
                merchant_summary,
                external_verdict,
            )
        )
        return ContourResultType(id=card.id, score=card.score, recommendation=card.recommendation)

    @strawberry.mutation(description="Оператор снимает приостановку в пределах порога")
    def release_suspension(self, info: Info, incident_id: int, comment: str) -> IncidentQueueItemType | None:
        current = actor(info, {"оператор"})
        return call(lambda: IncidentQueueItemType.from_dto(monitoring.release_suspension(current, incident_id, comment)))

    @strawberry.mutation(description="Аналитик фиксирует решение по инциденту")
    def review_incident(self, info: Info, incident_id: int, outcome: str, comment: str) -> IncidentQueueItemType | None:
        current = actor(info, {"аналитик"})
        return call(lambda: IncidentQueueItemType.from_dto(monitoring.review_incident(current, incident_id, outcome, comment)))

    @strawberry.mutation(description="Аналитик блокирует карточку после подтверждённого мошенничества")
    def block_card(self, info: Info, incident_id: int) -> ActionResultType | None:
        current = actor(info, {"аналитик"})
        return call(lambda: ActionResultType(message=monitoring.block_card(current, incident_id).message))

    @strawberry.mutation(description="Аналитик создаёт проект правила")
    def draft_rule(
        self,
        info: Info,
        condition: str,
        score_weight: int,
        incident_ids: list[int],
        min_amount: str | None = None,
        amount_currency: str | None = None,
        country_not: str | None = None,
        category_code: str | None = None,
    ) -> RuleViewType | None:
        current = actor(info, {"аналитик"})
        return call(
            lambda: RuleViewType.from_dto(
                monitoring.draft_rule(
                    current,
                    condition,
                    score_weight,
                    incident_ids,
                    min_amount,
                    amount_currency,
                    country_not,
                    category_code,
                )
            )
        )

    @strawberry.mutation(description="Руководитель утверждает или отклоняет проект")
    def decide_rule(self, info: Info, rule_id: int, approved: bool) -> RuleViewType | None:
        current = actor(info, HEAD_ROLES)
        return call(lambda: RuleViewType.from_dto(monitoring.decide_rule(current, rule_id, approved)))

    @strawberry.mutation(description="Аналитик готовит проект модели по закрытым инцидентам")
    def train_model(self, info: Info, algorithm: str) -> ScoreModelType | None:
        current = actor(info, {"аналитик"})
        return call(lambda: ScoreModelType.from_dto(monitoring.train_model(current, algorithm)))

    @strawberry.mutation(description="Руководитель включает одну версию модели вместо правил")
    def activate_model(self, info: Info, model_id: int) -> ScoreModelType | None:
        current = actor(info, HEAD_ROLES)
        return call(lambda: ScoreModelType.from_dto(monitoring.activate_model(current, model_id)))

    @strawberry.mutation(description="Руководитель возвращает расчёт к действующим правилам")
    def use_rules(self, info: Info) -> ActionResultType | None:
        current = actor(info, HEAD_ROLES)
        return call(lambda: ActionResultType(message=monitoring.use_rules(current).message))

    @strawberry.mutation(description="Руководитель задаёт порог оператора")
    def set_threshold(self, info: Info, amount: str, currency: str) -> ActionResultType | None:
        current = actor(info, HEAD_ROLES)
        return call(lambda: ActionResultType(message=monitoring.set_threshold(current, amount, currency).message))

    @strawberry.mutation(description="Регистрация сотрудника. Учётную запись создаёт администратор")
    def create_staff(self, info: Info, login: str, password: str, role: str, full_name: str) -> StaffType | None:
        current = actor(info, ADMIN_ROLES)
        return call(lambda: StaffType.from_dto(monitoring.create_staff(current, login, password, role, full_name)))

    @strawberry.mutation
    def update_staff(self, info: Info, user_id: int, role: str, full_name: str) -> StaffType | None:
        current = actor(info, ADMIN_ROLES)
        return call(lambda: StaffType.from_dto(monitoring.update_staff(current, user_id, role, full_name)))

    @strawberry.mutation
    def disable_staff(self, info: Info, user_id: int) -> StaffType | None:
        current = actor(info, ADMIN_ROLES)
        return call(lambda: StaffType.from_dto(monitoring.disable_staff(current, user_id)))

    @strawberry.mutation
    def add_dictionary(self, info: Info, kind: str, code: str, name: str) -> ActionResultType | None:
        current = actor(info, ADMIN_ROLES)
        return call(lambda: ActionResultType(message=monitoring.add_dictionary(current, kind, code, name).message))

    @strawberry.mutation
    def remove_dictionary(self, info: Info, kind: str, item_id: int) -> ActionResultType | None:
        current = actor(info, ADMIN_ROLES)
        return call(lambda: ActionResultType(message=monitoring.remove_dictionary(current, kind, item_id).message))


schema = strawberry.Schema(query=Query, mutation=Mutation)
