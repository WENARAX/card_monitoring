from shared.rpc import serve
from shared.runtime import PORTS

from .service import handlers


def main() -> None:
    server = serve(handlers(), PORTS["operations"])
    print(f"operations: http://127.0.0.1:{server.server_address[1]}/rpc", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
