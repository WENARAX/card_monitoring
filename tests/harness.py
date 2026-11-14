import os
import tempfile

from services.access.service import handlers as access_handlers
from services.cards.service import handlers as cards_handlers
from services.incidents.service import handlers as incidents_handlers
from services.operations.service import handlers as operations_handlers
from services.risk.service import handlers as risk_handlers
from shared.rpc import serve

os.environ.setdefault("MONITORING_DATA", tempfile.mkdtemp(prefix="monitoring-"))

SERVERS = {}


def start_services() -> None:
    if SERVERS:
        return
    mapping = {
        "cards": cards_handlers(),
        "operations": operations_handlers(),
        "risk": risk_handlers(),
        "incidents": incidents_handlers(),
        "access": access_handlers(),
    }
    for name, methods in mapping.items():
        server = serve(methods, 0)
        port = server.server_address[1]
        os.environ[f"{name.upper()}_URL"] = f"http://127.0.0.1:{port}"
        SERVERS[name] = server
