-- Сервис оценки риска. В расчёт попадают только правила в состоянии «действует».
-- author_id, approver_id, user_id и incident_id хранятся как ссылки на другие базы.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS rules (
    id INTEGER PRIMARY KEY,
    condition TEXT NOT NULL CHECK (length(trim(condition)) > 0),
    score_weight INTEGER NOT NULL CHECK (score_weight > 0),
    state TEXT NOT NULL CHECK (state IN ('проект', 'действует', 'отклонено')),
    author_id INTEGER NOT NULL,
    approver_id INTEGER,
    created_at TEXT NOT NULL,
    decided_at TEXT,
    min_amount TEXT,
    amount_currency TEXT,
    country_not TEXT,
    category_code TEXT
);

CREATE TABLE IF NOT EXISTS assessments (
    id INTEGER PRIMARY KEY,
    subject_type TEXT NOT NULL CHECK (subject_type IN ('операция', 'запрос аутентификации')),
    subject_id INTEGER NOT NULL,
    score INTEGER NOT NULL CHECK (score BETWEEN 0 AND 100),
    recommendation TEXT NOT NULL CHECK (
        recommendation IN ('frictionless', 'challenge', 'отказ', 'пропуск', 'приостановка', 'отклонение')
    ),
    created_at TEXT NOT NULL,
    score_source TEXT NOT NULL DEFAULT 'правила' CHECK (score_source IN ('правила', 'модель')),
    model_id INTEGER,
    features_json TEXT NOT NULL DEFAULT '',
    UNIQUE (subject_type, subject_id)
);

CREATE TABLE IF NOT EXISTS rule_hits (
    id INTEGER PRIMARY KEY,
    rule_id INTEGER NOT NULL REFERENCES rules(id),
    assessment_id INTEGER NOT NULL REFERENCES assessments(id),
    weight INTEGER NOT NULL CHECK (weight > 0)
);

CREATE TABLE IF NOT EXISTS thresholds (
    id INTEGER PRIMARY KEY,
    amount TEXT NOT NULL CHECK (length(trim(amount)) > 0),
    currency TEXT NOT NULL CHECK (length(trim(currency)) > 0),
    user_id INTEGER NOT NULL,
    set_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rule_basis (
    id INTEGER PRIMARY KEY,
    rule_id INTEGER NOT NULL REFERENCES rules(id),
    incident_id INTEGER NOT NULL,
    UNIQUE (rule_id, incident_id)
);

CREATE TABLE IF NOT EXISTS score_models (
    id INTEGER PRIMARY KEY,
    algorithm TEXT NOT NULL CHECK (length(trim(algorithm)) > 0),
    state TEXT NOT NULL CHECK (state IN ('проект', 'действует', 'архив')),
    sample_count INTEGER NOT NULL CHECK (sample_count > 0),
    created_at TEXT NOT NULL,
    artifact TEXT NOT NULL,
    author_id INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_rule_hits_assessment ON rule_hits(assessment_id);
CREATE INDEX IF NOT EXISTS idx_thresholds_set_at ON thresholds(set_at);
