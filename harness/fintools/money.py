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


def _add_months(d, n: int):
    import calendar
    from datetime import date

    y, m = divmod(d.month - 1 + n, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def compound_interest(principal: int, start, end, annual_rate: str | Decimal) -> int:
    """Interest on ``principal`` from ``start`` to ``end`` (dates) with **monthly rests**: compounded at each
    whole calendar month counted from ``start`` (31 Jan → 28 Feb → 31 Mar), then simple interest (actual/365) for
    the remaining days. Rounded to the rupee.

    This is the MSMED Act s.16 convention as we apply it (rate = 3 × the RBI bank rate); it is a memo figure.
    """
    if principal <= 0 or end <= start:
        return 0
    rate = Decimal(str(annual_rate))
    months = 0
    while _add_months(start, months + 1) <= end:
        months += 1
    amount = Decimal(principal) * (1 + rate / 12) ** months
    amount *= 1 + rate * (end - _add_months(start, months)).days / 365
    return int((amount - principal).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
