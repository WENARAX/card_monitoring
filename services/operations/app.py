from grpc_gen.servers import serve
from shared.runtime import PORTS


def main() -> None:
    server = serve("operations", PORTS["operations"])
    print(f"operations gRPC: 127.0.0.1:{server.port}", flush=True)
    server.wait()


if __name__ == "__main__":
    main()
