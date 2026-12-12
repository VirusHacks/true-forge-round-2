"""Dates: parsing Indian document formats, calendar-day arithmetic and tax years."""

import re
from dataclasses import dataclass
from datetime import date, timedelta

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def parse_date(text: str) -> date:
    """Parse ``YYYY-MM-DD``, ``DD/MM/YYYY`` or ``DD-MM-YYYY`` (day first), or ``10 Feb 2027``.

    Numeric dates are read **day first**, the Indian convention: ``03/02/2027`` is 3 Feb 2027.
    """
    s = text.strip()
    if m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s):
        return date(int(m[1]), int(m[2]), int(m[3]))
    if m := re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", s):
        return date(int(m[3]), int(m[2]), int(m[1]))
    if m := re.fullmatch(r"(\d{1,2})\s+([A-Za-z]{3})[a-z]*\.?,?\s+(\d{4})", s):
        month = _MONTHS.get(m[2].lower())
        if month:
            return date(int(m[3]), month, int(m[1]))
    raise ValueError(f"unrecognised date: {text!r}")


def add_days(start: date, days: int) -> date:
    """Calendar-day arithmetic: ``add_days(10 Feb 2027, 45)`` is 27 Mar 2027."""
    return start + timedelta(days=days)


def days_between(earlier: date, later: date) -> int:
    """Whole calendar days from ``earlier`` to ``later``."""
    return (later - earlier).days


@dataclass(frozen=True)
class TaxYear:
    """An Indian tax (financial) year, 1 April to 31 March."""

    start: date
    end: date

    @classmethod
    def starting(cls, year: int) -> "TaxYear":
        return cls(date(year, 4, 1), date(year + 1, 3, 31))

    def contains(self, day: date) -> bool:
        return self.start <= day <= self.end
