"""Data contract for one ecoregion's factsheet inputs (brief §3).

This is the seam that lets the pipeline be built and tested before Nadele's real
tables arrive: everything downstream consumes ``FactsheetData``. When the real
tables land they replace ``data/labrador/sample_factsheet_data.json`` and nothing
else changes.

Design notes
------------
* ``Metric.value`` and ``ComparisonPair`` values are kept as **strings** so the
  exact authoritative formatting (e.g. "-1.3", "45,000", "−5.3%") is preserved
  verbatim. The number-fidelity validator normalises for comparison; storage
  stays faithful to the table.
* The ecodistrict -> ecoregion -> ecozone roll-up is anticipated in the model
  only (``ecodistrict_ids`` + ``ecozone_name``); Phase 1 implements no roll-up
  logic.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Literal

ChangeType = Literal["unchanged", "merged", "split", "renamed"]


@dataclass
class Metric:
    """One authoritative number. ``source`` is always a Nadele table id."""

    name: str
    value: str
    unit: str
    source: str


@dataclass
class CrosswalkRecord:
    """The new<->old change ledger for one ecoregion."""

    new_id: str
    new_name: str
    old_names: list[str]
    proportions: dict[str, float]
    change_type: ChangeType
    note: str = ""


@dataclass
class SourceExcerpt:
    """Style / qualitative material only — no numbers are ever trusted from here."""

    text: str
    document: str
    kind: str = "qualitative"


@dataclass
class ComparisonPair:
    """Old (1995) vs new value for one metric."""

    metric_name: str
    value_1995: str
    value_now: str
    pct_change: str


@dataclass
class FactsheetData:
    ecoregion_id: str
    ecoregion_name: str
    ecozone_name: str
    metrics: list[Metric]
    crosswalk: CrosswalkRecord
    excerpts: list[SourceExcerpt]
    comparisons: list[ComparisonPair]
    # Roll-up anticipation only (no Phase-1 logic).
    ecodistrict_ids: list[str] = field(default_factory=list)
    # Carries the PLACEHOLDER marker on sample data.
    status: str = ""


# ---------------------------------------------------------------------------
# (De)serialisation — explicit, so unexpected keys fail loudly rather than
# silently flowing into the prompt.
# ---------------------------------------------------------------------------

def from_dict(d: dict) -> FactsheetData:
    return FactsheetData(
        ecoregion_id=d["ecoregion_id"],
        ecoregion_name=d["ecoregion_name"],
        ecozone_name=d["ecozone_name"],
        metrics=[Metric(**m) for m in d.get("metrics", [])],
        crosswalk=CrosswalkRecord(**d["crosswalk"]),
        excerpts=[SourceExcerpt(**e) for e in d.get("excerpts", [])],
        comparisons=[ComparisonPair(**c) for c in d.get("comparisons", [])],
        ecodistrict_ids=list(d.get("ecodistrict_ids", [])),
        status=d.get("_status", d.get("status", "")),
    )


def to_dict(f: FactsheetData) -> dict:
    out: dict = {
        "ecoregion_id": f.ecoregion_id,
        "ecoregion_name": f.ecoregion_name,
        "ecozone_name": f.ecozone_name,
        "metrics": [vars(m) for m in f.metrics],
        "crosswalk": vars(f.crosswalk),
        "excerpts": [vars(e) for e in f.excerpts],
        "comparisons": [vars(c) for c in f.comparisons],
        "ecodistrict_ids": list(f.ecodistrict_ids),
    }
    if f.status:
        out["_status"] = f.status
    return out


def from_json(s: str) -> FactsheetData:
    return from_dict(json.loads(s))


def to_json(f: FactsheetData) -> str:
    return json.dumps(to_dict(f), ensure_ascii=False, indent=2)
