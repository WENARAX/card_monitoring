-- Сервис операций и справочников.
-- card_id ссылается на карточку в базе cards. Общего файла SQLite у сервисов нет.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS channels (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE CHECK (length(trim(code)) > 0),
    name TEXT NOT NULL CHECK (length(trim(name)) > 0)
);

CREATE TABLE IF NOT EXISTS countries (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE CHECK (length(trim(code)) > 0),
    name TEXT NOT NULL CHECK (length(trim(name)) > 0)
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE CHECK (length(trim(code)) > 0),
    name TEXT NOT NULL CHECK (length(trim(name)) > 0)
);

CREATE TABLE IF NOT EXISTS auth_requests (
    id INTEGER PRIMARY KEY,
    card_id INTEGER NOT NULL,
    amount TEXT NOT NULL CHECK (length(trim(amount)) > 0),
    currency TEXT NOT NULL CHECK (length(trim(currency)) > 0),
    mode TEXT NOT NULL CHECK (mode IN ('frictionless', 'challenge', 'отказ')),
    result TEXT NOT NULL CHECK (length(trim(result)) > 0),
    device_summary TEXT NOT NULL,
    merchant_summary TEXT NOT NULL,
    external_verdict TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS operations (
    id INTEGER PRIMARY KEY,
    card_id INTEGER NOT NULL,
    auth_request_id INTEGER REFERENCES auth_requests(id),
    channel_id INTEGER NOT NULL REFERENCES channels(id),
    country_id INTEGER NOT NULL REFERENCES countries(id),
    category_id INTEGER REFERENCES categories(id),
    amount TEXT NOT NULL CHECK (length(trim(amount)) > 0),
    currency TEXT NOT NULL CHECK (length(trim(currency)) > 0),
    recipient TEXT NOT NULL CHECK (length(trim(recipient)) > 0),
    limit_checked INTEGER NOT NULL CHECK (limit_checked IN (0, 1)),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_operations_card ON operations(card_id);
CREATE INDEX IF NOT EXISTS idx_operations_auth ON operations(auth_request_id);
CREATE INDEX IF NOT EXISTS idx_auth_requests_card ON auth_requests(card_id);
