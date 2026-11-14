from pathlib import Path


ROOT = Path(__file__).resolve().parent


def read_sql(name: str) -> str:
    return (ROOT / "sql" / name).read_text(encoding="utf-8")
