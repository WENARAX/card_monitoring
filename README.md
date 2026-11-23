# Мониторинг операций по банковским картам

Прототип по записке: рабочее место читает и меняет данные через GraphQL, у API своей базы нет. Внутренние сервисы хранят объекты из главы 2.2, каждый в своей базе SQLite.

Сервисы карточек, операций, оценки риска, инцидентов и доступа запускаются отдельно. GraphQL Gateway вызывает их синхронно по gRPC. Контракт лежит в `contracts/monitoring.proto`. После изменения состояния сервис публикует событие в Kafka, а сервис доступа записывает его в журнал входящих событий. Схема GraphQL лежит в `contracts/schema.graphql`. Скрипт создания баз — `python -m db.generate`, таблицы описаны в `db/sql`.

Держатель карточки пользователем не является. Полный номер карточки не хранится. Пока нет действующей модели, показатель считают правила и их веса. Модель подключается после выбора алгоритма и обучения на размеченной выборке: признаки описаны в `services/risk/features.py`, обучение — в `services/risk/training.py`.

Вход выдаёт JWT и записывает сессию в Redis на 2 часа. Без живой сессии защищённые Query и Mutation не выполняются. Роль берётся из сессии, клиент больше не передаёт номер сотрудника. Учётную запись создаёт администратор. Имитатор внешнего контура сессию сотрудника не использует. Перед запуском стенда нужен Redis на `127.0.0.1:6379`. Если пакета нет, сервер уже собран в `~/.local/redis`:

```bash
~/.local/redis/bin/redis-server --daemonize yes --bind 127.0.0.1 --port 6379 --dir ~/.local/redis/data --protected-mode yes --save ""
```

Kafka уже собрана локально и слушает `127.0.0.1:9092`. Повторный запуск:

```bash
export JAVA_HOME="$HOME/.local/jdk-21.0.13.1+2-jre"
"$HOME/.local/kafka_2.13-3.9.0/bin/kafka-server-start.sh" -daemon "$HOME/.local/kafka-data/server.properties"
```

```bash
cd monitoring
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
PYTHONPATH=. .venv/bin/python -m unittest tests.test_reads
PYTHONPATH=. .venv/bin/python -m db.generate
PYTHONPATH=. .venv/bin/python run_stand.py
```

Рабочее место: http://127.0.0.1:8080/

Имитатор внешнего контура: http://127.0.0.1:8080/simulator

Стендовые учётные записи, пароль совпадает с логином: `operator`, `analyst`, `head`, `admin`. Пароль в базе хранится только как хеш и в ответах API не возвращается.

Резолвер только вызывает сценарий. Сборка очереди, карточки операции, правил и отчёта находится в `graphql_api/services/monitoring.py`.
