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


_NL = "Newfoundland and Labrador"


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


@lru_cache(maxsize=1)
def _origins() -> dict[str, list[tuple[str, str, str, float]]]:
    """Per CTEF ecodistrict (LINKID), its dominant former NL/jurisdictional ecoregion.

    Returns {normalised CTEF ecoregion -> [(linkid, ecodistrict_name, former_nl_ecoregion,
    pct), ...]} where pct is the share of that ecodistrict's area drawn from the former unit.
    Only NL Labrador ecodistricts appear (the crosswalk's input is NL-only); QC/Nunavut
    ecodistricts are absent and handled as 'description pending' downstream.
    """
    with open(_csv_path(), newline="", encoding="utf-8-sig") as fh:
        rows = [
            r
            for r in csv.DictReader(fh)
            if r.get("XW_PT_INPUT_ID") == _LAB_INPUT and r.get("XW_MATCHED") == "1"
        ]

    # Per LINKID: overlap area by former NL ecoregion, the CTEF ecodistrict area, and names.
    overlap: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    link_ctef_area: dict[str, float] = {}
    link_name: dict[str, str] = {}
    link_eco: dict[str, str] = {}
    for r in rows:
        lid = r["LINKID"]
        overlap[lid][r["PT_NL_LAB_Ecoreg"]] += _f(r["XW_AREA_M2"])
        link_ctef_area[lid] = _f(r["XW_CTEF_AREA_M2"])
        link_name[lid] = (r.get("Ecodistrict") or "").strip()
        link_eco[lid] = r["Ecoregion"]

    out: dict[str, list[tuple[str, str, str, float]]] = defaultdict(list)
    for lid, by_former in overlap.items():
        former, ov = max(by_former.items(), key=lambda kv: kv[1])
        denom = link_ctef_area.get(lid) or sum(by_former.values())
        pct = (100.0 * ov / denom) if denom else 0.0
        out[_norm(link_eco[lid])].append(
            (lid, link_name[lid], clean_unit_name(former), pct)
        )
    for eco in out:
        out[eco].sort(key=lambda t: t[1].casefold())  # by ecodistrict name
    return out


def ecodistrict_origins(ctef_ecoregion: str):
    """List of EcodistrictOrigin for a CTEF ecoregion's NL ecodistricts (dominant former unit)."""
    from .datacontract import EcodistrictOrigin

    return [
        EcodistrictOrigin(name=name, linkid=lid, former_nl_ecoregion=former, pct=pct)
        for lid, name, former, pct in _origins().get(_norm(ctef_ecoregion), [])
    ]


def _fmt_pct(x: float) -> str:
    """Round a displayed percentage to 1 decimal (whole number if integral)."""
    r = round(float(x), 1)
    return str(int(r)) if r == int(r) else str(r)


def clean_unit_name(name: str) -> str:
    """Normalise spaced en/em/hyphen dashes inside a unit name for display
    (e.g. 'Michikamau – Smallwood' -> 'Michikamau-Smallwood')."""
    return re.sub(r"(?<=[A-Za-z])\s+[–—-]\s+(?=[A-Za-z])", "-", name or "").strip()


def _same_name(a: str, b: str) -> str:
    """True when two unit names are the same up to dash/whitespace/case normalisation."""
    return _norm(a).casefold() == _norm(b).casefold()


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


def nonnl_ecodistrict_counts(fdata) -> list[tuple[str, int]]:
    """Non-NL jurisdictions and how many distinct ecodistricts fall in each, excluding
    names that also appear in NL (border-split slivers of an NL district). Sorted desc."""
    eds = list(getattr(fdata, "ecodistricts", []) or [])
    nl_names = {e.name for e in eds if e.jurisdiction == _NL}
    by_juris: dict[str, set] = defaultdict(set)
    for e in eds:
        if e.jurisdiction != _NL and e.name not in nl_names:
            by_juris[e.jurisdiction].add(e.name)
    return sorted(((j, len(n)) for j, n in by_juris.items()), key=lambda x: -x[1])


def _fmt_group(names_pcts: list[tuple[str, float]]) -> str:
    """'A, B and C (100% each)' when all share a rounded %, else 'A (99%), B (100%)'."""
    rounded = [_fmt_pct(p) for _, p in names_pcts]
    names = [n for n, _ in names_pcts]
    if len(set(rounded)) == 1:
        each = " each" if len(names) > 1 else ""
        return f"{_join(names)} ({rounded[0]}%{each})"
    return _join([f"{n} ({r}%)" for (n, _), r in zip(names_pcts, rounded)])


def _origin_sentence(origins: list) -> str:
    """Sentence 2: which CTEF ecodistricts derive from which former NL ecoregion."""
    if not origins:
        return ""
    if len(origins) == 1:
        o = origins[0]
        return (
            f"Its single ecodistrict, {o.name}, is drawn from the former NL "
            f"{clean_unit_name(o.former_nl_ecoregion)} ecoregion ({_fmt_pct(o.pct)}%)."
        )
    groups: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for o in origins:
        groups[clean_unit_name(o.former_nl_ecoregion)].append((o.name, o.pct))
    ordered = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0].casefold()))
    clauses = []
    for i, (former, items) in enumerate(ordered):
        lead = "come from" if i == 0 else "from"
        clauses.append(f"{_fmt_group(items)} {lead} the former NL {former}")
    return "By ecodistrict, " + "; ".join(clauses) + "."


def _former_join(matches: list) -> str:
    """'M% from the former NL X (and P% from the former NL Y)'."""
    return _join(
        [
            f"{_fmt_pct(m.ctef_overlap_pct)}% from the former NL {clean_unit_name(m.nl_unit)}"
            for m in matches
        ]
    )


def _composition_sentence(subject: str, new_name: str, matches: list) -> str:
    """Sentence 1, framed as the composition of the NEW unit (Build 09 A3). `subject` is a
    lowercase noun phrase ('this unit' / "this unit's Labrador portion"). Branches on whether
    the dominant former unit shares the new unit's name so the different-name case reads as a
    deliberate re-composition, not an error."""
    dom = matches[0]
    dname = clean_unit_name(dom.nl_unit)
    dpct = _fmt_pct(dom.ctef_overlap_pct)
    secondaries = matches[1:]
    subj_cap = subject[0].upper() + subject[1:]
    same_dom = _same_name(dname, new_name)
    same_sec = next((m for m in secondaries if _same_name(clean_unit_name(m.nl_unit), new_name)), None)

    # Same name, near one-to-one: identity continuity holds.
    if same_dom and dom.ctef_overlap_pct >= 95:
        s = f"{subj_cap} is essentially the former NL {dname}, with {dpct}% of its area carried over"
        if secondaries:
            s += f"; the remainder is drawn from {_former_join(secondaries)}"
        return s + "."

    # Same name, but a real split.
    if same_dom:
        s = f"About {dpct}% of {subject} is drawn from the former NL {dname}"
        if secondaries:
            s += f", and {_former_join(secondaries)}"
        return s + "."

    # Different-name dominant while the new name survives as a secondary: flag it explicitly
    # so it does not read as a mislabel (the Nipishish-Goose case).
    if same_sec:
        others = [m for m in secondaries if m is not same_sec]
        s = (
            f"Despite the shared name, most of {subject} is drawn from a different former "
            f"ecoregion: about {dpct}% comes from the former NL {dname}, and "
            f"{_fmt_pct(same_sec.ctef_overlap_pct)}% from the former NL {clean_unit_name(same_sec.nl_unit)}"
        )
        if others:
            s += f", with {_former_join(others)}"
        return s + "."

    # Plain different-name composition. Special-case a single (near-)complete source so the
    # phrasing does not read as an awkward "about 100%".
    if not secondaries:
        if dom.ctef_overlap_pct >= 99.95:
            return f"{subj_cap} is drawn entirely from the former NL {dname} ecoregion (100%)."
        if dom.ctef_overlap_pct >= 99:
            return f"{subj_cap} is drawn almost entirely from the former NL {dname} ecoregion ({dpct}%)."
        return f"About {dpct}% of {subject} is drawn from the former NL {dname} ecoregion."
    return f"About {dpct}% of {subject} is drawn from the former NL {dname}, and {_former_join(secondaries)}."


def change_section(fdata) -> str:
    """Deterministic, per-ecoregion-unique 'change since the former delineation' (Build 09).

    Sentence 1 describes the composition of the NEW unit (directionally unambiguous, with an
    explicit flag when the dominant former unit is differently named); sentence 2 gives the
    per-ecodistrict origin. For a majority-non-NL (cross-border, jurisdiction-owned) unit, the
    composition is scoped to the Labrador portion and a single closing clause points at the
    owning jurisdiction's (pending) sources, collapsing the old double 'pending'. Plain
    declarative (Yukon voice), no em/en dashes; every percentage carries a % symbol.
    """
    matches = list(getattr(fdata, "crosswalk_matches", []) or [])
    if not matches:
        return "A comparison with the former ecological delineation is not yet available."

    juris = list(getattr(fdata, "jurisdictions", []) or [])
    owner, owner_pct = juris[0] if juris else (_NL, 100.0)
    nl_majority = owner == _NL
    new_name = clean_unit_name(getattr(fdata, "ecoregion_name", ""))
    subject = "this unit" if nl_majority else "this unit's Labrador portion"

    sents: list[str] = [_composition_sentence(subject, new_name, matches)]

    origin = _origin_sentence(list(getattr(fdata, "ecodistrict_origins", []) or []))
    if origin:
        sents.append(origin)

    if nl_majority:
        nonnl = nonnl_ecodistrict_counts(fdata)
        if nonnl:
            tot = sum(c for _, c in nonnl)
            verb = "ecodistrict lies" if tot == 1 else "ecodistricts lie"
            if len(nonnl) == 1:
                j, c = nonnl[0]
                sents.append(f"A further {c} {verb} in {j}, with descriptions pending.")
            else:
                parts = _join([f"{c} in {j}" for j, c in nonnl])
                sents.append(
                    f"A further {tot} {verb} outside Newfoundland and Labrador ({parts}), "
                    "with descriptions pending."
                )
    else:
        # Owning jurisdiction (e.g. Quebec) portion: one honest closing clause (no double pending).
        count = dict(nonnl_ecodistrict_counts(fdata)).get(owner, 0)
        has_cerq = owner == "Quebec" and any(
            getattr(e, "document", "").startswith("CERQ") for e in getattr(fdata, "excerpts", []) or []
        )
        if has_cerq:
            tail = "is described from decoded CERQ Level 3/4 abiotic attributes"  # Build 11
        else:
            tail = f"is described from {owner} sources, which are not yet extracted"
        sents.append(
            f"The {owner} portion ({_fmt_pct(owner_pct)}%, {count} ecodistricts) {tail}."
        )

    return " ".join(sents)


@lru_cache(maxsize=1)
def _norm_index() -> dict[str, str]:
    return {_norm(k): k for k in _aggregate()}


def _norm_lookup(name: str) -> str:
    return _norm_index().get(_norm(name), name)
