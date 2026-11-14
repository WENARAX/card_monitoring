"""Заглушка транспорта между процессами. Это не gRPC: тот же контракт позже заменит gRPC-клиент."""

import json
import threading
from dataclasses import asdict, is_dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib import request
from urllib.error import HTTPError, URLError

from shared.errors import BusinessError, NotFoundError


def dump(value):
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, list):
        return [dump(item) for item in value]
    return value


def serve(handlers: dict, port: int = 0):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != "/rpc":
                self.send_error(404)
                return
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            method = handlers.get(body.get("method"))
            if method is None:
                self._send(404, {"message": "Метод не найден"})
                return
            try:
                result = method(**body.get("args", {}))
            except NotFoundError as exc:
                self._send(404, {"message": str(exc)})
                return
            except BusinessError as exc:
                self._send(422, {"message": str(exc)})
                return
            self._send(200, {"result": dump(result)})

        def _send(self, status: int, payload: dict) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, fmt: str, *args) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def call(base_url: str, method: str, args: dict):
    payload = json.dumps({"method": method, "args": args}).encode("utf-8")
    req = request.Request(
        base_url.rstrip("/") + "/rpc",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with request.urlopen(req, timeout=5) as response:
            body = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        message = exc.read().decode("utf-8")
        try:
            text = json.loads(message).get("message", message)
        except json.JSONDecodeError:
            text = message
        if exc.code == 404:
            raise NotFoundError(text) from None
        if exc.code == 422:
            raise BusinessError(text) from None
        raise BusinessError(text) from None
    except URLError as exc:
        raise BusinessError(f"Сервис недоступен: {base_url}") from exc
    return body.get("result")
