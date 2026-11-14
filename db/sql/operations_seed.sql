INSERT INTO channels (id, code, name) VALUES
    (1, 'internet', 'интернет'),
    (2, 'pos', 'терминал'),
    (3, 'atm', 'банкомат'),
    (4, 'transfer', 'перевод');
INSERT INTO countries (id, code, name) VALUES
    (1, 'BY', 'Беларусь'),
    (2, 'PL', 'Польша');
INSERT INTO categories (id, code, name) VALUES
    (1, '5411', 'продукты'),
    (2, '7995', 'азартные игры');
INSERT INTO auth_requests (
    id, card_id, amount, currency, mode, result, device_summary, merchant_summary, external_verdict, created_at
) VALUES (
    1, 1, '86.40', 'BYN', 'frictionless', 'успех',
    'браузер Chrome, устройство уже встречалось',
    'учётная запись магазина старше года',
    'низкий риск платёжной системы',
    '2026-03-11T09:40:00'
);
INSERT INTO operations (
    id, card_id, auth_request_id, channel_id, country_id, category_id,
    amount, currency, recipient, limit_checked, created_at
) VALUES
    (1, 1, 1, 1, 1, 1, '86.40', 'BYN', 'Магазин «Соседи»', 1, '2026-03-11T09:40:12'),
    (2, 2, NULL, 3, 2, NULL, '500.00', 'BYN', 'Банкомат, Варшава', 1, '2026-03-12T10:02:00');
