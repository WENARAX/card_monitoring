import os

os.environ["REDIS_URL"] = "memory"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["GRPC_SERVICE_TOKEN"] = "test-service-token"
os.environ["CONTOUR_TOKEN"] = "test-contour"

import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt

from tests.harness import start_services

start_services()

from graphql_api.schema import schema  # noqa: E402
from graphql_api.sessions import build_context, end_session  # noqa: E402

PASSWORDS = {
    "operator": "operator",
    "analyst": "analyst",
    "head": "head",
    "admin": "admin",
}
TOKENS = {}


def token_for(role: str) -> str:
    if role not in TOKENS:
        result = schema.execute_sync(
            """
            mutation ($userLogin: String!, $password: String!) {
              login(userLogin: $userLogin, password: $password) { token }
            }
            """,
            variable_values={"userLogin": role, "password": PASSWORDS[role]},
            context_value=build_context(None),
        )
        if result.errors:
            raise AssertionError(result.errors)
        TOKENS[role] = result.data["login"]["token"]
    return TOKENS[role]


def run(query: str, role: str | None = None, *, contour: bool = True):
    header = f"Bearer {token_for(role)}" if role else None
    contour_token = os.environ["CONTOUR_TOKEN"] if contour else None
    return schema.execute_sync(query, context_value=build_context(header, contour_token))


class ReadApiTest(unittest.TestCase):
    def test_operation_card_joins_auth_and_parties(self) -> None:
        result = run(
            """
            {
              operationCard(id: 1) {
                amount
                recipient
                limitChecked
                authMode
                authResult
                channelName
                categoryName
                maskedPan
                holderName
                clientName
                recommendation
                firedRules { state }
                decisions { outcome }
              }
            }
            """,
            "operator",
        )
        self.assertIsNone(result.errors, result.errors)
        card = result.data["operationCard"]
        self.assertEqual(card["amount"], "86.40")
        self.assertEqual(card["authMode"], "frictionless")
        self.assertEqual(card["channelName"], "интернет")
        self.assertEqual(card["categoryName"], "продукты")
        self.assertEqual(card["maskedPan"], "2200********1234")
        self.assertEqual(card["holderName"], "Иванов Иван Иванович")
        self.assertEqual(card["recommendation"], "пропуск")
        self.assertEqual(card["firedRules"], [])
        self.assertEqual(card["decisions"], [])

    def test_queue_and_blocked_card(self) -> None:
        result = run(
            """
            {
              incidentQueue {
                status
                amount
                channelName
                maskedPan
                recommendation
                operationId
              }
              operationCard(id: 2) {
                authMode
                categoryName
                recommendation
                firedRules { condition weight }
                decisions { outcome authorRole }
                blocks { reason authorRole }
              }
            }
            """,
            "operator",
        )
        self.assertIsNone(result.errors, result.errors)
        item = result.data["incidentQueue"][0]
        self.assertEqual(item["channelName"], "банкомат")
        self.assertEqual(item["amount"], "500.00")
        self.assertEqual(item["maskedPan"], "9112********5678")
        self.assertEqual(item["operationId"], 2)
        searched = run('{ incidentQueue(search: "Варшава") { id } }', "operator")
        self.assertEqual(searched.data["incidentQueue"], [{"id": 1}])
        missed = run('{ incidentQueue(search: "нет такого") { id } }', "operator")
        self.assertEqual(missed.data["incidentQueue"], [])
        filtered = run('{ incidentQueue(channelCode: "internet") { id } }', "operator")
        self.assertEqual(filtered.data["incidentQueue"], [])
        card = result.data["operationCard"]
        self.assertIsNone(card["authMode"])
        self.assertIsNone(card["categoryName"])
        self.assertEqual(card["recommendation"], "приостановка")
        self.assertEqual(card["firedRules"][0]["weight"], 40)
        self.assertEqual(card["decisions"][0]["authorRole"], "аналитик")
        self.assertEqual(card["blocks"][0]["reason"], "подтверждённое мошенничество")

    def test_missing_operation_is_an_error(self) -> None:
        result = run("{ operationCard(id: 99) { id } }", "operator")
        self.assertIsNone(result.data["operationCard"])
        self.assertEqual(len(result.errors), 1)
        self.assertIn("не найдена", result.errors[0].message)

    def test_rules_and_report_are_not_tables(self) -> None:
        result = run(
            """
            {
              rule(id: 2) { state approverName }
              rules { state }
              report { incidentCount stoppedAmounts { currency amount } falsePositiveShare notice firedRules { id } }
              reportInternet: report(channelCode: "internet") { incidentCount notice }
            }
            """,
            "head",
        )
        self.assertIsNone(result.errors, result.errors)
        self.assertEqual(result.data["rule"]["state"], "проект")
        self.assertIsNone(result.data["rule"]["approverName"])
        self.assertEqual(
            {item["state"] for item in result.data["rules"]},
            {"действует", "проект"},
        )
        report = result.data["report"]
        self.assertEqual(report["incidentCount"], 1)
        self.assertEqual(report["stoppedAmounts"], [{"currency": "BYN", "amount": "500.00"}])
        self.assertEqual(report["falsePositiveShare"], "0.00")
        self.assertIsNone(report["notice"])
        self.assertEqual(report["firedRules"][0]["id"], 1)
        self.assertEqual(result.data["reportInternet"]["notice"], "За период нет инцидентов")
        self.assertNotIn("password", str(result.data))

    def test_schema_has_no_table_roots(self) -> None:
        result = run("{ __schema { queryType { fields { name } } } }")
        names = {field["name"] for field in result.data["__schema"]["queryType"]["fields"]}
        self.assertEqual(
            names,
            {
                "incidentQueue",
                "operationCard",
                "rules",
                "rule",
                "report",
                "staff",
                "auditLog",
                "dictionaries",
                "monitoredCards",
                "operatorThreshold",
                "intakeForm",
                "scoreModels",
            },
        )
        forbidden = {"clients", "holders", "cards", "operations", "users", "assessments", "incidents"}
        self.assertTrue(forbidden.isdisjoint(names))

    def test_login_hides_password(self) -> None:
        result = run(
            """
            mutation {
              login(userLogin: "operator", password: "operator") { token user { id role fullName } }
            }
            """
        )
        self.assertIsNone(result.errors, result.errors)
        self.assertTrue(result.data["login"]["token"])
        self.assertEqual(result.data["login"]["user"]["role"], "оператор")
        self.assertEqual(result.data["login"]["user"]["fullName"], "Сидорова Мария")
        self.assertNotIn("password", str(result.data).lower())

    def test_training_waits_until_an_algorithm_is_chosen(self) -> None:
        from services.risk.features import FEATURE_ORDER, build_features
        from services.risk.training import train
        from shared.errors import BusinessError

        features = build_features("500.00", "BYN", "PL", None, "действует", "atm", "2026-03-12T10:02:00", True)
        self.assertEqual(set(features), set(FEATURE_ORDER))
        with self.assertRaises(BusinessError) as caught:
            train("нейросеть", [], 1)
        self.assertIn("Выберите алгоритм", str(caught.exception))
        denied = run('mutation { login(userLogin: "operator", password: "неверный") { user { id } } }')
        self.assertIsNone(denied.data["login"])
        self.assertIn("Неверный логин", denied.errors[0].message)

    def test_workplace_queries(self) -> None:
        result = run(
            """
            {
              operatorThreshold { amount currency }
              monitoredCards { maskedPan status }
              dictionaries { channels { code } countries { code } categories { code } }
            }
            """,
            "head",
        )
        self.assertIsNone(result.errors, result.errors)
        self.assertEqual(result.data["operatorThreshold"], {"amount": "200.00", "currency": "BYN"})
        self.assertEqual(result.data["monitoredCards"][0]["maskedPan"], "2200********1234")
        self.assertIn("internet", {item["code"] for item in result.data["dictionaries"]["channels"]})

    def test_schema_constraints_and_related_reads(self) -> None:
        import sqlite3

        from shared.db import session

        tables = []
        with session("cards") as connection:
            self.assertEqual(connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            tables.extend(self._tables(connection))
            joined = connection.execute(
                """
                SELECT holders.full_name, clients.name
                FROM cards
                JOIN holders ON holders.id = cards.holder_id
                JOIN clients ON clients.id = cards.client_id
                WHERE cards.id = 1
                """
            ).fetchone()
            self.assertEqual(joined["name"], "ОАО «Торгсервис»")
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    """
                    INSERT INTO cards (
                        id, client_id, holder_id, masked_pan, expiry, card_type, payment_system, status
                    ) VALUES (9, 1, 1, '1234567890123456', '2028-11', 'дебетовая', 'БЕЛКАРТ', 'действует')
                    """
                )
        with session("operations") as connection:
            tables.extend(self._tables(connection))
            row = connection.execute(
                """
                SELECT operations.recipient, channels.name AS channel_name, auth_requests.mode
                FROM operations
                JOIN channels ON channels.id = operations.channel_id
                JOIN countries ON countries.id = operations.country_id
                LEFT JOIN auth_requests ON auth_requests.id = operations.auth_request_id
                WHERE operations.id = 1
                """
            ).fetchone()
            self.assertEqual(row["mode"], "frictionless")
        with session("risk") as connection:
            tables.extend(self._tables(connection))
            row = connection.execute(
                """
                SELECT rules.state, assessments.recommendation
                FROM rule_hits
                JOIN rules ON rules.id = rule_hits.rule_id
                JOIN assessments ON assessments.id = rule_hits.assessment_id
                """
            ).fetchone()
            self.assertEqual(row["state"], "действует")
        with session("incidents") as connection:
            tables.extend(self._tables(connection))
            row = connection.execute(
                """
                SELECT incidents.status, decisions.outcome
                FROM decisions
                JOIN incidents ON incidents.id = decisions.incident_id
                """
            ).fetchone()
            self.assertEqual(row["outcome"], "подтверждённое мошенничество")
        with session("access") as connection:
            tables.extend(self._tables(connection))
            row = connection.execute(
                """
                SELECT users.role, audit_records.action
                FROM audit_records
                JOIN users ON users.id = audit_records.user_id
                """
            ).fetchone()
            self.assertEqual(row["role"], "руководитель")
            digest = connection.execute("SELECT password_hash FROM users").fetchone()[0]
            self.assertTrue(digest.startswith("scrypt$"))
            self.assertGreater(len(digest), 64)
        self.assertGreaterEqual(len(tables), 10)
        self.assertNotIn("sqlite_sequence", tables)

    @staticmethod
    def _tables(connection) -> list[str]:
        return [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        ]

    def test_databases_do_not_store_full_pan(self) -> None:
        root = Path(os.environ["MONITORING_DATA"])
        for path in root.glob("*/*.db"):
            text = path.read_bytes().decode("utf-8", errors="ignore")
            self.assertNotRegex(text, r"\d{16}")
        contract = Path(__file__).resolve().parents[1] / "contracts" / "schema.graphql"
        self.assertEqual(contract.read_text(encoding="utf-8").strip(), str(schema).strip())


class ZActionApiTest(unittest.TestCase):
    def test_business_operations_and_currency_split(self) -> None:
        created = run(
            """
            mutation {
              receiveOperation(
                cardId: 1
                channelCode: "pos"
                countryCode: "PL"
                amount: "500.00"
                currency: "BYN"
                recipient: "Магазин, Варшава"
                limitChecked: true
              ) { id recommendation }
            }
            """
        )
        self.assertIsNone(created.errors, created.errors)
        self.assertEqual(created.data["receiveOperation"]["recommendation"], "приостановка")
        from services.access.store import has_inbox
        import time
        deadline = time.time() + 8
        operation_id = created.data["receiveOperation"]["id"]
        while time.time() < deadline and not has_inbox("operation.registered", operation_id):
            time.sleep(0.1)
        self.assertTrue(has_inbox("operation.registered", operation_id))
        foreign = run(
            """
            mutation {
              receiveOperation(
                cardId: 2
                channelCode: "atm"
                countryCode: "PL"
                amount: "100.00"
                currency: "USD"
                recipient: "Банкомат"
                limitChecked: true
              ) { recommendation }
            }
            """
        )
        self.assertIsNone(foreign.errors, foreign.errors)
        self.assertEqual(foreign.data["receiveOperation"]["recommendation"], "отклонение")
        ordered = run('{ incidentQueue(channelCode: "atm", sortBy: "amount", descending: false) { amount currency } }', "head")
        self.assertEqual(
            ordered.data["incidentQueue"],
            [
                {"amount": "100.00", "currency": "USD"},
                {"amount": "500.00", "currency": "BYN"},
            ],
        )
        report = run("{ report { stoppedAmounts { currency amount } } }", "head")
        self.assertEqual(
            report.data["report"]["stoppedAmounts"],
            [
                {"currency": "BYN", "amount": "1000.00"},
                {"currency": "USD", "amount": "100.00"},
            ],
        )
        queue = run('{ incidentQueue(channelCode: "pos") { id status } }', "operator")
        self.assertIsNone(queue.errors, queue.errors)
        incident_id = queue.data["incidentQueue"][0]["id"]
        denied = run(
            """
            mutation {
              releaseSuspension(incidentId: %d, comment: "ложное") { id }
            }
            """
            % incident_id,
            "operator",
        )
        self.assertIsNotNone(denied.errors)
        self.assertIn("выше порога", denied.errors[0].message)
        reviewed = run(
            """
            mutation {
              reviewIncident(
                incidentId: %d
                outcome: "подтверждённое мошенничество"
                comment: "нетипичная страна"
              ) { status }
              blockCard(incidentId: %d) { message }
            }
            """
            % (incident_id, incident_id),
            "analyst",
        )
        self.assertIsNone(reviewed.errors, reviewed.errors)
        self.assertEqual(reviewed.data["reviewIncident"]["status"], "подтверждённое мошенничество")
        self.assertEqual(reviewed.data["blockCard"]["message"], "Карточка заблокирована")
        analyst = run(
            """
            mutation {
              decideRule(ruleId: 2, approved: true) { state }
            }
            """,
            "analyst",
        )
        self.assertIsNotNone(analyst.errors)
        decided = run(
            """
            mutation {
              decideRule(ruleId: 2, approved: true) { state approverName }
            }
            """,
            "head",
        )
        self.assertIsNone(decided.errors, decided.errors)
        self.assertEqual(decided.data["decideRule"]["state"], "действует")
        self.assertEqual(decided.data["decideRule"]["approverName"], "Новик Елена")

    def test_session_expires_and_role_is_required(self) -> None:
        anonymous = run("{ incidentQueue { id } }")
        self.assertIn("Войдите снова", anonymous.errors[0].message)
        forbidden = run("{ report { incidentCount } }", "operator")
        self.assertIn("Недостаточно прав", forbidden.errors[0].message)
        issued = run('mutation { login(userLogin: "admin", password: "admin") { token } }')
        raw = issued.data["login"]["token"]
        end_session(raw)
        revoked = schema.execute_sync("{ staff { id } }", context_value=build_context(f"Bearer {raw}"))
        self.assertIn("Войдите снова", revoked.errors[0].message)
        expired = jwt.encode(
            {
                "sub": "1",
                "login": "operator",
                "role": "оператор",
                "name": "Сидорова Мария",
                "jti": "expired-test",
                "exp": datetime.now(timezone.utc) - timedelta(seconds=5),
            },
            "test-secret",
            algorithm="HS256",
        )
        stale = schema.execute_sync(
            "{ incidentQueue { id } }",
            context_value=build_context(f"Bearer {expired}"),
        )
        self.assertIn("истекла", stale.errors[0].message)
        registered = run(
            """
            mutation {
              createStaff(login: "new-operator", password: "secret", role: "оператор", fullName: "Новый Оператор") { role }
            }
            """,
            "operator",
        )
        self.assertIn("Недостаточно прав", registered.errors[0].message)
        denied_model = run(
            'mutation { trainModel(algorithm: "логистическая регрессия") { id } }',
            "operator",
        )
        self.assertIn("Недостаточно прав", denied_model.errors[0].message)
        models = run("{ scoreModels { id state } }", "head")
        self.assertEqual(models.data["scoreModels"], [])


def active_card_id() -> int:
    from shared.db import session

    with session("cards") as connection:
        row = connection.execute(
            "SELECT id FROM cards WHERE status = 'действует' ORDER BY id LIMIT 1"
        ).fetchone()
        if row is not None:
            return int(row[0])
        new_id = connection.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM cards").fetchone()[0]
        connection.execute(
            """
            INSERT INTO cards (
                id, client_id, holder_id, masked_pan, expiry, card_type, payment_system, status
            ) VALUES (?, 1, 1, '2200****3333', '12/28', 'дебетовая', 'БЕЛКАРТ', 'действует')
            """,
            (new_id,),
        )
        return int(new_id)


class ZzFixesTest(unittest.TestCase):
    def test_rule_parameters_are_checked_before_save_and_approval(self) -> None:
        without_condition = run(
            """
            mutation {
              draftRule(condition: "подозрительный получатель", scoreWeight: 30, incidentIds: [1]) { id }
            }
            """,
            "analyst",
        )
        self.assertIsNotNone(without_condition.errors)
        self.assertIn("машинно-обрабатываемое условие", without_condition.errors[0].message)
        bad_amount = run(
            """
            mutation {
              draftRule(
                condition: "сумма от abc"
                scoreWeight: 30
                incidentIds: [1]
                minAmount: "abc"
                amountCurrency: "BYN"
              ) { id }
            }
            """,
            "analyst",
        )
        self.assertIsNotNone(bad_amount.errors)
        self.assertIn("числом", bad_amount.errors[0].message)
        from services.risk.store import save_rule

        stored = save_rule("только текст", 25, 2, "2026-04-01T00:00:00", None, None, None, None, [1])
        rejected = run(
            "mutation { decideRule(ruleId: %d, approved: true) { state } }" % stored.id,
            "head",
        )
        self.assertIsNotNone(rejected.errors)
        self.assertIn("машинно-обрабатываемое условие", rejected.errors[0].message)
        declined = run(
            "mutation { decideRule(ruleId: %d, approved: false) { state } }" % stored.id,
            "head",
        )
        self.assertIsNone(declined.errors, declined.errors)
        self.assertEqual(declined.data["decideRule"]["state"], "отклонено")

    def test_auth_refusal_is_not_passed_and_operation_is_finished(self) -> None:
        card_id = active_card_id()
        created = run(
            """
            mutation {
              receiveOperation(
                cardId: %d
                channelCode: "internet"
                countryCode: "BY"
                amount: "12.00"
                currency: "BYN"
                recipient: "Отказ аутентификации"
                limitChecked: true
                authMode: "отказ"
                authResult: "отказ"
              ) { id score recommendation }
            }
            """
            % card_id
        )
        self.assertIsNone(created.errors, created.errors)
        card = created.data["receiveOperation"]
        self.assertEqual(card["recommendation"], "отклонение")
        self.assertGreaterEqual(card["score"], 80)
        queue = run('{ incidentQueue(search: "Отказ аутентификации") { id recommendation } }', "operator")
        self.assertIsNone(queue.errors, queue.errors)
        self.assertEqual(queue.data["incidentQueue"][0]["recommendation"], "отклонение")

    def test_release_is_allowed_only_for_suspension(self) -> None:
        card_id = active_card_id()
        drafted = run(
            """
            mutation {
              draftRule(
                condition: "категория продуктов"
                scoreWeight: 40
                incidentIds: [1]
                categoryCode: "5411"
              ) { id }
            }
            """,
            "analyst",
        )
        self.assertIsNone(drafted.errors, drafted.errors)
        rule_id = drafted.data["draftRule"]["id"]
        approved = run(
            "mutation { decideRule(ruleId: %d, approved: true) { state } }" % rule_id,
            "head",
        )
        self.assertIsNone(approved.errors, approved.errors)
        suspended = run(
            """
            mutation {
              receiveOperation(
                cardId: %d
                channelCode: "pos"
                countryCode: "BY"
                categoryCode: "5411"
                amount: "15.00"
                currency: "BYN"
                recipient: "Снятие приостановки"
                limitChecked: true
              ) { score recommendation }
            }
            """
            % card_id
        )
        self.assertEqual(suspended.data["receiveOperation"]["score"], 40)
        self.assertEqual(suspended.data["receiveOperation"]["recommendation"], "приостановка")
        queue = run('{ incidentQueue(search: "Снятие приостановки") { id } }', "operator")
        incident_id = queue.data["incidentQueue"][0]["id"]
        released = run(
            "mutation { releaseSuspension(incidentId: %d, comment: \"ложная приостановка\") { status } }" % incident_id,
            "operator",
        )
        self.assertIsNone(released.errors, released.errors)
        self.assertEqual(released.data["releaseSuspension"]["status"], "ложное срабатывание")
        refused = run(
            """
            mutation {
              receiveOperation(
                cardId: %d
                channelCode: "internet"
                countryCode: "BY"
                amount: "16.00"
                currency: "BYN"
                recipient: "Отклонение не снимается"
                limitChecked: true
                authMode: "отказ"
                authResult: "отказ"
              ) { recommendation }
            }
            """
            % card_id
        )
        self.assertEqual(refused.data["receiveOperation"]["recommendation"], "отклонение")
        declined = run('{ incidentQueue(search: "Отклонение не снимается") { id } }', "operator")
        denied = run(
            "mutation { releaseSuspension(incidentId: %d, comment: \"хочу снять\") { id } }"
            % declined.data["incidentQueue"][0]["id"],
            "operator",
        )
        self.assertIsNotNone(denied.errors)
        self.assertIn("приостановка", denied.errors[0].message)

    def test_score_above_limit_is_saved_with_the_operation(self) -> None:
        card_id = active_card_id()
        for weight in (60, 50):
            drafted = run(
                """
                mutation {
                  draftRule(
                    condition: "сумма от 1 BYN вне Беларуси, вклад %d"
                    scoreWeight: %d
                    incidentIds: [1]
                    minAmount: "1"
                    amountCurrency: "BYN"
                    countryNot: "BY"
                  ) { id }
                }
                """
                % (weight, weight),
                "analyst",
            )
            self.assertIsNone(drafted.errors, drafted.errors)
            approved = run(
                "mutation { decideRule(ruleId: %d, approved: true) { state } }" % drafted.data["draftRule"]["id"],
                "head",
            )
            self.assertIsNone(approved.errors, approved.errors)
        created = run(
            """
            mutation {
              receiveOperation(
                cardId: %d
                channelCode: "pos"
                countryCode: "PL"
                amount: "21.00"
                currency: "BYN"
                recipient: "Сумма весов больше ста"
                limitChecked: true
              ) { id score recommendation }
            }
            """
            % card_id
        )
        self.assertIsNone(created.errors, created.errors)
        card = created.data["receiveOperation"]
        self.assertEqual(card["score"], 100)
        self.assertEqual(card["recommendation"], "отклонение")
        queue = run('{ incidentQueue(search: "Сумма весов больше ста") { id score } }', "analyst")
        self.assertEqual(queue.data["incidentQueue"][0]["score"], 100)

    def test_last_administrator_keeps_the_role(self) -> None:
        denied = run(
            """
            mutation {
              updateStaff(userId: 4, role: "оператор", fullName: "Гриб Алексей") { role }
            }
            """,
            "admin",
        )
        self.assertIsNotNone(denied.errors)
        self.assertIn("единственной учётной записи администратора", denied.errors[0].message)
        staff = run("{ staff { id role } }", "admin")
        admin = next(item for item in staff.data["staff"] if item["id"] == 4)
        self.assertEqual(admin["role"], "администратор")

    def test_contour_hides_private_data(self) -> None:
        denied = run("{ intakeForm { cards { id } } }", contour=False)
        self.assertIsNotNone(denied.errors)
        self.assertIn("не подтверждён", denied.errors[0].message)
        blocked = run(
            """
            mutation {
              receiveOperation(
                cardId: 1
                channelCode: "pos"
                countryCode: "BY"
                amount: "1.00"
                currency: "BYN"
                recipient: "без контура"
                limitChecked: true
              ) { recommendation }
            }
            """,
            contour=False,
        )
        self.assertIsNotNone(blocked.errors)
        self.assertIn("не подтверждён", blocked.errors[0].message)
        form = run("{ intakeForm { cards { id maskedPan status } } }")
        self.assertIsNone(form.errors, form.errors)
        self.assertNotIn("holder", str(form.data).lower())
        leaked = run("{ intakeForm { cards { holderName } } }")
        self.assertIsNotNone(leaked.errors)

    def test_password_uses_a_private_salt(self) -> None:
        import hashlib

        from services.access import passwords
        from shared.db import session

        first = passwords.hash_password("secret")
        second = passwords.hash_password("secret")
        self.assertNotEqual(first, second)
        self.assertTrue(passwords.verify_password("secret", first))
        self.assertFalse(passwords.verify_password("other", first))
        digest = hashlib.sha256(b"legacy-pass").hexdigest()
        with session("access") as connection:
            connection.execute(
                """
                INSERT INTO users (id, login, password_hash, role, status, full_name)
                VALUES (50, 'legacy', ?, 'оператор', 'действует', 'Старый Хеш')
                """,
                (digest,),
            )
        logged = run('mutation { login(userLogin: "legacy", password: "legacy-pass") { user { id } } }')
        self.assertIsNone(logged.errors, logged.errors)
        with session("access") as connection:
            stored = connection.execute("SELECT password_hash FROM users WHERE id = 50").fetchone()[0]
        self.assertTrue(stored.startswith("scrypt$"))
        self.assertNotEqual(stored, digest)
        self.assertNotIn("legacy-pass", stored)

    def test_grpc_rejects_a_spoofed_actor(self) -> None:
        import grpc

        from graphql_api.clients.grpc_clients import GrpcIncidentsClient
        from grpc_gen import monitoring_pb2 as pb
        from grpc_gen import monitoring_pb2_grpc as rpc
        from shared.call_context import staff_token
        from shared.errors import BusinessError

        channel = grpc.insecure_channel(os.environ["INCIDENTS_ADDR"])
        stub = rpc.IncidentsServiceStub(channel)
        with self.assertRaises(grpc.RpcError) as caught:
            stub.ListIncidents(pb.Void(), timeout=5)
        self.assertEqual(caught.exception.code(), grpc.StatusCode.UNAUTHENTICATED)
        staff_token.set(token_for("operator"))
        try:
            with self.assertRaises(BusinessError) as rejected:
                GrpcIncidentsClient().release(
                    incident_id=1,
                    user_id=3,
                    actor_role="руководитель",
                    comment="подмена",
                    amount="1.00",
                    amount_currency="BYN",
                    threshold_amount="200.00",
                    threshold_currency="BYN",
                    recommendation="приостановка",
                )
        finally:
            staff_token.set(None)
        self.assertIn("не совпадает", str(rejected.exception))

    def test_zz_logout_drops_the_request_user(self) -> None:
        issued = run('mutation { login(userLogin: "head", password: "head") { token } }')
        self.assertIsNone(issued.errors, issued.errors)
        result = schema.execute_sync(
            """
            mutation {
              logout { message }
              setThreshold(amount: "10.00", currency: "BYN") { message }
            }
            """,
            context_value=build_context(f"Bearer {issued.data['login']['token']}", os.environ["CONTOUR_TOKEN"]),
        )
        self.assertEqual(result.data["logout"]["message"], "Сессия завершена")
        self.assertIsNone(result.data["setThreshold"])
        self.assertIn("Войдите снова", result.errors[0].message)

    def test_failed_publish_does_not_keep_the_operation(self) -> None:
        from unittest.mock import patch

        from services.operations.service import register_operation
        from shared.db import session
        from shared.errors import BusinessError

        card_id = active_card_id()
        with session("operations") as connection:
            before = connection.execute("SELECT COUNT(*) FROM operations").fetchone()[0]
        with patch(
            "services.operations.service.publish_event",
            side_effect=BusinessError("Событие не доставлено в брокер"),
        ):
            with self.assertRaises(BusinessError) as caught:
                register_operation(
                    card_id,
                    "pos",
                    "BY",
                    None,
                    "3.00",
                    "BYN",
                    "Сбой публикации",
                    True,
                )
        self.assertIn("не доставлено", str(caught.exception))
        with session("operations") as connection:
            after = connection.execute("SELECT COUNT(*) FROM operations").fetchone()[0]
        self.assertEqual(before, after)

    def test_block_rejects_a_missing_incident(self) -> None:
        import grpc

        from graphql_api.clients.grpc_clients import GrpcCardsClient
        from grpc_gen import monitoring_pb2 as pb
        from grpc_gen import monitoring_pb2_grpc as rpc
        from shared.call_context import staff_token
        from shared.errors import NotFoundError

        channel = grpc.insecure_channel(os.environ["CARDS_ADDR"])
        stub = rpc.CardsServiceStub(channel)
        with self.assertRaises(grpc.RpcError) as anonymous:
            stub.BlockCard(
                pb.BlockCardRequest(card_id=1, incident_id=1, decision_id=1, user_id=0, reason="нет полномочий"),
                metadata=(("x-service-token", os.environ["GRPC_SERVICE_TOKEN"]),),
                timeout=5,
            )
        self.assertEqual(anonymous.exception.code(), grpc.StatusCode.UNAUTHENTICATED)
        staff_token.set(token_for("analyst"))
        try:
            with self.assertRaises(NotFoundError) as missing:
                GrpcCardsClient().block_card(1, 99999, 1, 2, "подмена")
        finally:
            staff_token.set(None)
        self.assertIn("не найден", str(missing.exception))

    def test_kafka_confirms_only_a_handled_message(self) -> None:
        from types import SimpleNamespace

        from shared.kafka_bus import deliver

        class FakeConsumer:
            def __init__(self) -> None:
                self.committed = 0
                self.sought: list[int] = []

            def commit(self) -> None:
                self.committed += 1

            def seek(self, partition, offset: int) -> None:
                del partition
                self.sought.append(offset)

        consumer = FakeConsumer()
        message = SimpleNamespace(offset=7, value={"event_id": "a"})
        self.assertTrue(deliver(consumer, "tp", message, lambda payload: None))
        self.assertEqual(consumer.committed, 1)

        def fail(payload) -> None:
            del payload
            raise RuntimeError("сбой обработки")

        self.assertFalse(deliver(consumer, "tp", message, fail))
        self.assertEqual(consumer.committed, 1)
        self.assertEqual(consumer.sought, [7])


if __name__ == "__main__":
    unittest.main()
