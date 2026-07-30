"""Number-fidelity validation — the auditability backbone (Build 02, precision-aware).

Real rolled-up values are long floats; a faithful model rounds them ("-6.07" -> "-6.1",
"31.99%" -> "32%"). So instead of exact float-set membership we match **precision-aware**:
a number the model emits passes iff some authoritative value, rounded to the model's own
decimal precision, equals it. Fabricated / unsourced numbers still fail (they match no
authoritative value at any precision).

Allowed numbers = every continuous mean/min/max, every categorical proportion (as both a
0..1 fraction and a ×100 percentage), the total area, the ecodistrict count, plus the
structural baseline year 1995.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .datacontract import FactsheetData

_NUM_RE = re.compile(r"[-−+]?\d[\d,]*(?:\.\d+)?")
# Calendar references intrinsic to the exercise, not ecological data: the prior
# framework is documented as "1995/96" (see DATA_INVENTORY.md), so 1995, 1996 and
# the bare "96" of "1995/96" are structural, not fabricated quantities.
_STRUCTURAL = {1995.0, 1996.0, 96.0}
_EPS = 1e-9


def _parse(token: str):
    """Return (value, decimals) for a numeric token, or None."""
    t = token.replace("−", "-").replace("–", "-").replace(",", "").lstrip("+")
    try:
        value = float(t)
    except ValueError:
        return None
    decimals = len(t.split(".", 1)[1]) if "." in t else 0
    return value, decimals


def numbers_in(text: str) -> list[tuple[str, float, int]]:
    out: list[tuple[str, float, int]] = []
    for tok in _NUM_RE.findall(text or ""):
        parsed = _parse(tok)
        if parsed is not None:
            out.append((tok, parsed[0], parsed[1]))
    return out


def _add_incidental(allowed: set[float], text: str) -> None:
    """Allow any digit we ourselves inject via a name/unit/label (e.g. '5' in a
    variable name) — the model echoing it is faithful, not a fabricated quantity."""
    for _, val, _ in numbers_in(text):
        allowed.add(val)


def allowed_numbers(data: FactsheetData) -> set[float]:
    allowed: set[float] = set(_STRUCTURAL)
    for m in data.continuous:
        for v in (m.mean, m.min, m.max):
            if v is not None:
                allowed.add(float(v))
        _add_incidental(allowed, m.name)
        _add_incidental(allowed, m.unit)
    for c in data.categorical:
        _add_incidental(allowed, c.name)
        for s in c.classes:
            allowed.add(float(s.proportion))
            allowed.add(float(s.proportion) * 100.0)
            _add_incidental(allowed, s.label)
    if data.total_area_km2 is not None:
        allowed.add(float(data.total_area_km2))
    if data.ecodistrict_ids:
        allowed.add(float(len(data.ecodistrict_ids)))
    # Crosswalk overlap percentages are authoritative (crosswalk-derived).
    for m in data.crosswalk_matches:
        for pct in (getattr(m, "ctef_overlap_pct", None), getattr(m, "nl_overlap_pct", None)):
            if pct is not None:
                allowed.add(float(pct))
    # Jurisdiction split percentages (deterministic from PRNAME x Shape_Area) — authoritative;
    # the LLM restates them in `identity` and the change section reproduces them (Build 08).
    for _juris, pct in getattr(data, "jurisdictions", []) or []:
        allowed.add(float(pct))
    # Per-ecodistrict former-NL origin percentages (deterministic change section).
    for o in getattr(data, "ecodistrict_origins", []) or []:
        p = getattr(o, "pct", None)
        if p is not None:
            allowed.add(float(p))
    # Ecodistrict counts named in the change section (NL districts + per-jurisdiction totals).
    from .crosswalk import nonnl_ecodistrict_counts

    nonnl = nonnl_ecodistrict_counts(data)
    for _juris, count in nonnl:
        allowed.add(float(count))
    if nonnl:
        allowed.add(float(sum(c for _, c in nonnl)))
    # How many CERQ ecological districts the Quebec part takes in (Build 12): a deterministic
    # count of distinct CERQ Level 4 ids from the QC crosswalk, stated by the change section.
    if any(j == "Quebec" for j, _ in nonnl):
        from .quebec import cerq_correspondence

        corr = cerq_correspondence(data.ecoregion_name)
        if corr is not None:
            allowed.add(float(corr.district_count))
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
        bad = [
            tok
            for tok, val, dec in numbers_in(_slot_text(value))
            if not any(abs(round(a, dec) - val) < _EPS for a in allowed)
        ]
        if bad:
            flagged[name] = bad
    return ValidationResult(passed=(len(flagged) == 0), flagged=flagged)
