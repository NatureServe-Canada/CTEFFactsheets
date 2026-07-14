"""Authoritative NL jurisdictional crosswalk (Build 05).

Aggregates Nadele's NL Identity-overlay crosswalk CSV (CTEF ecoregion -> NL ecoregion)
per the authoritative guide ``NL_CTEF2026_Crosswalk_AI_Ready_Guide.md`` §11.2/§13/§17:
area-weighted overlap in both directions, deduplicating CTEF area by ``LINKID`` and NL
area by ``(XW_PT_INPUT_ID, XW_PT_OID)``. Row counts are never used — only area.

The overlap percentages are authoritative (crosswalk-derived), so the number-fidelity
validator allows them in the prose. This replaces the best-effort ``old_source_map.json``.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

CROSSWALK_DIR = (Path(__file__).resolve().parents[2] / "data" / "labrador" / "tables" / "crosswalk").resolve()
_LAB_INPUT = "NL_LABRADOR_ECODISTRICTS"
SECONDARY_MIN_PCT = 10.0  # secondaries must cover >=10% of the CTEF unit (guide §9)


@dataclass
class CrosswalkMatch:
    nl_unit: str
    ctef_overlap_pct: float  # % of the CTEF unit covered by this NL unit
    nl_overlap_pct: float  # % of the NL unit covered by this CTEF unit
    relationship_type: str
    reliance: str
    rank: int  # 1 = dominant


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip()


def _f(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _csv_path() -> Path:
    matches = sorted(CROSSWALK_DIR.glob("CTEF2026_PT_Crosswalk_ply_NL_*.csv"))
    if not matches:
        raise FileNotFoundError(f"No NL crosswalk CSV in {CROSSWALK_DIR}")
    return matches[-1]


def classify_relationship(ctef_pct: float, nl_pct: float) -> str:
    """Guide §13."""
    if ctef_pct >= 98 and nl_pct >= 98:
        return "near one-to-one match"
    if ctef_pct >= 90 and nl_pct < 90:
        return "CTEF unit mostly within larger NL unit"
    if ctef_pct < 90 and nl_pct >= 90:
        return "NL unit mostly within larger CTEF unit"
    if ctef_pct >= 75 and nl_pct >= 75:
        return "strong partial match"
    if ctef_pct >= 50 or nl_pct >= 50:
        return "moderate split/merge relationship"
    if ctef_pct < 10 and nl_pct < 10:
        return "minor overlap or sliver"
    return "weak or many-to-many relationship"


def _reliance(ctef: float, nl: float, is_dominant: bool, n_matches: int) -> str:
    """Guide §17 — how much to lean on the NL description."""
    if not is_dominant:
        return "secondary context"
    if ctef >= 98 and nl >= 98:
        return "high"
    if ctef >= 90 and nl >= 90:
        return "high"
    if n_matches >= 2 and ctef < 90:
        return "moderate (combine NL descriptions; flag for review)"
    if ctef >= 90 and nl < 90:
        return "moderate-high (NL unit is broader than this CTEF unit)"
    if ctef >= 75:
        return "moderate"
    if ctef >= 50:
        return "low-moderate (split/merge)"
    return "low"


@lru_cache(maxsize=1)
def _aggregate() -> dict[str, list[CrosswalkMatch]]:
    with open(_csv_path(), newline="", encoding="utf-8-sig") as fh:
        rows = [
            r
            for r in csv.DictReader(fh)
            if r.get("XW_PT_INPUT_ID") == _LAB_INPUT and r.get("XW_MATCHED") == "1"
        ]

    overlap: dict[tuple[str, str], float] = defaultdict(float)
    ctef_area: dict[str, float] = defaultdict(float)
    nl_area: dict[str, float] = defaultdict(float)
    seen_link: set[str] = set()
    seen_pt: set[tuple[str, str]] = set()
    for r in rows:
        eco, nl = r["Ecoregion"], r["PT_NL_LAB_Ecoreg"]
        overlap[(eco, nl)] += _f(r["XW_AREA_M2"])
        if r["LINKID"] not in seen_link:
            seen_link.add(r["LINKID"])
            ctef_area[eco] += _f(r["XW_CTEF_AREA_M2"])
        pt_key = (r["XW_PT_INPUT_ID"], r["XW_PT_OID"])
        if pt_key not in seen_pt:
            seen_pt.add(pt_key)
            nl_area[nl] += _f(r["XW_PT_AREA_M2"])

    by_eco: dict[str, list[tuple[str, float, float]]] = defaultdict(list)
    for (eco, nl), ov in overlap.items():
        ca = ctef_area.get(eco, 0.0)
        if not ca:
            continue
        ctef_pct = 100 * ov / ca
        if ctef_pct < SECONDARY_MIN_PCT:
            continue
        na = nl_area.get(nl, 0.0)
        nl_pct = (100 * ov / na) if na else 0.0
        by_eco[eco].append((nl, ctef_pct, nl_pct))

    out: dict[str, list[CrosswalkMatch]] = {}
    for eco, lst in by_eco.items():
        lst.sort(key=lambda x: -x[1])
        out[eco] = [
            CrosswalkMatch(
                nl_unit=nl,
                ctef_overlap_pct=ctef_pct,
                nl_overlap_pct=nl_pct,
                relationship_type=classify_relationship(ctef_pct, nl_pct),
                reliance=_reliance(ctef_pct, nl_pct, i == 0, len(lst)),
                rank=i + 1,
            )
            for i, (nl, ctef_pct, nl_pct) in enumerate(lst)
        ]
    return out


def crosswalk_matches(ctef_ecoregion: str) -> list[CrosswalkMatch]:
    """Ranked NL matches (dominant + secondaries >=10% of the CTEF unit) for a CTEF ecoregion."""
    return _aggregate().get(_norm_lookup(ctef_ecoregion), [])


def _fmt_pct(x: float) -> str:
    """Round a displayed percentage to 1 decimal (whole number if integral)."""
    r = round(float(x), 1)
    return str(int(r)) if r == int(r) else str(r)


def clean_unit_name(name: str) -> str:
    """Normalise spaced en/em/hyphen dashes inside a unit name for display
    (e.g. 'Michikamau – Smallwood' -> 'Michikamau-Smallwood')."""
    return re.sub(r"(?<=[A-Za-z])\s+[–—-]\s+(?=[A-Za-z])", "-", name or "").strip()


def _join(items: list[str]) -> str:
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + ", and " + items[-1]


def change_statement(matches: list[CrosswalkMatch]) -> str:
    """Deterministic 2-4 sentence 'change since the former delineation', built only from the
    crosswalk. Names the dominant + secondary former NL units with their overlap percentages
    and states the nature of the change. Plain declarative (Yukon voice), no em dashes.

    Compares against the former NL/jurisdictional delineation (the map the Atlas descriptions
    use). Overlap percentages are authoritative. A 1995 *national*-framework overlay, if added
    later, would slot into the same statement.
    """
    if not matches:
        return "A comparison with the former ecological delineation is not yet available."

    d = matches[0]
    dname = clean_unit_name(d.nl_unit)
    secondaries = matches[1:]
    remainder = 100.0 - sum(m.ctef_overlap_pct for m in matches)

    sents = [f"The new unit corresponds to about {_fmt_pct(d.ctef_overlap_pct)}% of the former NL {dname} ecoregion."]

    if secondaries:
        parts = [
            f"the former NL {clean_unit_name(m.nl_unit)} ({_fmt_pct(m.ctef_overlap_pct)}%)"
            for m in secondaries
        ]
        tail = ", with minor contributions from smaller former units" if remainder >= 2 else ""
        sents.append(f"The remainder is drawn from {_join(parts)}{tail}.")
    elif remainder >= 2:
        sents.append("A small remainder is drawn from smaller adjacent former units.")

    sec_names = _join([clean_unit_name(m.nl_unit) for m in secondaries]) if secondaries else ""
    if d.relationship_type == "near one-to-one match":
        sents.append(
            f"Its boundaries are essentially unchanged from the former NL {dname} ecoregion, so that "
            "description applies across the unit."
        )
    elif d.relationship_type == "CTEF unit mostly within larger NL unit":
        sents.append(
            f"It is a refinement, a subdivision of the larger former NL {dname} ecoregion, and that "
            "former description applies across most of its area."
        )
    elif secondaries and d.ctef_overlap_pct >= 75:
        sents.append(
            f"It corresponds largely to the former NL {dname} ecoregion, enlarged where it takes in "
            f"part of the former NL {sec_names} ecoregion."
        )
    elif secondaries:
        sents.append(
            f"It merges the former NL {dname} ecoregion with parts of the former NL {sec_names} ecoregion."
        )
    else:
        sents.append(f"It corresponds closely to the former NL {dname} ecoregion.")

    return " ".join(sents)


@lru_cache(maxsize=1)
def _norm_index() -> dict[str, str]:
    return {_norm(k): k for k in _aggregate()}


def _norm_lookup(name: str) -> str:
    return _norm_index().get(_norm(name), name)
