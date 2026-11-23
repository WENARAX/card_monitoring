import hashlib
import hmac
import json

from db.scripts import read_sql
from shared.db import session
from shared.errors import BusinessError, NotFoundError

from .models import AuditRecord, User

SERVICE = "access"
SCHEMA = read_sql("access.sql")
SEED = read_sql("access_seed.sql")
_PLACEHOLDER = "sha256:not-a-password"
_DEMO = {
    "operator": hashlib.sha256(b"operator").hexdigest(),
    "analyst": hashlib.sha256(b"analyst").hexdigest(),
    "head": hashlib.sha256(b"head").hexdigest(),
    "admin": hashlib.sha256(b"admin").hexdigest(),
}


def ensure() -> None:
    with session(SERVICE) as connection:
        connection.executescript(SCHEMA)
        count = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count == 0:
            connection.executescript(SEED)
        else:
            for login, digest in _DEMO.items():
                connection.execute(
                    """
                    UPDATE users
                    SET password_hash = ?
                    WHERE login = ? AND password_hash = ?
                    """,
                    (digest, login, _PLACEHOLDER),
                )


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


_USER_COLUMNS = "id, login, role, status, full_name"


def list_users() -> list[User]:
    return [User(**dict(row)) for row in _all(f"SELECT {_USER_COLUMNS} FROM users ORDER BY id")]


def authenticate(login: str, password_hash: str) -> User:
    ensure()
    with session(SERVICE) as connection:
        row = connection.execute(
            f"SELECT {_USER_COLUMNS}, password_hash FROM users WHERE login = ?",
            (login.strip(),),
        ).fetchone()
    stored = "" if row is None else row["password_hash"]
    if row is None or len(stored) != len(password_hash) or not hmac.compare_digest(stored, password_hash):
        raise BusinessError("Неверный логин или пароль")
    if row["status"] != "действует":
        raise BusinessError("Учётная запись отключена")
    data = dict(row)
    data.pop("password_hash")
    return User(**data)


def get_user(user_id: int) -> User:
    row = _one(
        f"SELECT {_USER_COLUMNS} FROM users WHERE id = ?",
        (user_id,),
        f"Пользователь {user_id} не найден",
    )
    return User(**dict(row))


def count_active(role: str) -> int:
    ensure()
    with session(SERVICE) as connection:
        return connection.execute(
            "SELECT COUNT(*) FROM users WHERE role = ? AND status = 'действует'",
            (role,),
        ).fetchone()[0]


def insert_user(login: str, password_hash: str, role: str, status: str, full_name: str) -> User:
    with session(SERVICE) as connection:
        taken = connection.execute("SELECT id FROM users WHERE login = ?", (login,)).fetchone()
        if taken is not None:
            raise BusinessError("Логин уже есть")
        new_id = connection.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM users").fetchone()[0]
        connection.execute(
            """
            INSERT INTO users (id, login, password_hash, role, status, full_name)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (new_id, login, password_hash, role, status, full_name),
        )
    return get_user(new_id)


def update_user(user_id: int, role: str, full_name: str) -> User:
    get_user(user_id)
    with session(SERVICE) as connection:
        connection.execute(
            "UPDATE users SET role = ?, full_name = ? WHERE id = ?",
            (role, full_name, user_id),
        )
    return get_user(user_id)


def set_status(user_id: int, status: str) -> User:
    get_user(user_id)
    with session(SERVICE) as connection:
        connection.execute("UPDATE users SET status = ? WHERE id = ?", (status, user_id))
    return get_user(user_id)


def insert_audit(user_id: int, action: str, object_type: str, object_id: int, created_at: str) -> AuditRecord:
    with session(SERVICE) as connection:
        new_id = connection.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM audit_records").fetchone()[0]
        connection.execute(
            """
            INSERT INTO audit_records (id, user_id, action, object_type, object_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (new_id, user_id, action, object_type, object_id, created_at),
        )
        row = connection.execute("SELECT * FROM audit_records WHERE id = ?", (new_id,)).fetchone()
    return AuditRecord(**dict(row))


def insert_inbox(event: dict) -> None:
    ensure()
    with session(SERVICE) as connection:
        exists = connection.execute(
            "SELECT id FROM inbox_events WHERE event_id = ?",
            (event["event_id"],),
        ).fetchone()
        if exists is not None:
            return
        new_id = connection.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM inbox_events").fetchone()[0]
        connection.execute(
            """
            INSERT INTO inbox_events (id, event_id, event_type, object_type, object_id, payload, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_id,
                event["event_id"],
                event["event_type"],
                event["object_type"],
                int(event["object_id"]),
                json.dumps(event, ensure_ascii=False),
                event["created_at"],
            ),
        )


def has_inbox(event_type: str, object_id: int) -> bool:
    ensure()
    with session(SERVICE) as connection:
        row = connection.execute(
            "SELECT id FROM inbox_events WHERE event_type = ? AND object_id = ?",
            (event_type, object_id),
        ).fetchone()
    return row is not None


def list_audit(user_id: int | None = None) -> list[AuditRecord]:
    if user_id is None:
        rows = _all("SELECT * FROM audit_records ORDER BY id")
    else:
        rows = _all("SELECT * FROM audit_records WHERE user_id = ? ORDER BY id", (user_id,))
    return [AuditRecord(**dict(row)) for row in rows]
