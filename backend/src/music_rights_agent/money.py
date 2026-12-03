"""Dollar amounts in messages: two decimals, more only when two would hide the amount."""


def format_usd(amount: float) -> str:
    """Format as $0.25 or $2.00; a small amount keeps up to 4 decimals ($0.004, not $0.00)."""
    text = f"{amount:.4f}".rstrip("0")
    whole, _, decimals = text.partition(".")
    return f"${whole}.{decimals.ljust(2, '0')}"
