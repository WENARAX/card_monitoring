"""Поднимает пять сервисов и рабочее место одной командой."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MODULES = (
    "services.cards",
    "services.operations",
    "services.risk",
    "services.incidents",
    "services.access",
    "graphql_api.app",
)


def main() -> None:
    import socket

    import redis

    missing = [
        name
        for name in ("JWT_SECRET", "GRPC_SERVICE_TOKEN", "CONTOUR_TOKEN")
        if not os.environ.get(name, "").strip()
    ]
    if missing:
        raise SystemExit("Задайте переменные окружения: " + ", ".join(missing))
    client = redis.Redis.from_url(os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0"))
    try:
        client.ping()
    except redis.RedisError as exc:
        raise SystemExit("Для входа нужен Redis: запустите redis-server.") from exc
    host, _, port = os.environ.get("KAFKA_BOOTSTRAP", "127.0.0.1:9092").partition(":")
    try:
        with socket.create_connection((host, int(port)), timeout=2):
            pass
    except OSError as exc:
        raise SystemExit("Для событий нужен Kafka на 127.0.0.1:9092.") from exc
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    processes = []
    for module in MODULES:
        processes.append(subprocess.Popen([sys.executable, "-m", module], cwd=ROOT, env=env))
        time.sleep(0.2)
    print("Рабочее место: http://127.0.0.1:8080/", flush=True)
    print("Имитатор внешнего контура: http://127.0.0.1:8080/simulator", flush=True)

    def stop(*_args) -> None:
        for process in processes:
            if process.poll() is None:
                process.terminate()
        raise SystemExit(0)

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    while any(process.poll() is None for process in processes):
        time.sleep(0.5)
    stop()


if __name__ == "__main__":
    main()
