"""Money amounts kept as whole kopecks."""

KOPECKS_PER_RUBLE = 100


def format_amount(amount: int) -> str:
    """Format kopecks as rubles with a space between thousands, for example "-1 234,50"."""
    sign = "-" if amount < 0 else ""
    rubles, kopecks = divmod(abs(amount), KOPECKS_PER_RUBLE)
    rubles_text = f"{rubles:,}".replace(",", " ")

    return f"{sign}{rubles_text},{kopecks:02d}"


def ensure_positive_amount(amount: object) -> int:
    """Return the amount if it is a positive whole number of kopecks, otherwise raise ValueError."""

    if isinstance(amount, bool) or not isinstance(amount, int):
        raise ValueError(f"Amount must be a whole number of kopecks, got {amount!r}")

    if amount <= 0:
        raise ValueError(f"Amount must be positive, got {amount}")

    return amount
