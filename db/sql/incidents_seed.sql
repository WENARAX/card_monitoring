INSERT INTO incidents (id, assessment_id, status, detected_at) VALUES
    (1, 3, 'подтверждённое мошенничество', '2026-03-12T10:02:01');
INSERT INTO decisions (id, incident_id, user_id, outcome, comment, created_at) VALUES
    (1, 1, 2, 'подтверждённое мошенничество', 'Снятие в нетипичной стране выше обычного профиля', '2026-03-12T10:15:00');
