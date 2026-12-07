import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from graphql_api.config import HOST, PORT
from graphql_api.schema import schema
from graphql_api.sessions import build_context

WORKPLACE = Path(__file__).resolve().parents[1] / "workplace"
PAGES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/simulator": "simulator.html",
    "/simulator.html": "simulator.html",
    "/style.css": "style.css",
    "/api.js": "api.js",
    "/app.js": "app.js",
    "/simulator.js": "simulator.js",
}
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
}


class GraphQLHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        name = PAGES.get(self.path.split("?", 1)[0])
        if name is None:
            self.send_error(404)
            return
        body = (WORKPLACE / name).read_bytes()
        if name == "simulator.js":
            token = json.dumps(os.environ.get("CONTOUR_TOKEN", ""))
            body = body.replace(b"__CONTOUR_TOKEN_JSON__", token.encode("utf-8"))
        self.send_response(200)
        self.send_header("Content-Type", TYPES[Path(name).suffix])
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        if self.path.split("?", 1)[0] != "/graphql":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._write(400, {"errors": [{"message": "Тело запроса не является JSON"}]})
            return
        result = schema.execute_sync(
            body.get("query", ""),
            variable_values=body.get("variables"),
            context_value=build_context(self.headers.get("Authorization"), self.headers.get("X-Contour-Token")),
        )
        payload: dict = {"data": result.data}
        if result.errors:
            payload["errors"] = [{"message": error.message} for error in result.errors]
        self._write(200, payload)

    def _write(self, status: int, payload: dict) -> None:
        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, fmt: str, *args) -> None:
        print(fmt % args)


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), GraphQLHandler)
    print(f"Рабочее место: http://{HOST}:{PORT}/", flush=True)
    print(f"Имитатор внешнего контура: http://{HOST}:{PORT}/simulator", flush=True)
    print(f"GraphQL API: http://{HOST}:{PORT}/graphql", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
