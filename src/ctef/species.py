"""Tree-species indicator value (IndVal) roll-up — Build 10.

Joins Nadele's per-ecodistrict IndVal table (Dufrêne & Legendre 1997 indicator values, summed
per species-group, from the SCANFI forest inventory) to our ecodistricts by the shared 4-digit
number (``DT0703`` <-> ``LINKID ED0703``), then rolls the **General boreal group** up to the
ecoregion as an area-weighted mean, using the same ``area_from_cells_m2`` weight as every other
continuous metric.

Cardinal rule unchanged: the value is deterministic data; the LLM may only restate it. It is a
summed specificity x fidelity score (observed Labrador range ~0 to 180), **not a percentage** —
never render it with ``%`` or as "out of 100". The ecoregion-level area-weighted mean is an
approximation, not a re-computed IndVal, and is labelled as such.

Only **General** is surfaced for the Labrador sheets. The two Eastern groups are correctly ~0
(no temperate species here); the two Western groups (``WesternTemperate`` / ``WesternMontane``)
carry ecologically impossible high values in the source file — their species (Douglas-fir,
subalpine fir, lodgepole/ponderosa pine, Engelmann spruce, western larch/hemlock) do not occur
in Labrador — so those columns are treated as anomalous, withheld from the sheet, and flagged
for the data owner. All five are still computed into the audit record.
"""

from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .datacontract import ContinuousMetric
from .rollup import area_weights, load_manifest

SPECIES_DIR = (Path(__file__).resolve().parents[2] / "data" / "labrador" / "tables" / "species").resolve()
INDVAL_CSV = SPECIES_DIR / "IndVal_groups_ecodistrict.csv"

GROUPS = (
    "General",
    "EasternTemperate",
    "EasternTemperateToBoreal",
    "WesternTemperate",
    "WesternMontane",
)
# Only General is ecologically valid + reportable for Labrador (see module docstring).
REPORTED_GROUP = "General"
GENERAL_METRIC_NAME = "Indicator value (General boreal group)"
# Recorded verbatim so no one reads the number as a freshly computed or capped statistic.
INDVAL_CAVEAT = (
    "Indicator value (IndVal), General boreal group, area-weighted mean of ecodistrict values "
    "(Dufrene and Legendre 1997); a summed indicator score, not a percentage, and an "
    "ecoregion-level approximation rather than a re-computed IndVal."
)


@dataclass
class IndValResult:
    general: ContinuousMetric | None  # the reportable metric (None if coverage failed)
    groups: dict = field(default_factory=dict)  # all five group means (audit record)
    qa_notes: list = field(default_factory=list)
    note: str = ""  # caveat + any coverage / anomaly flag, appended to source_note


def _num_key(code: str) -> str:
    """The 4-digit ecodistrict number, prefix-agnostic: 'ED0703' / 'DT0703' -> '0703'."""
    return re.sub(r"^\D+", "", (code or "").strip())


def _f(v):
    v = (v or "").strip() if isinstance(v, str) else v
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


@lru_cache(maxsize=1)
def _indval_rows() -> dict[str, dict]:
    """IndVal rows keyed by 4-digit number. Empty dict if the file is absent (data-prep step)."""
    if not INDVAL_CSV.exists():
        return {}
    with open(INDVAL_CSV, newline="", encoding="utf-8-sig") as fh:
        return {_num_key(r["Ecodistrict_code"]): r for r in csv.DictReader(fh)}


def _weighted_mean(linkids, rows, weights, group) -> tuple[float | None, list[str]]:
    """Area-weighted mean of a group's summed IndVal over an ecoregion's ecodistricts. Districts
    with a blank value or zero weight self-exclude (like every other continuous roll-up).
    Returns (mean_or_None, list of LINKIDs that had a row but no value for this group)."""
    num = den = 0.0
    blank: list[str] = []
    for lid in linkids:
        row = rows.get(_num_key(lid))
        if row is None:
            continue
        val = _f(row.get(f"IndVal_{group}"))
        w = weights.get(lid, 0.0)
        if val is None:
            blank.append(lid)
            continue
        if w:
            num += val * w
            den += w
    return ((num / den) if den else None), blank


def indval_for_ecoregion(linkids: list[str]) -> IndValResult:
    """Roll the tree-species IndVal up to one ecoregion. If any used ecodistrict has no IndVal
    twin at all, omit the metric and flag it (never silently drop, never substitute a row)."""
    rows = _indval_rows()
    if not rows:
        return IndValResult(general=None, note="")  # file not present; feature simply off

    # Hard coverage assertion: every used ecodistrict must resolve to exactly one DT row.
    missing = [lid for lid in linkids if _num_key(lid) not in rows]
    if missing:
        note = (
            f"Tree-species IndVal omitted: {len(missing)} ecodistrict(s) have no IndVal twin "
            f"({', '.join(sorted(missing))}); species data withheld rather than guessed."
        )
        return IndValResult(general=None, groups={}, qa_notes=[note], note=note)

    weights = area_weights(tuple(linkids))
    groups: dict[str, float | None] = {}
    blank_general: list[str] = []
    for g in GROUPS:
        mean, blank = _weighted_mean(linkids, rows, weights, g)
        groups[g] = mean
        if g == REPORTED_GROUP:
            blank_general = blank

    qa_notes: list[str] = []
    if blank_general:
        qa_notes.append(
            f"IndVal (General): {len(blank_general)} of {len(linkids)} district(s) had no value "
            f"({', '.join(sorted(blank_general))}); excluded from the area-weighted mean."
        )

    general_mean = groups.get(REPORTED_GROUP)
    metric = None
    if general_mean is not None:
        metric = ContinuousMetric(
            name=GENERAL_METRIC_NAME,
            unit="",
            mean=general_mean,
            min=None,
            max=None,
            source="IndVal_groups_ecodistrict.csv",
            qa_note=INDVAL_CAVEAT,
        )

    # Build 12 item 1: the method caveat and the source-column anomaly are INTERNAL. They belong
    # in qa_notes (recorded, fed to the model as constraints, never rendered) — printing either on
    # a factsheet invites a reviewer to doubt the whole sheet.
    qa_notes.append(INDVAL_CAVEAT)
    # Flag the anomalous Western columns if they are non-trivial here (they are impossible for
    # Labrador) so the record carries the warning for the data owner. Eastern ~0 needs no note.
    west = max((groups.get(g) or 0.0) for g in ("WesternTemperate", "WesternMontane"))
    if west >= 1.0:
        qa_notes.append(
            "NOTE for the data owner: the source file's WesternTemperate/WesternMontane columns "
            "show high values here, which is ecologically impossible for Labrador (those species "
            "are absent); those groups are treated as anomalous and withheld pending confirmation."
        )
    # Other groups are deliberately not surfaced — an internal decision, not reader content.
    qa_notes.append(
        "Only the General boreal group is reader-facing; the other four groups are recorded in "
        "species_indval but not printed."
    )

    return IndValResult(general=metric, groups=groups, qa_notes=qa_notes, note="")


@lru_cache(maxsize=1)
def indval_pilot_range() -> tuple[int, int] | None:
    """Observed range of the ecoregion-level General IndVal across the pilot manifest, as the
    scale anchor the reader needs (Build 12 item 3). Deterministic and honest: it is the real
    minimum and maximum of the values we ourselves publish, floored/ceiled to whole numbers so a
    sheet at either extreme never reads as falling outside its own range. **Not** a 0 to 100
    framing and **not** a named threshold: neither exists for a summed indicator score.
    """
    from .rollup import _lookup_rows, resolve_name

    rows = _lookup_rows()
    values: list[float] = []
    for name in load_manifest():
        canonical = resolve_name(name)
        if canonical is None:
            continue
        linkids = [r["LINKID"] for r in rows if r["Ecoregion"] == canonical]
        res = indval_for_ecoregion(linkids)
        if res.general is not None and res.general.mean is not None:
            values.append(res.general.mean)
    if not values:
        return None
    return int(math.floor(min(values))), int(math.ceil(max(values)))
