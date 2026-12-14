"""Dates: parsing Indian document formats, calendar-day arithmetic and tax years."""

import re
from dataclasses import dataclass
from datetime import date, timedelta

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _year(y: str) -> int:
    return int(y) + 2000 if len(y) == 2 else int(y)


def parse_date(text: str) -> date:
    """Parse the forms people type or spreadsheets export. Numeric dates are read **day first**, the Indian
    convention: ``03/02/2027`` is 3 Feb 2027.

    ``2027-03-05`` · ``2027/03/05`` · ``05/03/2027`` · ``05-03-2027`` · ``05.03.27`` · ``5 Mar 2027`` ·
    ``05-Mar-2027`` · ``5 March, 2027`` · ``Mar 5, 2027``. An ISO timestamp keeps its date part.
    """
    s = text.strip()
    if m := re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T]\d{1,2}:\d{2}(?::\d{2})?\S*)?", s):
        return date(int(m[1]), int(m[2]), int(m[3]))
    if m := re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})", s):
        return date(_year(m[3]), int(m[2]), int(m[1]))
    m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?[\s-]+([A-Za-z]{3,9})\.?,?[\s-]+(\d{4}|\d{2})", s)
    if m and (month := _MONTHS.get(m[2][:3].lower())):
        return date(_year(m[3]), month, int(m[1]))
    m = re.fullmatch(r"([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", s)
    if m and (month := _MONTHS.get(m[1][:3].lower())):
        return date(int(m[3]), month, int(m[2]))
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
