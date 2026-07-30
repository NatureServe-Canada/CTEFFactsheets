"""Quebec CERQ evidence module — Build 11 (mirrors ``sources.py``).

Quebec describes its territory through the CERQ (Cadre écologique de référence du Québec) as
**coded abiotic attributes**. The QC crosswalk carries the codes per ecodistrict; the
``CR_DOM_*`` tables decode them. This module does the deterministic decode and aggregates a
compact, area-weighted evidence bundle for the Quebec component of an ecoregion, following
``data/quebec/QC_CTEF2026_Crosswalk_AI_Ready_Guide_v1.1_Covenant.md``.

Division of work (guide §2): deterministic code decodes and aggregates; the language model only
interprets the already-decoded terms into English prose (keeping proper names French). CERQ
attributes are **qualitative** — no numbers enter the bundle text, so nothing new to validate.
Only landform/morphology/deposit/geology/relief (abiotic) come from CERQ; vegetation still leans
on the deterministic land-cover panel + IndVal.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .datacontract import SourceExcerpt

QC_ROOT = (Path(__file__).resolve().parents[2] / "data" / "quebec").resolve()
CROSSWALK_DIR = QC_ROOT / "tables" / "crosswalk"
DOM_DIR = QC_ROOT / "tables" / "cr_dom"

VALID_INPUT_ID = "QC_CERQ2026_NIV4_DISTRICT_ECOLOGIQUE"
CERQ_SOURCE = "CERQ (Cadre écologique de référence du Québec)"
CERQ_CAVEAT = "decoded CERQ Level 3/4 abiotic attributes; Quebec component; abiotic only, coarser than the Atlas"
# Reader-facing source_note clause (Build 12 item 1 compresses the Build 11 wording; the full
# "abiotic only, coarser than the Nature Atlas" explanation now lives in the references block).
CERQ_FRAGMENT = "the Quebec portion from CERQ Level 3/4 abiotic attributes"

# Crosswalk field -> CR_DOM table (guide §11). ZONE_TER is deliberately excluded (guide §4.4).
_FIELD_DOMAIN = {
    "PT_QC_N3_FORME": "FORME",
    "PT_QC_N4_FORME": "FORME",
    "PT_QC_N3_MORPHO": "MORPHO",
    "PT_QC_N4_MORPHO": "MORPHO",
    "PT_QC_N3_DEPOT": "DEPOT",
    "PT_QC_N4_DEPOT": "DEPOT",
    "PT_QC_N3_GEOLO": "GEOLOGIE",
    "PT_QC_N4_GEOLO": "GEOLOGIE",
    "PT_QC_N4_STRUCTURE": "STRUCTURE_RELIEF",
    "PT_QC_N3_SALINITE": "SALINITE",
    "PT_QC_N3_COURANT": "COURANT",
}
# The abiotic attributes summarised (dominant, area-weighted) in the bundle, using the finer N4
# codes where present. (label, crosswalk field, domain table)
_ABIOTIC = [
    ("landforms", "PT_QC_N4_FORME", "FORME"),
    ("surface morphology", "PT_QC_N4_MORPHO", "MORPHO"),
    ("surface deposits", "PT_QC_N4_DEPOT", "DEPOT"),
    ("bedrock geology", "PT_QC_N4_GEOLO", "GEOLOGIE"),
    ("relief structure", "PT_QC_N4_STRUCTURE", "STRUCTURE_RELIEF"),
]


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip()


def _f(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


@lru_cache(maxsize=None)
def _dom_table(name: str) -> dict[str, str]:
    """{CODE -> French decoded phrase}. Strips the '<CODE> : ' prefix from DESCRIPTIO (guide §12)."""
    path = DOM_DIR / f"CR_DOM_{name}.csv"
    out: dict[str, str] = {}
    if not path.exists():
        return out
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            code = (r.get("CODE") or "").strip()
            desc = (r.get("DESCRIPTIO") or "").strip()
            if code and desc.startswith(code):
                desc = desc[len(code):].lstrip(" :").strip()
            elif " : " in desc:  # blank-code NA row: 'NA : ...'
                desc = desc.split(" : ", 1)[1].strip()
            if code:
                out[code] = desc
    return out


def _csv_path() -> Path | None:
    matches = sorted(CROSSWALK_DIR.glob("CTEF2026_PT_Crosswalk_ply_QC_*.csv"))
    return matches[-1] if matches else None


@lru_cache(maxsize=1)
def _rows_by_ecoregion() -> dict[str, list[dict]]:
    """All QC crosswalk rows, indexed by normalised Ecoregion name."""
    path = _csv_path()
    if path is None:
        return {}
    idx: dict[str, list[dict]] = defaultdict(list)
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            idx[_norm(r.get("Ecoregion", ""))].append(r)
    return idx


@dataclass
class CerqBundle:
    present: bool = False  # True when the ecoregion has a Quebec component with valid CERQ rows
    excerpt: SourceExcerpt | None = None
    note: str = ""  # source_note fragment (coverage / unresolved flags)
    unresolved: list = field(default_factory=list)


def _dominant(rows: list[dict], field_name: str, table: dict[str, str], unresolved: set) -> list[str]:
    """Decoded values for one attribute, ordered by intersected area (XW_AREA_M2), deduplicated.
    Unresolved codes are collected (never guessed) and skipped."""
    area: dict[str, float] = defaultdict(float)
    for r in rows:
        code = (r.get(field_name) or "").strip()
        if not code or code.upper() == "NA":
            continue
        phrase = table.get(code)
        if phrase is None:
            unresolved.add((field_name, code))
            continue
        area[phrase] += _f(r.get("XW_AREA_M2"))
    return [p for p, _a in sorted(area.items(), key=lambda kv: -kv[1])]


def _names(rows: list[dict], field_name: str, limit: int | None = None) -> list[str]:
    """Distinct unit names present, ordered by intersected area, verbatim (French)."""
    area: dict[str, float] = defaultdict(float)
    for r in rows:
        nm = (r.get(field_name) or "").strip()
        if nm:
            area[nm] += _f(r.get("XW_AREA_M2"))
    ordered = [n for n, _a in sorted(area.items(), key=lambda kv: -kv[1])]
    return ordered[:limit] if limit else ordered


def _bundle_text(rows: list[dict]) -> tuple[str, list]:
    """Build the compact decoded evidence text (no numbers) + unresolved-code list."""
    # No digits anywhere in the bundle: CERQ introduces no numbers (guide), and the model must
    # not reproduce a count or a "Level N" token as if it were an authoritative quantity.
    unresolved: set = set()
    lines: list[str] = [
        "Decoded CERQ (Cadre écologique de référence du Québec) abiotic attributes for the "
        "Quebec component. These are French descriptors to render in English; keep proper unit "
        "names (provinces, ensembles, districts) in their original French spelling. Do not state "
        "any count or level number."
    ]
    n1 = _names(rows, "PT_QC_N1_NOM_PROV_N")
    n2 = _names(rows, "PT_QC_N2_NOM_REG_NA", limit=4)
    n3 = _names(rows, "PT_QC_N3_NOM_ENS_PH", limit=6)
    n4 = _names(rows, "PT_QC_N4_NOM_DIST_E", limit=6)
    if n1:
        lines.append(f"Natural province: {'; '.join(n1)}.")
    if n2:
        lines.append(f"Natural regions: {'; '.join(n2)}.")
    if n3:
        lines.append(f"Main physiographic ensembles: {'; '.join(n3)}.")
    for label, fld, dom in _ABIOTIC:
        vals = _dominant(rows, fld, _dom_table(dom), unresolved)
        if vals:
            lines.append(f"Dominant {label}, most to least extensive: {'; '.join(vals[:5])}.")
    if n4:
        lines.append(f"Representative ecological districts: {'; '.join(n4)}.")
    return "\n".join(lines), sorted(unresolved)


def jurisdiction_fragments(fdata, cerq: CerqBundle) -> tuple[list[str], list[str]]:
    """Source-note clauses for the parts of a unit outside Newfoundland and Labrador, plus the
    internal qa notes. The Quebec portion cites decoded CERQ; other jurisdictions (e.g. Nunavut)
    stay undescribed until their source is wired. Coverage gaps are disclosed in qa, never faked.

    Returns (reader-facing fragments, qa notes) — Build 12 item 1 keeps the counts and the
    coverage-gap wording out of the reader-facing note.
    """
    from .crosswalk import nonnl_ecodistrict_counts

    fragments: list[str] = []
    for jur, _count in nonnl_ecodistrict_counts(fdata):
        if jur == "Quebec" and cerq.present:
            fragments.append(CERQ_FRAGMENT)
        else:
            fragments.append(f"the {jur} portion not yet described")
    return fragments, ([cerq.note] if cerq.note else [])


@dataclass
class CerqCorrespondence:
    """What the CTEF unit's Quebec part corresponds to in Quebec's own framework: how many CERQ
    ecological districts (the CERQ Level 4 unit, ``NOM_DIST_E`` = *district écologique*) it takes
    in, and the natural province (Level 1) they sit in. Both are deterministic crosswalk facts,
    so the count is an authoritative number the change section may state (Build 12 item 2)."""

    district_count: int
    province: str  # dominant natural province, verbatim French
    single_province: bool  # False when the unit straddles more than one natural province


def cerq_correspondence(ecoregion_name: str) -> CerqCorrespondence | None:
    """The Quebec-side correspondence for an ecoregion, or None when it has no Quebec component.

    Districts are counted by distinct ``PT_QC_N4_ID_NIV_04`` (one id per CERQ district polygon),
    never by crosswalk row: a district straddling two CTEF ecodistricts produces two rows.
    """
    rows = [
        r
        for r in _rows_by_ecoregion().get(_norm(ecoregion_name), [])
        if r.get("XW_PT_INPUT_ID") == VALID_INPUT_ID
    ]
    if not rows:
        return None
    districts = {d for r in rows if (d := (r.get("PT_QC_N4_ID_NIV_04") or "").strip())}
    provinces: dict[str, float] = defaultdict(float)
    for r in rows:
        if p := (r.get("PT_QC_N1_NOM_PROV_N") or "").strip():
            provinces[p] += _f(r.get("XW_AREA_M2"))
    if not districts or not provinces:
        return None
    ordered = sorted(provinces.items(), key=lambda kv: -kv[1])
    return CerqCorrespondence(
        district_count=len(districts),
        province=ordered[0][0],
        single_province=len(ordered) == 1,
    )


def cerq_bundle(ecoregion_name: str) -> CerqBundle:
    """Compact decoded CERQ evidence bundle for an ecoregion's Quebec component, or an
    empty (not-present) bundle for a purely non-Quebec ecoregion."""
    rows = _rows_by_ecoregion().get(_norm(ecoregion_name), [])
    if not rows:
        return CerqBundle(present=False)  # QC_NOT_PRESENT

    valid = [r for r in rows if r.get("XW_PT_INPUT_ID") == VALID_INPUT_ID]
    blank = len(rows) - len(valid)
    if not valid:
        # Quebec present but no decodable CERQ attributes anywhere — genuinely pending, not faked.
        return CerqBundle(present=False, note="Quebec portion CERQ codes are blank; description pending.")

    text, unresolved = _bundle_text(valid)
    excerpt = SourceExcerpt(text=text, document=CERQ_SOURCE, kind="qualitative", caveat=CERQ_CAVEAT)

    flags: list[str] = []
    if blank:
        flags.append(f"{blank} Quebec overlay piece(s) lack CERQ attributes (coverage gap, not absence)")
    if unresolved:
        codes = ", ".join(f"{fld}={code}" for fld, code in unresolved)
        flags.append(f"unresolved CERQ code(s) left undecoded rather than guessed ({codes})")
    note = ("; ".join(flags) + ".") if flags else ""
    return CerqBundle(present=True, excerpt=excerpt, note=note, unresolved=unresolved)
