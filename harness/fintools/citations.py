"""Citations: where a fact came from. A figure without a valid citation never leaves the harness."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Citation:
    doc_id: str                 # a file in the case, e.g. "documents/UDYAM_V04.pdf" or "ledger.csv"
    page: int | None = None     # PDF page (1-based)
    row: str | None = None      # CSV row id, e.g. an entry_id
    quote: str | None = None    # the exact text relied on, when short

    def is_located(self) -> bool:
        """True when the citation points somewhere specific, not just at a file."""
        return self.page is not None or self.row is not None or bool(self.quote)
