import pytest

from shopgame.domain.money import ensure_positive_amount, format_amount


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        pytest.param(0, "0,00", id="zero"),
        pytest.param(5, "0,05", id="kopecks"),
        pytest.param(123_456_78, "123 456,78", id="thousands"),
        pytest.param(-300_00, "-300,00", id="debt"),
    ],
)
def test_format_amount(amount: int, expected: str):
    assert format_amount(amount) == expected


@pytest.mark.parametrize("amount", [0, -1, 1.5, "100", True])
def test_ensure_positive_amount_rejects_invalid(amount: object):
    with pytest.raises(ValueError, match="Amount must be"):
        ensure_positive_amount(amount)
