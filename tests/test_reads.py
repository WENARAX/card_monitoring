import os

os.environ["REDIS_URL"] = "memory"
os.environ["JWT_SECRET"] = "test-secret"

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


def run(query: str, role: str | None = None):
    header = f"Bearer {token_for(role)}" if role else None
    return schema.execute_sync(query, context_value=build_context(header))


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
            self.assertEqual(len(connection.execute("SELECT password_hash FROM users").fetchone()[0]), 64)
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


if __name__ == "__main__":
    unittest.main()
