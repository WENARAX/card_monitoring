from grpc_gen.servers import serve
from services.access.store import insert_inbox
from shared.kafka_bus import start_consumer
from shared.runtime import PORTS


def main() -> None:
    start_consumer(insert_inbox)
    server = serve("access", PORTS["access"])
    print(f"access gRPC: 127.0.0.1:{server.port}", flush=True)
    print(f"access Kafka consumer: {PORTS['access']}", flush=True)
    server.wait()


if __name__ == "__main__":
    main()
