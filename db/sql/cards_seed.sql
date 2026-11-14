INSERT INTO clients (id, name) VALUES
    (1, 'ОАО «Торгсервис»');
INSERT INTO holders (id, client_id, full_name) VALUES
    (1, 1, 'Иванов Иван Иванович'),
    (2, 1, 'Петрова Анна Сергеевна');
INSERT INTO cards (id, client_id, holder_id, masked_pan, expiry, card_type, payment_system, status) VALUES
    (1, 1, 1, '2200********1234', '2028-11', 'дебетовая', 'БЕЛКАРТ', 'действует'),
    (2, 1, 2, '9112********5678', '2027-04', 'кредитная', 'Visa', 'заблокирована');
INSERT INTO blocks (id, card_id, incident_id, decision_id, user_id, reason, blocked_at) VALUES
    (1, 2, 1, 1, 2, 'подтверждённое мошенничество', '2026-03-12T10:15:00');
