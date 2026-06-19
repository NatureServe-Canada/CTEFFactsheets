"""Number-fidelity validation — the auditability backbone (brief §5).

Extract every numeric token from each generated slot and assert it traces to a
number in the injected ``metrics`` / ``comparisons`` (or a crosswalk proportion).
Formatting variants are tolerated by comparing numerically (e.g. ``−1.3°C`` ≡
``-1.3``; ``45,000`` ≡ ``45000``; ``0.6`` ≡ ``60%``). Any untraceable number is
flagged and the slot fails.

The only non-table numbers allowed are *structural*: the baseline year 1995, which
is intrinsic to the whole exercise (and to the ``change_since_1995`` slot name),
not a datum.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .datacontract import FactsheetData

# Capture signed integers/decimals with optional thousands separators and a
# Unicode-minus alternative.
_NUM_RE = re.compile(r"[-−+]?\d[\d,]*(?:\.\d+)?")
_STRUCTURAL = {1995.0}


def _to_float(token: str):
    t = token.replace("−", "-").replace("–", "-").replace(",", "").lstrip("+")
    try:
        return round(float(t), 6)
    except ValueError:
        return None


def numbers_in(text: str) -> list[tuple[str, float]]:
    out: list[tuple[str, float]] = []
    for tok in _NUM_RE.findall(text or ""):
        v = _to_float(tok)
        if v is not None:
            out.append((tok, v))
    return out


def allowed_numbers(data: FactsheetData) -> set[float]:
    allowed: set[float] = set(_STRUCTURAL)
    for m in data.metrics:
        for _, v in numbers_in(m.value):
            allowed.add(v)
    for c in data.comparisons:
        for field_val in (c.value_1995, c.value_now, c.pct_change):
            for _, v in numbers_in(field_val):
                allowed.add(v)
    for p in data.crosswalk.proportions.values():
        try:
            f = round(float(p), 6)
        except (TypeError, ValueError):
            continue
        allowed.add(f)
        allowed.add(round(f * 100, 6))  # proportion may surface as a percentage
    return allowed


def _slot_text(value) -> str:
    if isinstance(value, list):
        return "\n".join(str(x) for x in value)
    return str(value) if value is not None else ""


@dataclass
class ValidationResult:
    passed: bool
    flagged: dict = field(default_factory=dict)  # slot -> [untraceable tokens]


def validate_slots(slots: dict, data: FactsheetData) -> ValidationResult:
    allowed = allowed_numbers(data)
    flagged: dict[str, list[str]] = {}
    for name, value in slots.items():
        bad = [tok for tok, v in numbers_in(_slot_text(value)) if v not in allowed]
        if bad:
            flagged[name] = bad
    return ValidationResult(passed=(len(flagged) == 0), flagged=flagged)
