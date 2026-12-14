"""Independent reference answers for MSME cases.

Deliberately shares no code with ``domains.msme_43bh.rules`` or ``harness``: it reads the case card
itself and recomputes every answer its own way. If the oracle and the engine disagree, one of them
has a bug. Keep it small and boring.
"""

from .oracle import expected_answers

__all__ = ["expected_answers"]
