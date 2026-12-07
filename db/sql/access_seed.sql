-- Начальные дайджесты заменяются на scrypt с солью при первом запуске Access Service.
INSERT INTO users (id, login, password_hash, role, status, full_name) VALUES
    (1, 'operator', '06e55b633481f7bb072957eabcf110c972e86691c3cfedabe088024bffe42f23', 'оператор', 'действует', 'Сидорова Мария'),
    (2, 'analyst', 'f44ceb062e35dfeea6ed7f8524d53bb0bff19f553e25cae7ef4850e4185ccbba', 'аналитик', 'действует', 'Ковалёв Пётр'),
    (3, 'head', '9f2e6d33a3717ee826353a404ba4618d1aeeb6879ad7936bce8ed5f46814924d', 'руководитель', 'действует', 'Новик Елена'),
    (4, 'admin', '8c6976e5b5410415bde908bd4dee15dfb167a9c873fc4bb8a81f6f2ab448a918', 'администратор', 'действует', 'Гриб Алексей');
INSERT INTO audit_records (id, user_id, action, object_type, object_id, created_at) VALUES
    (1, 3, 'утвердил правило', 'правило', 1, '2026-02-02T09:00:00');
