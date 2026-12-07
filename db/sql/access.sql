-- Сервис доступа. В password_hash лежит scrypt с индивидуальной солью, само значение пароля не хранится.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    login TEXT NOT NULL UNIQUE CHECK (length(trim(login)) > 0),
    password_hash TEXT NOT NULL CHECK (length(password_hash) >= 64),
    role TEXT NOT NULL CHECK (role IN ('оператор', 'аналитик', 'руководитель', 'администратор')),
    status TEXT NOT NULL CHECK (status IN ('действует', 'отключена')),
    full_name TEXT NOT NULL CHECK (length(trim(full_name)) > 0)
);

CREATE TABLE IF NOT EXISTS audit_records (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    action TEXT NOT NULL CHECK (length(trim(action)) > 0),
    object_type TEXT NOT NULL CHECK (length(trim(object_type)) > 0),
    object_id INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_records(user_id);

CREATE TABLE IF NOT EXISTS inbox_events (
    id INTEGER PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE,
    event_type TEXT NOT NULL,
    object_type TEXT NOT NULL,
    object_id INTEGER NOT NULL,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
