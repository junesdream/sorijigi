"""Dollar amounts in messages never round a small limit to $0.00."""

import pytest

from music_rights_agent.money import format_usd


@pytest.mark.parametrize(
    ("amount", "text"),
    [
        (0, "$0.00"),
        (0.25, "$0.25"),
        (2, "$2.00"),
        (12.5, "$12.50"),
        (0.004, "$0.004"),
        (0.0123, "$0.0123"),
        (0.2512, "$0.2512"),
    ],
)
def test_format_usd(amount: float, text: str) -> None:
    assert format_usd(amount) == text
