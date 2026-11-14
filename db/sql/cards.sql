-- Сервис карточек. Полный номер не хранится: в masked_pan обязательна маска.
-- incident_id, decision_id и user_id ссылаются на другие базы и внешним ключом здесь не связаны.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0)
);

CREATE TABLE IF NOT EXISTS holders (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    full_name TEXT NOT NULL CHECK (length(trim(full_name)) > 0)
);

CREATE TABLE IF NOT EXISTS cards (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    holder_id INTEGER NOT NULL REFERENCES holders(id),
    masked_pan TEXT NOT NULL CHECK (
        instr(masked_pan, '*') > 0
        AND length(masked_pan) BETWEEN 8 AND 19
    ),
    expiry TEXT NOT NULL CHECK (length(trim(expiry)) > 0),
    card_type TEXT NOT NULL CHECK (card_type IN ('дебетовая', 'кредитная')),
    payment_system TEXT NOT NULL CHECK (length(trim(payment_system)) > 0),
    status TEXT NOT NULL CHECK (status IN ('действует', 'заблокирована'))
);

CREATE TABLE IF NOT EXISTS blocks (
    id INTEGER PRIMARY KEY,
    card_id INTEGER NOT NULL REFERENCES cards(id),
    incident_id INTEGER NOT NULL,
    decision_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    reason TEXT NOT NULL CHECK (length(trim(reason)) > 0),
    blocked_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_holders_client ON holders(client_id);
CREATE INDEX IF NOT EXISTS idx_cards_holder ON cards(holder_id);
CREATE INDEX IF NOT EXISTS idx_blocks_card ON blocks(card_id);

CREATE TRIGGER IF NOT EXISTS cards_holder_same_client
BEFORE INSERT ON cards
FOR EACH ROW
WHEN (SELECT client_id FROM holders WHERE id = NEW.holder_id) IS NOT NEW.client_id
BEGIN
    SELECT RAISE(ABORT, 'Держатель не принадлежит клиенту');
END;
