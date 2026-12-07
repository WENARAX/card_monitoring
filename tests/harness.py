import os
import tempfile

from grpc_gen.servers import serve
from services.access.store import insert_inbox
from services.incidents.events import handle_event
from shared.kafka_bus import start_consumer

os.environ.setdefault("MONITORING_DATA", tempfile.mkdtemp(prefix="monitoring-"))
os.environ.setdefault("KAFKA_TOPIC", f"monitoring.events.{os.getpid()}")
os.environ.setdefault("KAFKA_GROUP", f"monitoring-access.{os.getpid()}")

SERVERS = {}
CONSUMER = None


def start_services() -> None:
    global CONSUMER
    if SERVERS:
        return
    CONSUMER = start_consumer(insert_inbox)
    start_consumer(handle_event, group=os.environ.get("KAFKA_GROUP", "monitoring-access") + "-incidents")
    for name in ("cards", "operations", "risk", "incidents", "access"):
        server = serve(name, 0)
        os.environ[f"{name.upper()}_ADDR"] = f"127.0.0.1:{server.port}"
        SERVERS[name] = server
