from datetime import date

import pytest

from harness.fintools.allocation import Allocation, Debt, Payment, allocate
from harness.fintools.citations import Citation
from harness.fintools.dates import TaxYear, add_days, days_between, parse_date
from harness.fintools.money import apply_rate, format_inr


class TestMoney:
    def test_rate_is_exact_and_rounds_half_up(self):
        assert apply_rate(180_000, "0.25168") == 45_302      # 45,302.4
        assert apply_rate(350_000, "0.25168") == 88_088
        assert apply_rate(500_000, "0.25168") == 125_840
        assert apply_rate(2, "0.25") == 1                     # 0.5 rounds up

    def test_indian_grouping(self):
        assert format_inr(180_000) == "₹1,80,000"
        assert format_inr(15_200_000) == "₹1,52,00,000"
        assert format_inr(999) == "₹999"
        assert format_inr(-45_302) == "-₹45,302"


class TestDates:
    @pytest.mark.parametrize("text,expected", [
        ("2027-02-10", date(2027, 2, 10)),
        ("03/02/2027", date(2027, 2, 3)),        # day first: 3 Feb, not 2 Mar
        ("10-02-2027", date(2027, 2, 10)),
        ("10 Feb 2027", date(2027, 2, 10)),
        ("10 February 2027", date(2027, 2, 10)),
    ])
    def test_parse(self, text, expected):
        assert parse_date(text) == expected

    def test_rejects_garbage(self):
        with pytest.raises(ValueError):
            parse_date("next Tuesday")

    def test_rubric_examples(self):
        assert add_days(date(2027, 2, 10), 45) == date(2027, 3, 27)
        assert add_days(date(2027, 3, 15), 45) == date(2027, 4, 29)
        assert add_days(date(2027, 3, 20), 45) == date(2027, 5, 4)
        assert days_between(date(2027, 2, 1), date(2027, 2, 20)) == 19

    def test_tax_year(self):
        ty = TaxYear.starting(2026)
        assert ty.end == date(2027, 3, 31)
        assert ty.contains(date(2026, 4, 1)) and not ty.contains(date(2027, 4, 1))


class TestAllocation:
    def test_unreferenced_payments_go_oldest_first(self):   # rubric G3, vendor V10
        debts = [Debt("K1", (date(2027, 1, 20),), 600_000),
                 Debt("K2", (date(2027, 2, 15),), 200_000)]
        pays = [Payment("p1", (date(2027, 3, 1),), 600_000),
                Payment("p2", (date(2027, 4, 10),), 200_000)]
        assert allocate(debts, pays) == [Allocation("p1", "K1", 600_000),
                                         Allocation("p2", "K2", 200_000)]

    def test_named_debt_first_then_oldest(self):
        debts = [Debt("A", (1,), 100), Debt("B", (2,), 100)]
        pays = [Payment("p", (1,), 150, reference="B")]
        assert allocate(debts, pays) == [Allocation("p", "B", 100), Allocation("p", "A", 50)]

    def test_overpayment_is_unallocated(self):
        assert allocate([Debt("A", (1,), 100)], [Payment("p", (1,), 130)])[-1] == \
            Allocation("p", None, 30)


def test_citation_location():
    assert Citation("ledger.csv", row="L-17").is_located()
    assert not Citation("ledger.csv").is_located()


def test_compound_interest_monthly_rests():
    from datetime import date

    from harness.fintools.money import compound_interest
    assert compound_interest(100000, date(2027, 1, 31), date(2027, 3, 31), "0.1875") == 3149   # 2 rests, month-end
    assert compound_interest(180000, date(2027, 4, 9), date(2027, 4, 20), "0.1875") == 1017    # 11 days, simple
    assert compound_interest(100000, date(2027, 1, 10), date(2027, 1, 10), "0.1875") == 0
