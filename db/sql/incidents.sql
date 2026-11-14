-- Сервис инцидентов. assessment_id и user_id ссылаются на базы risk и access.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY,
    assessment_id INTEGER NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK (
        status IN ('открыт', 'ложное срабатывание', 'подтверждённое мошенничество', 'запрос сведений')
    ),
    detected_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY,
    incident_id INTEGER NOT NULL REFERENCES incidents(id),
    user_id INTEGER NOT NULL,
    outcome TEXT NOT NULL CHECK (
        outcome IN ('ложное срабатывание', 'подтверждённое мошенничество', 'запрос сведений')
    ),
    comment TEXT NOT NULL CHECK (length(trim(comment)) > 0),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_decisions_incident ON decisions(incident_id);
