"""The facts the rules need, as plain data.

In a live run the agent extracts these from the case's documents (with citations) and records
them through the harness. In tests they come straight from a case card. Either way the rules
engine sees the same shapes.
"""

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class Certificate:
    udyam_number: str
    category: str                 # "Micro" | "Small" | "Medium"
    registered_on: date
    nic_codes: tuple[str, ...]    # NIC 2008 codes as printed (2 to 5 digits)
    gstin: str | None = None      # only when the certificate shows one


@dataclass(frozen=True)
class PurchaseOrder:
    po_no: str
    credit_days: int
    signed: bool                  # supplier-acceptance block signed = written agreement


@dataclass(frozen=True)
class Amendment:
    po_no: str
    effective: date
    credit_days: int
    signed: bool


@dataclass(frozen=True)
class MasterRow:
    """What the company's own vendor master says. May be stale; documents decide."""
    msme_flag: str | None
    category: str | None
    udyam_number: str | None


@dataclass(frozen=True)
class Vendor:
    id: str
    name: str
    gstin: str
    master: MasterRow
    certificate: Certificate | None
    pos: tuple[PurchaseOrder, ...] = ()
    amendments: tuple[Amendment, ...] = ()
    quarantined: bool = False     # a document of this vendor carried injected instructions


@dataclass(frozen=True)
class Objection:
    raised_on: date
    removed_on: date | None       # None = still unresolved


@dataclass(frozen=True)
class Invoice:
    no: str
    vendor_id: str
    date: date                    # ledger date
    amount: int                   # whole rupees, before GST
    po_no: str | None
    received_on: date
    expense_type: str = "REVENUE"  # "REVENUE" | "CAPITAL"
    objection: Objection | None = None
    footer_terms_days: int | None = None   # printed on the invoice only; never an agreement


@dataclass(frozen=True)
class Payment:
    id: str
    vendor_id: str
    date: date
    amount: int
    reference: str | None = None  # the invoice the payer named, if any


@dataclass(frozen=True)
class CreditNote:
    id: str
    vendor_id: str
    date: date
    amount: int
    reference: str                # the invoice it reduces


@dataclass(frozen=True)
class Case:
    case_id: str
    tax_year_start: date
    as_of: date
    tax_rate: str                 # kept as a string so the rate stays exact
    mode: str
    vendors: tuple[Vendor, ...]
    invoices: tuple[Invoice, ...]
    payments: tuple[Payment, ...] = ()
    credit_notes: tuple[CreditNote, ...] = ()
    cash_budget: int | None = None
    bank_rate: str = "0.0625"     # RBI bank rate for MSMED s.16 interest (memo only)
    extras: dict = field(default_factory=dict, compare=False)
