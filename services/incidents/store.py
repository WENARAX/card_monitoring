from db.scripts import read_sql
from shared.db import session
from shared.errors import BusinessError, NotFoundError

from .models import Decision, Incident

SERVICE = "incidents"
SCHEMA = read_sql("incidents.sql")
SEED = read_sql("incidents_seed.sql")


def ensure() -> None:
    with session(SERVICE) as connection:
        connection.executescript(SCHEMA)
        count = connection.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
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


def list_incidents() -> list[Incident]:
    return [Incident(**dict(row)) for row in _all("SELECT * FROM incidents ORDER BY id")]


def get_incident(incident_id: int) -> Incident:
    row = _one(
        "SELECT * FROM incidents WHERE id = ?",
        (incident_id,),
        f"Инцидент {incident_id} не найден",
    )
    return Incident(**dict(row))


def list_decisions(incident_id: int) -> list[Decision]:
    rows = _all(
        "SELECT * FROM decisions WHERE incident_id = ? ORDER BY id",
        (incident_id,),
    )
    return [Decision(**dict(row)) for row in rows]


def get_decision(decision_id: int) -> Decision:
    row = _one(
        "SELECT * FROM decisions WHERE id = ?",
        (decision_id,),
        f"Решение {decision_id} не найдено",
    )
    return Decision(**dict(row))


def find_by_assessment(assessment_id: int) -> Incident | None:
    ensure()
    with session(SERVICE) as connection:
        row = connection.execute(
            "SELECT * FROM incidents WHERE assessment_id = ?",
            (assessment_id,),
        ).fetchone()
    if row is None:
        return None
    return Incident(**dict(row))


def insert_incident(assessment_id: int, detected_at: str, before_commit=None) -> Incident:
    with session(SERVICE) as connection:
        existing = connection.execute(
            "SELECT id FROM incidents WHERE assessment_id = ?",
            (assessment_id,),
        ).fetchone()
        if existing is not None:
            raise BusinessError("Инцидент по этой оценке уже открыт")
        new_id = connection.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM incidents").fetchone()[0]
        connection.execute(
            "INSERT INTO incidents (id, assessment_id, status, detected_at) VALUES (?, ?, 'открыт', ?)",
            (new_id, assessment_id, detected_at),
        )
        if before_commit is not None:
            before_commit(new_id)
    return get_incident(new_id)


def insert_decision(incident_id: int, user_id: int, outcome: str, comment: str, created_at: str, before_commit=None) -> Decision:
    with session(SERVICE) as connection:
        new_id = connection.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM decisions").fetchone()[0]
        connection.execute(
            """
            INSERT INTO decisions (id, incident_id, user_id, outcome, comment, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (new_id, incident_id, user_id, outcome, comment, created_at),
        )
        connection.execute("UPDATE incidents SET status = ? WHERE id = ?", (outcome, incident_id))
        if before_commit is not None:
            before_commit(new_id)
    return get_decision(new_id)
