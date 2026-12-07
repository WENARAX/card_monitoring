import json

from db.scripts import read_sql
from shared.db import session
from shared.errors import BusinessError, NotFoundError

from .models import AuditRecord, User
from .passwords import hash_password, legacy_sha256

SERVICE = "access"
SCHEMA = read_sql("access.sql")
SEED = read_sql("access_seed.sql")
_PLACEHOLDER = "sha256:not-a-password"
_DEMO = {
    "operator": legacy_sha256("operator"),
    "analyst": legacy_sha256("analyst"),
    "head": legacy_sha256("head"),
    "admin": legacy_sha256("admin"),
}


def _widen_password_hash(connection) -> None:
    row = connection.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'users'").fetchone()
    if row is None or "length(password_hash) = 64" not in row[0]:
        return
    connection.executescript(
        """
        PRAGMA foreign_keys = OFF;
        DROP TABLE IF EXISTS users_migrated;
        CREATE TABLE users_migrated (
            id INTEGER PRIMARY KEY,
            login TEXT NOT NULL UNIQUE CHECK (length(trim(login)) > 0),
            password_hash TEXT NOT NULL CHECK (length(password_hash) >= 64),
            role TEXT NOT NULL CHECK (role IN ('оператор', 'аналитик', 'руководитель', 'администратор')),
            status TEXT NOT NULL CHECK (status IN ('действует', 'отключена')),
            full_name TEXT NOT NULL CHECK (length(trim(full_name)) > 0)
        );
        INSERT INTO users_migrated (id, login, password_hash, role, status, full_name)
        SELECT id, login, password_hash, role, status, full_name FROM users;
        DROP TABLE users;
        ALTER TABLE users_migrated RENAME TO users;
        PRAGMA foreign_keys = ON;
        """
    )


def _upgrade_demo_hashes(connection) -> None:
    for login, legacy in _DEMO.items():
        row = connection.execute("SELECT id, password_hash FROM users WHERE login = ?", (login,)).fetchone()
        if row is None or row["password_hash"] not in {_PLACEHOLDER, legacy}:
            continue
        connection.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(login), row["id"]),
        )


def ensure() -> None:
    with session(SERVICE) as connection:
        connection.executescript(SCHEMA)
        _widen_password_hash(connection)
        count = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count == 0:
            connection.executescript(SEED)
        _upgrade_demo_hashes(connection)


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


def credentials(login: str):
    ensure()
    with session(SERVICE) as connection:
        return connection.execute(
            f"SELECT {_USER_COLUMNS}, password_hash FROM users WHERE login = ?",
            (login.strip(),),
        ).fetchone()


def set_password_hash(user_id: int, password_hash: str) -> None:
    with session(SERVICE) as connection:
        connection.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))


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
