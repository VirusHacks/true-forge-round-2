"""Money in whole rupees (int) with exact Decimal rates and half-up rounding."""

from decimal import ROUND_HALF_UP, Decimal


def apply_rate(amount: int, rate: str | Decimal) -> int:
    """Return ``amount × rate`` rounded to the nearest rupee, halves rounding up.

    ``rate`` is passed as a string or Decimal so that 0.25168 stays exact.
    """
    value = Decimal(amount) * Decimal(str(rate))
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def format_inr(amount: int) -> str:
    """Format whole rupees with Indian digit grouping: 1800000 -> '₹18,00,000'."""
    sign = "-" if amount < 0 else ""
    digits = str(abs(amount))
    if len(digits) <= 3:
        grouped = digits
    else:
        head, tail = digits[:-3], digits[-3:]
        pairs = []
        while len(head) > 2:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        if head:
            pairs.insert(0, head)
        grouped = ",".join(pairs) + "," + tail
    return f"{sign}₹{grouped}"
