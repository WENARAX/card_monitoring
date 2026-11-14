import os


PORTS = {
    "cards": 8101,
    "operations": 8102,
    "risk": 8103,
    "incidents": 8104,
    "access": 8105,
}


def service_url(name: str) -> str:
    env = os.environ.get(f"{name.upper()}_URL")
    if env:
        return env
    return f"http://127.0.0.1:{PORTS[name]}"
