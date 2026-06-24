"""Roll-up regression tests against the real Labrador data.

Fixture values were computed independently from Nadele's CSVs and cross-checked against
the brief's verified numbers for "Alpine Arctic Torngat Mountains" (8 ecodistricts).
"""

import csv
import re

import pytest

from ctef.datacontract import CategoricalMetric, ContinuousMetric
from ctef.generate import generate_slots
from ctef.rollup import (
    LOOKUP,
    METRICS_DIR,
    load_manifest,
    resolve_name,
    rollup_ecoregion,
)
from ctef.validate import validate_slots

TORNGAT = "Alpine Arctic Torngat Mountains"

# The ~14 MB metric tables are git-ignored (pulled from Teams). When they are not
# present (e.g. a fresh CI clone), skip these data-dependent tests cleanly.
pytestmark = pytest.mark.skipif(
    not (LOOKUP.exists() and METRICS_DIR.exists()),
    reason="real ecodistrict metric data not present (see data/labrador/DATA_INVENTORY.md)",
)


@pytest.fixture(scope="module")
def torngat():
    return rollup_ecoregion(TORNGAT)


def _cont(data, name) -> ContinuousMetric:
    return next(m for m in data.continuous if m.name == name)


def _cat(data, name) -> CategoricalMetric:
    return next(c for c in data.categorical if c.name == name)


def test_total_area(torngat):
    assert torngat.total_area_km2 == pytest.approx(18132, abs=5)
    assert len(torngat.ecodistrict_ids) == 8
    assert torngat.ecozone_name == "Arctic Cordillera"


def test_continuous_area_weighted(torngat):
    mat = _cont(torngat, "Mean annual temperature")
    assert mat.mean == pytest.approx(-6.1, abs=0.15)
    assert mat.min <= -10 and mat.max >= -3.5  # range -10.3..-3.4

    assert _cont(torngat, "Mean annual precipitation").mean == pytest.approx(621, abs=8)
    assert _cont(torngat, "Growing degree-days").mean == pytest.approx(236, abs=8)

    elev = _cont(torngat, "Elevation")
    assert elev.mean == pytest.approx(527, abs=8)
    assert elev.min <= 1 and elev.max >= 1500  # range 0..1581


def test_categorical_composition(torngat):
    lc = _cat(torngat, "Land cover")
    top = {s.label: s.proportion for s in lc.classes}
    barren_lichen = next(v for k, v in top.items() if "barren lichen moss" in k)
    grassland = next(v for k, v in top.items() if "grassland lichen moss" in k)
    barren_land = next(v for k, v in top.items() if k.lower() == "barren land")
    water = top["Water"]
    assert barren_lichen == pytest.approx(0.32, abs=0.01)
    assert grassland == pytest.approx(0.28, abs=0.01)
    assert barren_land == pytest.approx(0.25, abs=0.01)
    assert water == pytest.approx(0.084, abs=0.01)
    # classes sorted descending
    props = [s.proportion for s in lc.classes]
    assert props == sorted(props, reverse=True)


def test_proportions_never_averaged(torngat):
    """Sum-then-divide (correct) must differ from mean-of-props (wrong), and our roll-up
    must equal sum-then-divide."""
    torn_ids = set(torngat.ecodistrict_ids)
    with open(METRICS_DIR / "Landcov_class_columns.csv", newline="", encoding="utf-8-sig") as f:
        water_col = next(r for r in csv.DictReader(f) if r["class_label"].strip().lower() == "water")
    area_field, prop_field = water_col["area_field"], water_col["proportion_field"]
    with open(METRICS_DIR / "Landcov_ecodistrict_metrics.csv", newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if r["LINKID"] in torn_ids]
    sel = [r for r in rows if r.get(area_field, "").strip()]
    sum_area = sum(float(r[area_field]) for r in sel)
    sum_data = sum(float(r["data_area_m2"]) for r in rows if r["data_area_m2"].strip())
    correct = sum_area / sum_data
    mean_of_props = sum(float(r[prop_field]) for r in sel if r[prop_field].strip()) / len(sel)
    assert correct != pytest.approx(mean_of_props, abs=1e-4)  # the two methods truly differ

    water = next(s.proportion for s in _cat(torngat, "Land cover").classes if s.label == "Water")
    assert water == pytest.approx(correct, abs=1e-6)  # roll-up uses the correct method


def test_missing_zone_handled(torngat):
    assert "ED1013" in torngat.ecodistrict_ids  # the climate no-value zone is a member
    mat = _cont(torngat, "Mean annual temperature")
    assert mat.mean is not None  # still computed despite the gap
    assert any("district" in n.lower() for n in torngat.qa_notes)  # gap surfaced in QA


def test_manifest_integrity():
    manifest = load_manifest()
    assert len(manifest) == 11
    for name in manifest:
        assert resolve_name(name) is not None, f"manifest name not in lookup: {name!r}"
        data = rollup_ecoregion(name)
        assert data.ecodistrict_ids, f"no ecodistricts for {name!r}"
        assert data.total_area_km2 and data.total_area_km2 > 0


def test_unknown_ecoregion_rejected():
    with pytest.raises(ValueError):
        rollup_ecoregion("Nowhere Land")


def test_mock_end_to_end_passes_validation(torngat):
    slots = generate_slots(torngat, provider="mock", model="mock")
    assert set(slots) == {"summary", "at_a_glance", "change_since_1995"}
    assert isinstance(slots["at_a_glance"], list) and slots["at_a_glance"]
    # change slot is qualitative and states the comparison is pending
    assert "pending" in slots["change_since_1995"].lower()
    result = validate_slots(slots, torngat)
    assert result.passed, result.flagged


def test_at_a_glance_is_qualitative(torngat):
    """The qualitative reshape actually happened: at_a_glance carries descriptors, not
    raw metric-readout strings."""
    slots = generate_slots(torngat, provider="mock", model="mock")
    assert 4 <= len(slots["at_a_glance"]) <= 5
    for item in slots["at_a_glance"]:
        assert not re.search(r"\d", item), f"at_a_glance item contains a number: {item!r}"
    assert validate_slots(slots, torngat).passed


def test_preview_renders(torngat):
    from ctef.datacontract import to_dict
    from ctef.preview import render_html

    record = {
        **to_dict(torngat),
        "ecodistrict_count": len(torngat.ecodistrict_ids),
        "slots": generate_slots(torngat, provider="mock", model="mock"),
        "validation": {"passed": True, "flagged": {}},
        "qa_notes": torngat.qa_notes,
        "provenance": {"provider": "mock", "model": "mock", "generated_at": "now", "data_status": ""},
    }
    out = render_html(record)
    assert "<!DOCTYPE html>" in out
    assert "Alpine Arctic Torngat Mountains" in out
    assert "Climate profile" in out and "Land cover" in out
    assert "DEV PREVIEW" in out
