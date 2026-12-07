"""Признаки операции. Один и тот же набор используется и при оценке, и при будущем обучении."""

FEATURE_ORDER = (
    "amount",
    "hour",
    "limit_checked",
    "card_blocked",
    "channel_internet",
    "channel_pos",
    "channel_atm",
    "channel_transfer",
    "country_not_by",
    "currency_byn",
    "category_code",
    "auth_frictionless",
    "auth_challenge",
    "auth_refused",
    "has_device",
    "has_merchant",
    "has_external_verdict",
)


def build_features(
    amount: str,
    currency: str,
    country_code: str | None = None,
    category_code: str | None = None,
    card_status: str = "действует",
    channel_code: str | None = None,
    created_at: str | None = None,
    limit_checked: bool = False,
    auth_mode: str | None = None,
    device_summary: str | None = None,
    merchant_summary: str | None = None,
    external_verdict: str | None = None,
    auth_result: str | None = None,
) -> dict[str, float]:
    hour = 0
    if created_at and "T" in created_at:
        hour = int(created_at.split("T", 1)[1][:2])
    category_number = float(category_code) if category_code and category_code.isdigit() else 0.0
    return {
        "amount": float(amount),
        "hour": float(hour),
        "limit_checked": 1.0 if limit_checked else 0.0,
        "card_blocked": 1.0 if card_status == "заблокирована" else 0.0,
        "channel_internet": 1.0 if channel_code == "internet" else 0.0,
        "channel_pos": 1.0 if channel_code == "pos" else 0.0,
        "channel_atm": 1.0 if channel_code == "atm" else 0.0,
        "channel_transfer": 1.0 if channel_code == "transfer" else 0.0,
        "country_not_by": 0.0 if (country_code or "BY") == "BY" else 1.0,
        "currency_byn": 1.0 if currency == "BYN" else 0.0,
        "category_code": category_number,
        "auth_frictionless": 1.0 if auth_mode == "frictionless" else 0.0,
        "auth_challenge": 1.0 if auth_mode == "challenge" else 0.0,
        "auth_refused": 1.0 if auth_mode == "отказ" or auth_result == "отказ" else 0.0,
        "has_device": 1.0 if device_summary else 0.0,
        "has_merchant": 1.0 if merchant_summary else 0.0,
        "has_external_verdict": 1.0 if external_verdict else 0.0,
    }


def vector(features: dict[str, float]) -> list[float]:
    return [float(features[name]) for name in FEATURE_ORDER]
