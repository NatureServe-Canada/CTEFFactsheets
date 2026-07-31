"""Data contract for one ecoregion's factsheet inputs.

Everything downstream consumes ``FactsheetData``. It carries the structures the ecodistrict
roll-up produces:

* ``ContinuousMetric`` — an area-weighted mean plus a min…max range (e.g. MAT, MAP).
* ``CategoricalMetric`` — class composition (e.g. land cover), each a ``ClassShare``.

Numbers are stored at **full precision**; display rounding happens only at the prompt
boundary (``prompt.py``) and the number-fidelity validator (``validate.py``) matches
precision-aware, so faithful model rounding is accepted while fabrications are caught.

``crosswalk`` and ``comparisons`` are kept for forward-compatibility but stay empty/None
until an authoritative new-to-old crosswalk and parallel 1995 values are delivered;
``old_ecoregion`` seeds the qualitative "change since 1995" slot in the meantime.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Literal, Optional

ChangeType = Literal["unchanged", "merged", "split", "renamed"]


@dataclass
class ClassShare:
    """One class of a categorical variable within an ecoregion."""

    label: str
    proportion: float  # 0..1, of mapped/data-covered area
    area_m2: float


@dataclass
class ContinuousMetric:
    """An area-weighted continuous variable rolled up to the ecoregion."""

    name: str
    unit: str
    mean: Optional[float]
    min: Optional[float]
    max: Optional[float]
    source: str  # originating CSV (audit trail)
    coverage: Optional[float] = None  # Σ area_from_cells / Σ zone_area — QA flag
    qa_note: str = ""


@dataclass
class CategoricalMetric:
    """A categorical variable's class composition, sorted by descending share."""

    name: str
    classes: list[ClassShare]
    source: str
    coverage: Optional[float] = None
    qa_note: str = ""
    # Why this variable's class labels cannot be shown, or "" when they are fine. A variable
    # whose labels are raw source codes, or where several distinct classes share one label,
    # can produce neither a true sentence nor a meaningful panel row, so it is withheld from
    # both while its values stay on the record for audit.
    label_quality: str = ""


@dataclass
class EcodistrictInfo:
    """One constituent CTEF ecodistrict of an ecoregion (from the lookup)."""

    name: str
    linkid: str
    jurisdiction: str  # first-language PRNAME token, e.g. "Newfoundland and Labrador"
    area_m2: float


@dataclass
class EcodistrictOrigin:
    """Which former NL/jurisdictional ecoregion a CTEF ecodistrict was drawn from
    (dominant match from the NL crosswalk). QC ecodistricts have no NL origin."""

    name: str  # CTEF ecodistrict name
    linkid: str
    former_nl_ecoregion: str  # cleaned display name
    pct: float  # % of this ecodistrict's area drawn from that former unit


@dataclass
class CrosswalkRecord:
    new_id: str
    new_name: str
    old_names: list[str]
    proportions: dict[str, float]
    change_type: ChangeType
    note: str = ""


@dataclass
class SourceExcerpt:
    """Style / qualitative material only — numbers are never trusted from here."""

    text: str
    document: str
    kind: str = "qualitative"
    # Per-excerpt caveat shown to the model. Atlas excerpts describe the FORMER unit;
    # CERQ excerpts carry decoded abiotic attributes for the Quebec component.
    caveat: str = "former ecoregion; new unit is a re-composition"
    # Share of the unit this source actually accounts for. The budget floor guarantees
    # a small contributor is present, which makes its text volume over-represent it; this is what
    # the model must weight its prose by instead.
    overlap_pct: Optional[float] = None


@dataclass
class ComparisonPair:
    """Old (1995) vs new value for one metric (unused until the parallel set arrives)."""

    metric_name: str
    value_1995: str
    value_now: str
    pct_change: str


@dataclass
class FactsheetData:
    ecoregion_id: str
    ecoregion_name: str
    ecozone_name: str
    continuous: list[ContinuousMetric] = field(default_factory=list)
    categorical: list[CategoricalMetric] = field(default_factory=list)
    excerpts: list[SourceExcerpt] = field(default_factory=list)
    comparisons: list[ComparisonPair] = field(default_factory=list)
    crosswalk: Optional[CrosswalkRecord] = None
    old_ecoregion: str = ""  # qualitative change seed (verified cases only)
    # Authoritative NL jurisdictional crosswalk matches (crosswalk.CrosswalkMatch objects).
    crosswalk_matches: list = field(default_factory=list)
    source_note: str = ""  # e.g. "Nature Atlas Vol 2 pending" for unmatched NL units
    qa_notes: list[str] = field(default_factory=list)
    ecodistrict_ids: list[str] = field(default_factory=list)
    ecodistrict_names: list[str] = field(default_factory=list)  # from lookup, sorted A-Z
    # Per-ecodistrict detail (name, linkid, jurisdiction, area).
    ecodistricts: list[EcodistrictInfo] = field(default_factory=list)
    # Jurisdiction split (PRNAME weighted by Shape_Area), sorted desc: [(name, pct), ...].
    jurisdictions: list = field(default_factory=list)
    # Per-ecodistrict former-NL origin (crosswalk-derived); NL ecodistricts only.
    ecodistrict_origins: list = field(default_factory=list)
    # Tree-species IndVal by group (all five, audit record); only General is reader-facing.
    species_indval: dict = field(default_factory=dict)
    # APA references for the datasets this sheet actually used; each is a dict with
    # key / apa / verified / stated_in, so the rendered list stays auditable.
    references: list = field(default_factory=list)
    # Per-source budget accounting: chars available/fed/truncated per source. Internal.
    source_budget: list = field(default_factory=list)
    total_area_km2: Optional[float] = None
    status: str = ""


def slugify(name: str) -> str:
    """Filesystem-safe id from an ecoregion name."""
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


# ---------------------------------------------------------------------------
# (De)serialisation — tolerant: unknown keys (e.g. the legacy "metrics") are
# ignored, new fields default to empty, so old fixtures still load.
# ---------------------------------------------------------------------------

def from_dict(d: dict) -> FactsheetData:
    cw = d.get("crosswalk")
    return FactsheetData(
        ecoregion_id=d["ecoregion_id"],
        ecoregion_name=d["ecoregion_name"],
        ecozone_name=d["ecozone_name"],
        continuous=[ContinuousMetric(**c) for c in d.get("continuous", [])],
        categorical=[
            CategoricalMetric(
                name=c["name"],
                classes=[ClassShare(**s) for s in c.get("classes", [])],
                source=c.get("source", ""),
                coverage=c.get("coverage"),
                qa_note=c.get("qa_note", ""),
                label_quality=c.get("label_quality", ""),
            )
            for c in d.get("categorical", [])
        ],
        excerpts=[SourceExcerpt(**e) for e in d.get("excerpts", [])],
        comparisons=[ComparisonPair(**c) for c in d.get("comparisons", [])],
        crosswalk=CrosswalkRecord(**cw) if cw else None,
        old_ecoregion=d.get("old_ecoregion", ""),
        source_note=d.get("source_note", ""),
        qa_notes=list(d.get("qa_notes", [])),
        ecodistrict_ids=list(d.get("ecodistrict_ids", [])),
        ecodistrict_names=list(d.get("ecodistrict_names", [])),
        ecodistricts=[EcodistrictInfo(**e) for e in d.get("ecodistricts", [])],
        jurisdictions=[tuple(j) for j in d.get("jurisdictions", [])],
        ecodistrict_origins=[EcodistrictOrigin(**o) for o in d.get("ecodistrict_origins", [])],
        species_indval=dict(d.get("species_indval", {})),
        references=list(d.get("references", [])),
        source_budget=list(d.get("source_budget", [])),
        total_area_km2=d.get("total_area_km2"),
        status=d.get("_status", d.get("status", "")),
    )


def to_dict(f: FactsheetData) -> dict:
    out: dict = {
        "ecoregion_id": f.ecoregion_id,
        "ecoregion_name": f.ecoregion_name,
        "ecozone_name": f.ecozone_name,
        "total_area_km2": f.total_area_km2,
        "continuous": [vars(c) for c in f.continuous],
        "categorical": [
            {
                "name": c.name,
                "source": c.source,
                "coverage": c.coverage,
                "qa_note": c.qa_note,
                "label_quality": c.label_quality,
                "classes": [vars(s) for s in c.classes],
            }
            for c in f.categorical
        ],
        "excerpts": [vars(e) for e in f.excerpts],
        "comparisons": [vars(c) for c in f.comparisons],
        "crosswalk": vars(f.crosswalk) if f.crosswalk else None,
        "old_ecoregion": f.old_ecoregion,
        "crosswalk_matches": [vars(m) for m in f.crosswalk_matches],
        "source_note": f.source_note,
        "qa_notes": list(f.qa_notes),
        "ecodistrict_ids": list(f.ecodistrict_ids),
        "ecodistrict_names": list(f.ecodistrict_names),
        "ecodistricts": [vars(e) for e in f.ecodistricts],
        "jurisdictions": [list(j) for j in f.jurisdictions],
        "ecodistrict_origins": [vars(o) for o in f.ecodistrict_origins],
        "species_indval": dict(f.species_indval),
        "references": list(f.references),
        "source_budget": list(f.source_budget),
    }
    if f.status:
        out["_status"] = f.status
    return out


def from_json(s: str) -> FactsheetData:
    return from_dict(json.loads(s))


def to_json(f: FactsheetData) -> str:
    return json.dumps(to_dict(f), ensure_ascii=False, indent=2)
