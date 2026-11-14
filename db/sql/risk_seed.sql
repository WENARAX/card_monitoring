INSERT INTO rules (
    id, condition, score_weight, state, author_id, approver_id, created_at, decided_at,
    min_amount, amount_currency, country_not, category_code
) VALUES
    (1, 'сумма от 400 BYN и страна не Беларусь', 40, 'действует', 2, 3, '2026-02-01T12:00:00', '2026-02-02T09:00:00', '400', 'BYN', 'BY', NULL),
    (2, 'категория получателя 7995', 60, 'проект', 2, NULL, '2026-03-12T11:00:00', NULL, NULL, NULL, NULL, '7995');
INSERT INTO assessments (id, subject_type, subject_id, score, recommendation, created_at) VALUES
    (1, 'запрос аутентификации', 1, 12, 'frictionless', '2026-03-11T09:40:01'),
    (2, 'операция', 1, 18, 'пропуск', '2026-03-11T09:40:12'),
    (3, 'операция', 2, 81, 'приостановка', '2026-03-12T10:02:01');
INSERT INTO rule_hits (id, rule_id, assessment_id, weight) VALUES
    (1, 1, 3, 40);
INSERT INTO thresholds (id, amount, currency, user_id, set_at) VALUES
    (1, '200.00', 'BYN', 3, '2026-01-15T08:00:00');
