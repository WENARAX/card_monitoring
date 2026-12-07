import os

from grpc_gen.servers import serve
from services.incidents.events import handle_event
from shared.kafka_bus import start_consumer
from shared.runtime import PORTS


def main() -> None:
    group = os.environ.get("KAFKA_GROUP", "monitoring-access") + "-incidents"
    start_consumer(handle_event, group=group)
    server = serve("incidents", PORTS["incidents"])
    print(f"incidents gRPC: 127.0.0.1:{server.port}", flush=True)
    server.wait()


if __name__ == "__main__":
    main()
