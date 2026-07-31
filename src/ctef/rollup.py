"""Deterministic roll-up from ecodistricts to one ecoregion.

Responsibility: turn the per-ecodistrict metric tables (the ClORP metrics package) into a single
``FactsheetData``. This module is the only producer of quantities in the system. Nothing
downstream computes a number; the language model may only restate what this module produced.

Aggregation follows the metrics package README, and the rules are statistical, not stylistic:

* Continuous variables combine as an area-weighted mean, weighted by the area the raster
  actually covered, not by polygon area. A district where the raster had no data contributes
  nothing, rather than contributing a zero. The reported range is the minimum of the minima and
  the maximum of the maxima across districts.
* Medians and percentile thresholds are never averaged: the mean of two medians is not the
  median of the union, so a higher-level median can only come from re-running the source raster.
* Categorical variables combine by summing class areas and dividing by the summed mapped area,
  never by averaging per-district proportions, which would weight a small district the same as
  a large one.
* Total area is the summed polygon area, converted to square kilometres.

Invariant: every metric records the source CSV it came from, so any number on a factsheet can
be traced back to a file and a row.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from .datacontract import (
    CategoricalMetric,
    ClassShare,
    ContinuousMetric,
    EcodistrictInfo,
    FactsheetData,
    slugify,
)

DATA_ROOT = (Path(__file__).resolve().parents[2] / "data" / "labrador").resolve()
TABLES = DATA_ROOT / "tables"
METRICS_DIR = TABLES / "ecodistrict_metrics"
LOOKUP = TABLES / "Ecodistrict_ply83_pnt23.csv"
MANIFEST = DATA_ROOT / "labrador_ecoregions.txt"

# (csv var, display name, unit). Units are cosmetic (prose only); "" where not
# meaningfully unit-bearing.
CONTINUOUS: list[tuple[str, str, str]] = [
    ("MAT", "Mean annual temperature", "°C"),
    ("MWMT", "Mean warmest-month temperature", "°C"),
    ("MCMT", "Mean coldest-month temperature", "°C"),
    ("MAP", "Mean annual precipitation", "mm"),
    ("MSP", "Mean summer precipitation", "mm"),
    ("DD_0", "Chilling degree-days", "degree-days"),
    ("DD5", "Growing degree-days", "degree-days"),
    ("CMI", "Climate moisture index", "mm"),
    ("CMD", "Climatic moisture deficit", "mm"),
    ("RH", "Mean annual relative humidity", "%"),
    ("TD", "Continentality (temperature difference)", "°C"),
    ("Tave_wt", "Mean winter temperature", "°C"),
    ("Tave_sp", "Mean spring temperature", "°C"),
    ("Tave_sm", "Mean summer temperature", "°C"),
    ("Tave_at", "Mean autumn temperature", "°C"),
    ("PPT_wt", "Winter precipitation", "mm"),
    ("PPT_sp", "Spring precipitation", "mm"),
    ("PPT_sm", "Summer precipitation", "mm"),
    ("PPT_at", "Autumn precipitation", "mm"),
    ("Slope90", "Slope gradient", ""),
    ("TRI90", "Terrain ruggedness index", ""),
    ("VD300", "Valley depth", "m"),
    ("DevBroad", "Broad-scale elevation deviation", "m"),
    ("Elev", "Elevation", "m"),
]
CATEGORICAL: list[tuple[str, str]] = [
    ("Landcov", "Land cover"),
    ("LandReg", "Land cover register"),
    ("Surf", "Surficial geology"),
    ("Gice", "Ground ice abundance"),
    ("BedGeo", "Bedrock geology"),
    ("GeoMor90", "Geomorphon terrain form"),
]

# Verified new -> old (1995/96) ecoregion name. Others stay blank pending the
# authoritative crosswalk — we never guess a mapping.
OLD_ECOREGION: dict[str, str] = {
    "Alpine Arctic Torngat Mountains": "Alpine Tundra (Torngat)",
}


def _read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _norm(name: str) -> str:
    """Normalise an ecoregion name for resilient matching (NFC, dash + whitespace)."""
    s = unicodedata.normalize("NFC", name or "")
    s = s.replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip()


def _f(v) -> float | None:
    v = (v or "").strip() if isinstance(v, str) else v
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


@lru_cache(maxsize=1)
def _lookup_rows() -> list[dict]:
    return _read_csv(LOOKUP)


@lru_cache(maxsize=1)
def _name_index() -> dict[str, str]:
    """Normalised name -> canonical Ecoregion string from the lookup."""
    idx: dict[str, str] = {}
    for r in _lookup_rows():
        idx.setdefault(_norm(r["Ecoregion"]), r["Ecoregion"])
    return idx


def valid_ecoregion_names() -> set[str]:
    return set(_name_index().values())


def resolve_name(name: str) -> str | None:
    return _name_index().get(_norm(name))


def area_weights(linkids: tuple[str, ...] | list[str]) -> dict[str, float]:
    """Per-ecodistrict area weight for roll-ups that have no native raster table (e.g. the
    tree-species indicator). Borrows ``area_from_cells_m2`` from the reference metric table
    so IndVal is weighted exactly like every other continuous metric and no-data zones (e.g.
    ED1013, weight 0) self-exclude identically. Missing/blank -> 0.0."""
    table = _metric_table("MAT")
    out: dict[str, float] = {}
    for lid in linkids:
        r = table.get(lid)
        out[lid] = (_f(r.get("area_from_cells_m2")) or 0.0) if r else 0.0
    return out


def owning_jurisdiction(ecoregion_name: str) -> str:
    """The jurisdiction holding the largest area share of an ecoregion. Lookup-only
    (no metric tables), so it is cheap enough to run across the whole manifest for region filtering."""
    canonical = resolve_name(ecoregion_name)
    if canonical is None:
        raise ValueError(f"Unknown ecoregion {ecoregion_name!r}: not present in {LOOKUP.name}.")
    rows = [r for r in _lookup_rows() if r["Ecoregion"] == canonical]
    split = _jurisdiction_split(rows)
    return split[0][0] if split else ""


def load_manifest() -> list[str]:
    if not MANIFEST.exists():
        return []
    out = []
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s and not s.startswith("#"):
            out.append(s)
    return out


@lru_cache(maxsize=None)
def _metric_table(var: str) -> dict[str, dict]:
    path = METRICS_DIR / f"{var}_ecodistrict_metrics.csv"
    if not path.exists():
        raise FileNotFoundError(f"Missing metric table for {var}: {path}")
    return {r["LINKID"]: r for r in _read_csv(path)}


@lru_cache(maxsize=None)
def _class_columns(var: str) -> list[dict]:
    return _read_csv(METRICS_DIR / f"{var}_class_columns.csv")


def _jurisdiction(prname: str) -> str:
    """The English jurisdiction name from a bilingual PRNAME (e.g.
    'Quebec / Québec' -> 'Quebec', 'Newfoundland and Labrador / ...' -> 'Newfoundland and Labrador')."""
    return (prname or "").split(" / ", 1)[0].strip()


def _ecodistricts(rows: list[dict]) -> list[EcodistrictInfo]:
    """Per-ecodistrict detail (name, linkid, jurisdiction, area) sorted by name."""
    out = [
        EcodistrictInfo(
            name=(r.get("Ecodistrict") or "").strip(),
            linkid=r["LINKID"],
            jurisdiction=_jurisdiction(r.get("PRNAME", "")),
            area_m2=_f(r.get("Shape_Area")) or 0.0,
        )
        for r in rows
    ]
    return sorted(out, key=lambda e: e.name.casefold())


def _jurisdiction_split(rows: list[dict]) -> list[tuple[str, float]]:
    """Jurisdiction share of the ecoregion: PRNAME weighted by Shape_Area, percent,
    sorted descending. Full precision (display rounding happens at the prompt boundary)."""
    area: dict[str, float] = {}
    for r in rows:
        j = _jurisdiction(r.get("PRNAME", ""))
        if j:
            area[j] = area.get(j, 0.0) + (_f(r.get("Shape_Area")) or 0.0)
    total = sum(area.values())
    if not total:
        return []
    split = [(j, 100.0 * a / total) for j, a in area.items()]
    return sorted(split, key=lambda x: -x[1])


def _class_label(col: dict) -> str:
    lbl = (col.get("class_label") or "").strip()
    if not lbl or lbl.isdigit():
        lbl = f"class {col.get('class_value', '?')}"
    return lbl.replace("_", " ")


def _rollup_continuous(var: str, name: str, unit: str, linkids: tuple[str, ...]) -> ContinuousMetric:
    table = _metric_table(var)
    num = den = cov_data = cov_zone = 0.0
    mins: list[float] = []
    maxs: list[float] = []
    no_data: list[str] = []
    for lid in linkids:
        r = table.get(lid)
        if r is None:
            no_data.append(lid)
            continue
        mean = _f(r.get("mean"))
        w = _f(r.get("area_from_cells_m2"))
        if mean is not None and w:  # excludes 0/blank weight (missing/backstop zones)
            num += mean * w
            den += w
        else:
            no_data.append(lid)
        mn, mx = _f(r.get("min")), _f(r.get("max"))
        if mn is not None:
            mins.append(mn)
        if mx is not None:
            maxs.append(mx)
        if w:
            cov_data += w
        zone = _f(r.get("zone_area_m2"))
        if zone:
            cov_zone += zone
    mean_region = (num / den) if den else None
    qa = ""
    if mean_region is None:
        qa = "no raster data in any district"
    elif no_data:
        qa = f"{len(no_data)} of {len(linkids)} district(s) had no data ({', '.join(sorted(set(no_data)))})"
    return ContinuousMetric(
        name=name,
        unit=unit,
        mean=mean_region,
        min=(min(mins) if mins else None),
        max=(max(maxs) if maxs else None),
        source=f"{var}_ecodistrict_metrics.csv",
        coverage=(cov_data / cov_zone) if cov_zone else None,
        qa_note=qa,
    )


def _label_quality(classes: list[ClassShare]) -> str:
    """Why a variable's class labels cannot be shown to a reader, or "" when they are fine.

    Two failures make a categorical variable unusable in both prose and the rendered panel:
    several distinct classes carrying the same label, so no share can be attributed to any one
    class; and labels that are still raw source codes rather than class names. Either way the
    honest move is to withhold the variable, because a row reading "T: 45%" teaches a reader
    nothing and reasonably reads as a broken sheet.
    """
    labels = [s.label for s in classes]
    if not labels:
        return ""
    if len(set(labels)) < len(labels):
        return (
            "several distinct classes share one label, so no share can be attributed to a "
            "class; the class-to-label mapping needs correcting upstream"
        )
    if sum(1 for lb in labels if len(lb) <= 2) >= max(1, len(labels) // 2):
        return (
            "class labels are raw source codes rather than class names; they need decoding "
            "upstream before this variable can be shown"
        )
    return ""


def _rollup_categorical(var: str, name: str, linkids: tuple[str, ...]) -> CategoricalMetric:
    table = _metric_table(var)
    cols = _class_columns(var)
    sum_data = sum_zone = 0.0
    class_area: dict[str, float] = {}
    class_label: dict[str, str] = {}
    no_cov: list[str] = []
    for lid in linkids:
        r = table.get(lid)
        if r is None:
            continue
        da = _f(r.get("data_area_m2")) or 0.0
        zone = _f(r.get("zone_area_m2")) or 0.0
        sum_data += da
        sum_zone += zone
        if da <= 0:
            no_cov.append(lid)
        for c in cols:
            val = _f(r.get(c["area_field"]))
            if val:
                key = c["class_value"]
                class_area[key] = class_area.get(key, 0.0) + val
                class_label[key] = _class_label(c)
    classes: list[ClassShare] = []
    if sum_data > 0:
        for key, area in class_area.items():
            if area > 0:
                classes.append(ClassShare(label=class_label[key], proportion=area / sum_data, area_m2=area))
        classes.sort(key=lambda s: -s.proportion)
    qa = ""
    if no_cov:
        qa = f"{len(no_cov)} district(s) have no mapped coverage ({', '.join(sorted(set(no_cov)))})"
    return CategoricalMetric(
        name=name,
        classes=classes,
        source=f"{var}_ecodistrict_metrics.csv",
        coverage=(sum_data / sum_zone) if sum_zone else None,
        qa_note=qa,
        label_quality=_label_quality(classes),
    )


def rollup_ecoregion(ecoregion_name: str) -> FactsheetData:
    """Roll the ecodistrict metrics up to one ecoregion. Raises ValueError if unknown."""
    canonical = resolve_name(ecoregion_name)
    if canonical is None:
        raise ValueError(
            f"Unknown ecoregion {ecoregion_name!r}: not present in {LOOKUP.name}."
        )
    rows = [r for r in _lookup_rows() if r["Ecoregion"] == canonical]
    linkids = tuple(r["LINKID"] for r in rows)
    ecodistrict_names = sorted({r["Ecodistrict"] for r in rows if r.get("Ecodistrict")})
    ecodistricts = _ecodistricts(rows)
    jurisdictions = _jurisdiction_split(rows)
    ecozones = sorted({r["Ecozone"] for r in rows if r.get("Ecozone")})
    total_area_km2 = sum((_f(r.get("Shape_Area")) or 0.0) for r in rows) / 1e6

    continuous = [
        m
        for var, name, unit in CONTINUOUS
        if (m := _rollup_continuous(var, name, unit, linkids)).mean is not None
    ]
    categorical = [
        c for var, name in CATEGORICAL if (c := _rollup_categorical(var, name, linkids)).classes
    ]

    qa_notes: list[str] = []
    for m in continuous:
        if m.qa_note:
            qa_notes.append(f"{m.name}: {m.qa_note}")
    for c in categorical:
        if c.qa_note:
            qa_notes.append(f"{c.name}: {c.qa_note}")
        if c.label_quality:
            qa_notes.append(
                f"{c.name}: withheld from the prose and the panel because {c.label_quality}. "
                "The values remain on the record for audit."
            )
        if c.name.startswith("Ground ice"):
            qa_notes.append(
                "Ground ice is shown where mapped; absence is not evidence of zero ground ice."
            )

    return FactsheetData(
        ecoregion_id=slugify(canonical),
        ecoregion_name=canonical,
        ecozone_name=ecozones[0] if len(ecozones) == 1 else "; ".join(ecozones),
        continuous=continuous,
        categorical=categorical,
        old_ecoregion=OLD_ECOREGION.get(canonical, ""),
        qa_notes=qa_notes,
        ecodistrict_ids=list(linkids),
        ecodistrict_names=ecodistrict_names,
        ecodistricts=ecodistricts,
        jurisdictions=jurisdictions,
        total_area_km2=round(total_area_km2, 1),
        status="Draft roll-up from the ClORP ecodistrict metrics (pilot).",
    )
