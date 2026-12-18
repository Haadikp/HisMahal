from decimal import Decimal

import pytest

from core.money import format_inr, integer_in_words, rupees_in_words


@pytest.mark.parametrize(
    ("n", "words"),
    [
        (0, "Zero"),
        (7, "Seven"),
        (19, "Nineteen"),
        (40, "Forty"),
        (101, "One Hundred One"),
        (1000, "One Thousand"),
        (99_999, "Ninety Nine Thousand Nine Hundred Ninety Nine"),
        (100_000, "One Lakh"),
        (1_234_567, "Twelve Lakh Thirty Four Thousand Five Hundred Sixty Seven"),
        (10_000_000, "One Crore"),
        (
            999_999_999_9,
            "Nine Hundred Ninety Nine Crore Ninety Nine Lakh Ninety Nine Thousand"
            " Nine Hundred Ninety Nine",
        ),
    ],
)
def test_integer_in_words(n, words):
    assert integer_in_words(n) == words


def test_rupees_with_paise():
    assert (
        rupees_in_words(Decimal("1500.50"))
        == "Rupees One Thousand Five Hundred and Fifty Paise Only"
    )
    assert rupees_in_words("0.05") == "Rupees Zero and Five Paise Only"
    assert rupees_in_words(250) == "Rupees Two Hundred Fifty Only"
    with pytest.raises(ValueError, match="Negative"):
        rupees_in_words("-1")


@pytest.mark.parametrize(
    ("value", "text"),
    [
        ("0", "0.00"),
        ("999", "999.00"),
        ("1000", "1,000.00"),
        ("123456.5", "1,23,456.50"),
        ("12345678.9", "1,23,45,678.90"),
        ("-1500", "-1,500.00"),
    ],
)
def test_format_inr(value, text):
    assert format_inr(value) == text
