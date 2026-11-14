"""Создаёт пять баз стенда и заполняет их начальными данными из db/sql."""

from shared.db import service_db_path
from services.access.store import ensure as ensure_access
from services.cards.store import ensure as ensure_cards
from services.incidents.store import ensure as ensure_incidents
from services.operations.store import ensure as ensure_operations
from services.risk.store import ensure as ensure_risk


def main() -> None:
    ensure_cards()
    ensure_operations()
    ensure_risk()
    ensure_incidents()
    ensure_access()
    for name in ("cards", "operations", "risk", "incidents", "access"):
        print(service_db_path(name))


if __name__ == "__main__":
    main()
