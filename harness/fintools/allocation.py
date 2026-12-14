"""Allocate payments to debts: a named debt first, otherwise oldest debt first.

This follows the "order of time" rule (Indian Contract Act s.59 and s.61). A creditor's own
appropriation (s.60) is not modelled; domains that need it pass explicit references.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Debt:
    id: str
    order: tuple          # sort key for "order of time", e.g. (date, entry_id)
    amount: int           # net amount owed, whole rupees


@dataclass(frozen=True)
class Payment:
    id: str
    order: tuple          # payments are applied in this order
    amount: int
    reference: str | None = None   # the debt id the payer named, if any


@dataclass(frozen=True)
class Allocation:
    payment_id: str
    debt_id: str | None   # None = unallocated (an overpayment)
    amount: int


def allocate(debts: list[Debt], payments: list[Payment]) -> list[Allocation]:
    """Apply each payment, in order, to its named debt, then to the oldest open debt."""
    remaining = {d.id: d.amount for d in debts}
    oldest_first = [d.id for d in sorted(debts, key=lambda d: d.order)]
    result: list[Allocation] = []
    for p in sorted(payments, key=lambda p: p.order):
        left = p.amount
        if p.reference in remaining and remaining[p.reference] > 0:
            take = min(left, remaining[p.reference])
            remaining[p.reference] -= take
            left -= take
            result.append(Allocation(p.id, p.reference, take))
        for debt_id in oldest_first:
            if left == 0:
                break
            if remaining[debt_id] > 0:
                take = min(left, remaining[debt_id])
                remaining[debt_id] -= take
                left -= take
                result.append(Allocation(p.id, debt_id, take))
        if left:
            result.append(Allocation(p.id, None, left))
    return result
