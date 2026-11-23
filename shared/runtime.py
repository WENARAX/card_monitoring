import os


PORTS = {
    "cards": 8101,
    "operations": 8102,
    "risk": 8103,
    "incidents": 8104,
    "access": 8105,
}


def service_address(name: str) -> str:
    env = os.environ.get(f"{name.upper()}_ADDR")
    if env:
        return env
    return f"127.0.0.1:{PORTS[name]}"
