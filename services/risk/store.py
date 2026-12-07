from db.scripts import read_sql
from shared.db import session
from shared.errors import BusinessError, NotFoundError

from .models import Assessment, Rule, RuleHit, Threshold

SERVICE = "risk"
SCHEMA = read_sql("risk.sql")
SEED = read_sql("risk_seed.sql")


def _migrate(connection) -> None:
    columns = {row[1] for row in connection.execute("PRAGMA table_info(rules)")}
    for name in ("min_amount", "amount_currency", "country_not", "category_code"):
        if name not in columns:
            connection.execute(f"ALTER TABLE rules ADD COLUMN {name} TEXT")
    connection.execute(
        """
        UPDATE rules
        SET min_amount = '400', amount_currency = 'BYN', country_not = 'BY'
        WHERE id = 1 AND min_amount IS NULL
        """
    )
    connection.execute(
        "UPDATE rules SET category_code = '7995' WHERE id = 2 AND category_code IS NULL"
    )
    assessment_columns = {row[1] for row in connection.execute("PRAGMA table_info(assessments)")}
    if "score_source" not in assessment_columns:
        connection.execute("ALTER TABLE assessments ADD COLUMN score_source TEXT NOT NULL DEFAULT 'правила'")
    if "model_id" not in assessment_columns:
        connection.execute("ALTER TABLE assessments ADD COLUMN model_id INTEGER")
    if "features_json" not in assessment_columns:
        connection.execute("ALTER TABLE assessments ADD COLUMN features_json TEXT NOT NULL DEFAULT ''")


def ensure() -> None:
    with session(SERVICE) as connection:
        connection.executescript(SCHEMA)
        _migrate(connection)
        count = connection.execute("SELECT COUNT(*) FROM rules").fetchone()[0]
        if count == 0:
            connection.executescript(SEED)


def _one(sql: str, params: tuple, message: str):
    ensure()
    with session(SERVICE) as connection:
        row = connection.execute(sql, params).fetchone()
    if row is None:
        raise NotFoundError(message)
    return row


def _all(sql: str, params: tuple = ()):
    ensure()
    with session(SERVICE) as connection:
        return connection.execute(sql, params).fetchall()


def list_rules() -> list[Rule]:
    return [Rule(**dict(row)) for row in _all("SELECT * FROM rules ORDER BY id")]


def get_rule(rule_id: int) -> Rule:
    row = _one("SELECT * FROM rules WHERE id = ?", (rule_id,), f"Правило {rule_id} не найдено")
    return Rule(**dict(row))


def list_assessments() -> list[Assessment]:
    return [Assessment(**dict(row)) for row in _all("SELECT * FROM assessments ORDER BY id")]


def get_assessment(assessment_id: int) -> Assessment:
    row = _one(
        "SELECT * FROM assessments WHERE id = ?",
        (assessment_id,),
        f"Оценка риска {assessment_id} не найдена",
    )
    return Assessment(**dict(row))


def find_assessment(subject_type: str, subject_id: int) -> Assessment | None:
    ensure()
    with session(SERVICE) as connection:
        row = connection.execute(
            "SELECT * FROM assessments WHERE subject_type = ? AND subject_id = ?",
            (subject_type, subject_id),
        ).fetchone()
    if row is None:
        return None
    return Assessment(**dict(row))


def list_hits(assessment_id: int) -> list[RuleHit]:
    rows = _all(
        "SELECT * FROM rule_hits WHERE assessment_id = ? ORDER BY id",
        (assessment_id,),
    )
    return [RuleHit(**dict(row)) for row in rows]


def current_threshold() -> Threshold:
    row = _one(
        "SELECT * FROM thresholds ORDER BY set_at DESC, id DESC LIMIT 1",
        (),
        "Порог оператора не задан",
    )
    return Threshold(**dict(row))


def _next(connection, table: str) -> int:
    return connection.execute(f"SELECT COALESCE(MAX(id), 0) + 1 FROM {table}").fetchone()[0]


def save_assessment(subject_type: str, subject_id: int, score: int, recommendation: str, created_at: str, hits: list[tuple[int, int]], score_source: str = "правила", model_id: int | None = None, features_json: str = "", before_commit=None) -> Assessment:
    with session(SERVICE) as connection:
        existing = connection.execute(
            "SELECT id FROM assessments WHERE subject_type = ? AND subject_id = ?",
            (subject_type, subject_id),
        ).fetchone()
        if existing is not None:
            raise BusinessError("Оценка для этого объекта уже выполнена")
        new_id = _next(connection, "assessments")
        connection.execute(
            """
            INSERT INTO assessments (
                id, subject_type, subject_id, score, recommendation, created_at,
                score_source, model_id, features_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (new_id, subject_type, subject_id, score, recommendation, created_at, score_source, model_id, features_json),
        )
        for rule_id, weight in hits:
            hit_id = _next(connection, "rule_hits")
            connection.execute(
                "INSERT INTO rule_hits (id, rule_id, assessment_id, weight) VALUES (?, ?, ?, ?)",
                (hit_id, rule_id, new_id, weight),
            )
        if before_commit is not None:
            before_commit(new_id)
    return get_assessment(new_id)


def save_rule(condition: str, score_weight: int, author_id: int, created_at: str, min_amount: str | None, amount_currency: str | None, country_not: str | None, category_code: str | None, incident_ids: list[int]) -> Rule:
    with session(SERVICE) as connection:
        new_id = _next(connection, "rules")
        connection.execute(
            """
            INSERT INTO rules (
                id, condition, score_weight, state, author_id, approver_id, created_at, decided_at,
                min_amount, amount_currency, country_not, category_code
            ) VALUES (?, ?, ?, 'проект', ?, NULL, ?, NULL, ?, ?, ?, ?)
            """,
            (new_id, condition, score_weight, author_id, created_at, min_amount, amount_currency, country_not, category_code),
        )
        for incident_id in incident_ids:
            basis_id = _next(connection, "rule_basis")
            connection.execute(
                "INSERT INTO rule_basis (id, rule_id, incident_id) VALUES (?, ?, ?)",
                (basis_id, new_id, incident_id),
            )
    return get_rule(new_id)


def update_rule_state(rule_id: int, state: str, approver_id: int, decided_at: str, before_commit=None) -> Rule:
    with session(SERVICE) as connection:
        connection.execute(
            "UPDATE rules SET state = ?, approver_id = ?, decided_at = ? WHERE id = ?",
            (state, approver_id, decided_at, rule_id),
        )
        if before_commit is not None:
            before_commit(rule_id)
    return get_rule(rule_id)


def save_threshold(amount: str, currency: str, user_id: int, set_at: str) -> Threshold:
    with session(SERVICE) as connection:
        new_id = _next(connection, "thresholds")
        connection.execute(
            "INSERT INTO thresholds (id, amount, currency, user_id, set_at) VALUES (?, ?, ?, ?, ?)",
            (new_id, amount, currency, user_id, set_at),
        )
    return current_threshold()
