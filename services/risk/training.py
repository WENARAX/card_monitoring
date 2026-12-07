"""Обучение модели показателя. Пока действующей модели нет, оценку дают правила."""

import json
from datetime import datetime
from pathlib import Path

from shared.db import service_db_path, session
from shared.errors import BusinessError

from services.risk.features import FEATURE_ORDER, vector
from services.risk.store import SERVICE, ensure

ALGORITHMS = {
    "логистическая регрессия": "logistic",
    "случайный лес": "forest",
    "градиентный бустинг": "boosting",
}
MINIMUM_SAMPLES = 2


def list_algorithms() -> list[str]:
    return list(ALGORITHMS)


def train(algorithm: str, samples: list[dict], author_id: int, before_commit=None) -> dict:
    if algorithm not in ALGORITHMS:
        names = ", ".join(ALGORITHMS)
        raise BusinessError(f"Выберите алгоритм: {names}")
    if len(samples) < MINIMUM_SAMPLES:
        raise BusinessError("В выборке должны быть и обычные, и мошеннические операции")
    labels = []
    rows = []
    for sample in samples:
        if "fraud" not in sample:
            raise BusinessError("У каждой операции выборки должно быть поле fraud: 0 или 1")
        label = int(sample["fraud"])
        if label not in (0, 1):
            raise BusinessError("Поле fraud принимает только 0 или 1")
        labels.append(label)
        rows.append(vector({name: float(sample[name]) for name in FEATURE_ORDER}))
    if len(set(labels)) < 2:
        raise BusinessError("В выборке должны быть и обычные, и мошеннические операции")
    ensure()
    try:
        artifact = _fit(ALGORITHMS[algorithm], rows, labels)
    except ImportError as exc:
        raise BusinessError("Для обучения нужна библиотека scikit-learn") from exc
    created_at = datetime.now().isoformat(timespec="seconds")
    with session(SERVICE) as connection:
        new_id = connection.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM score_models").fetchone()[0]
        path = _artifact_path(new_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(artifact)
        connection.execute(
            """
            INSERT INTO score_models (id, algorithm, state, sample_count, created_at, artifact, author_id)
            VALUES (?, ?, 'проект', ?, ?, ?, ?)
            """,
            (new_id, algorithm, len(samples), created_at, str(path), author_id),
        )
        if before_commit is not None:
            before_commit(new_id)
    return {"id": new_id, "algorithm": algorithm, "state": "проект", "sampleCount": len(samples)}


def _fit(kind: str, rows: list[list[float]], labels: list[int]) -> bytes:
    import io

    import joblib
    from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    estimator = {
        "logistic": LogisticRegression(max_iter=500),
        "forest": RandomForestClassifier(n_estimators=100, random_state=7),
        "boosting": GradientBoostingClassifier(random_state=7),
    }[kind]
    pipeline = Pipeline([("scale", StandardScaler()), ("model", estimator)])
    pipeline.fit(rows, labels)
    buffer = io.BytesIO()
    joblib.dump(pipeline, buffer)
    return buffer.getvalue()


def _artifact_path(model_id: int) -> Path:
    return service_db_path(SERVICE).parent / "models" / f"{model_id}.joblib"


def predict_score(features: dict[str, float]) -> tuple[int, int] | None:
    ensure()
    with session(SERVICE) as connection:
        row = connection.execute(
            "SELECT id, artifact FROM score_models WHERE state = 'действует' ORDER BY id DESC LIMIT 1"
        ).fetchone()
    if row is None:
        return None
    import joblib

    pipeline = joblib.load(row["artifact"])
    probability = float(pipeline.predict_proba([vector(features)])[0][1])
    return round(probability * 100), int(row["id"])


def list_models() -> list[dict]:
    ensure()
    with session(SERVICE) as connection:
        rows = connection.execute(
            """
            SELECT id, algorithm, state, sample_count, created_at, author_id
            FROM score_models ORDER BY id
            """
        ).fetchall()
    return [dict(row) for row in rows]


def activate(model_id: int, before_commit=None) -> dict:
    ensure()
    with session(SERVICE) as connection:
        row = connection.execute("SELECT state FROM score_models WHERE id = ?", (model_id,)).fetchone()
        if row is None:
            raise BusinessError("Версия модели не найдена")
        if row["state"] != "проект":
            raise BusinessError("Включить можно только проект модели")
        connection.execute("UPDATE score_models SET state = 'архив' WHERE state = 'действует'")
        connection.execute("UPDATE score_models SET state = 'действует' WHERE id = ?", (model_id,))
        if before_commit is not None:
            before_commit(model_id)
    return {"id": model_id, "state": "действует"}


def archive_active(before_commit=None) -> int:
    ensure()
    with session(SERVICE) as connection:
        connection.execute("UPDATE score_models SET state = 'архив' WHERE state = 'действует'")
        if before_commit is not None:
            before_commit(0)
        left = connection.execute("SELECT COUNT(*) FROM score_models WHERE state = 'действует'").fetchone()[0]
    return int(left)


def describe() -> str:
    return json.dumps(
        {"algorithms": list_algorithms(), "features": list(FEATURE_ORDER), "minimumSamples": MINIMUM_SAMPLES},
        ensure_ascii=False,
    )


if __name__ == "__main__":
    print(describe())
