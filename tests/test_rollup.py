"""Roll-up regression tests against the real Labrador data.

Fixture values were computed independently from Nadele's CSVs and cross-checked against
the brief's verified numbers for "Alpine Arctic Torngat Mountains" (8 ecodistricts).
"""

import csv
import re

import pytest

from ctef.datacontract import CategoricalMetric, ContinuousMetric
from ctef.generate import generate_slots
from ctef.ingest import load_factsheet_data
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
    # Full assembly (roll-up + crosswalk + source excerpts), as the pipeline sees it.
    return load_factsheet_data(TORNGAT)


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
    assert len(manifest) == 13  # Build 08: the two cross-border units are no longer dropped
    resolved = {resolve_name(n) for n in manifest}
    # The previously-dropped cross-border (mostly-Quebec) units are now in the manifest.
    assert resolve_name("Middle and Lower Côte-Nord Plateau") in resolved
    assert resolve_name("Nord-du-Québec Central Plateau") in resolved
    for name in manifest:
        assert resolve_name(name) is not None, f"manifest name not in lookup: {name!r}"
        data = rollup_ecoregion(name)
        assert data.ecodistrict_ids, f"no ecodistricts for {name!r}"
        assert data.total_area_km2 and data.total_area_km2 > 0


def test_unknown_ecoregion_rejected():
    with pytest.raises(ValueError):
        rollup_ecoregion("Nowhere Land")


NINE_KEYS = {
    "identity",
    "distinguishing",
    "chips",
    "physical_setting",
    "soils_parent_materials_permafrost",
    "climate_hydrology",
    "vegetation_landcover",
    "highlights",
    "change_since_1995",
}


def test_all_nine_slots_produced(torngat):
    slots, provenance = generate_slots(torngat, provider="mock", model="mock")
    assert set(slots) == NINE_KEYS
    assert isinstance(slots["chips"], list) and slots["chips"]
    assert isinstance(slots["highlights"], list) and slots["highlights"]
    change = slots["change_since_1995"].lower()
    assert "pending" not in change  # now populated deterministically from the crosswalk
    assert "torngat" in change and "99" in change  # dominant NL unit + authoritative overlap %
    assert validate_slots(slots, torngat).passed
    # provenance present for every section, each a valid basis (Part B)
    assert set(provenance) == NINE_KEYS
    assert all(v in {"data", "document", "inference"} for v in provenance.values())
    assert provenance["soils_parent_materials_permafrost"] == "inference"  # the demo flag


def test_chips_are_qualitative(torngat):
    slots, _ = generate_slots(torngat, provider="mock", model="mock")
    for item in slots["chips"]:
        assert not re.search(r"\d", item), f"chip contains a number: {item!r}"


def test_fabricated_number_in_narrative_is_flagged(torngat):
    """A number that isn't in the roll-up/crosswalk (e.g. leaked from a source PDF) must fail."""
    slots, _ = generate_slots(torngat, provider="mock", model="mock")
    slots["physical_setting"] = "Peaks rise to about 1,670 metres above sea level."  # stale source number
    result = validate_slots(slots, torngat)
    assert not result.passed
    assert "physical_setting" in result.flagged


def test_crosswalk_fixture():
    from ctef.crosswalk import crosswalk_matches

    m = crosswalk_matches(TORNGAT)[0]
    assert m.nl_unit == "Torngat"
    assert m.ctef_overlap_pct == pytest.approx(99.0, abs=0.3)
    assert m.nl_overlap_pct == pytest.approx(49.6, abs=0.3)
    assert m.relationship_type == "CTEF unit mostly within larger NL unit"
    assert m.rank == 1
    # the two other verified fixtures
    lm = crosswalk_matches("Lake Melville")[0]
    assert lm.nl_unit == "Lake Melville" and lm.ctef_overlap_pct == pytest.approx(100, abs=0.5)
    kf = crosswalk_matches("Kingurutik-Fraser")[0]
    assert kf.ctef_overlap_pct == pytest.approx(99.7, abs=0.3) and kf.nl_overlap_pct == pytest.approx(99.6, abs=0.3)


def test_crosswalk_overlap_pct_allowed(torngat):
    """The crosswalk overlap percentages are authoritative numbers the validator accepts."""
    slots, _ = generate_slots(torngat, provider="mock", model="mock")
    assert "99" in slots["distinguishing"]  # mock states ~99% of NL Torngat
    assert validate_slots(slots, torngat).passed


def test_sources_atlas_driven():
    from ctef.crosswalk import crosswalk_matches
    from ctef.sources import sources_for_matches

    # Torngat -> NL Torngat -> Nature Atlas Vol 2 (torngat.txt)
    ex, note = sources_for_matches(TORNGAT, crosswalk_matches(TORNGAT))
    assert len(ex) == 1 and ex[0].document == "Nature Atlas Vol 2 — Torngat" and ex[0].text
    assert "Nature Atlas Vol. 2" in note.fragment  # Build 12: a SourceNote, not a bare string
    # McPhayden now HAS an Atlas entry (Build 05 flagged it pending; Atlas has since arrived)
    ex2, note2 = sources_for_matches("McPhayden Plateau", crosswalk_matches("McPhayden Plateau"))
    assert ex2 and ex2[0].document.startswith("Nature Atlas Vol 2")
    # Boreal Woodland Torngat is disambiguated to saglek.txt -> different text than Alpine Torngat
    bw, _ = sources_for_matches(
        "Boreal Woodland Torngat Mountains", crosswalk_matches("Boreal Woodland Torngat Mountains")
    )
    assert bw and bw[0].text and bw[0].text != ex[0].text


def test_atlas_map_resolves_all_manifest():
    from ctef.crosswalk import crosswalk_matches
    from ctef.sources import sources_for_matches

    for name in load_manifest():
        ex, _ = sources_for_matches(name, crosswalk_matches(name))
        assert ex, f"no Atlas source resolved for {name!r}"
        assert all(e.document.startswith("Nature Atlas Vol 2") for e in ex)


def test_yukon_voice_injected(torngat):
    from ctef.prompt import build_messages

    system = build_messages(torngat)[0]["content"]
    assert "Voice: Yukon ecoregion descriptions" in system
    assert "Match the STYLE, never the content" in system


def test_ecodistrict_names(torngat):
    assert torngat.ecodistrict_names == sorted(torngat.ecodistrict_names)  # A-Z
    assert torngat.ecodistrict_names == [
        "Cape Chidley",
        "Castle Mountain",
        "Mont Torngat",
        "Seven Islands",
        "The Domes",
        "Torngat",
        "Torngat Mountains",
    ]


def test_em_dash_sanitizer():
    from ctef.generate import clean_slots

    out = clean_slots(
        {"s": "high relief — steep slopes", "chips": ["Michikamau – Smallwood", "Nipishish - Goose"]}
    )
    assert "—" not in out["s"] and "high relief, steep slopes" in out["s"]
    assert out["chips"] == ["Michikamau-Smallwood", "Nipishish-Goose"]  # unit-name dashes normalised


def test_preview_renders(torngat):
    from ctef.datacontract import to_dict
    from ctef.preview import render_html

    slots, provenance = generate_slots(torngat, provider="mock", model="mock")
    record = {
        **to_dict(torngat),
        "ecodistrict_count": len(torngat.ecodistrict_ids),
        "slots": slots,
        "section_provenance": provenance,
        "validation": {"passed": True, "flagged": {}},
        "qa_notes": torngat.qa_notes,
        "provenance": {"provider": "mock", "model": "mock", "generated_at": "now", "data_status": ""},
    }
    out = render_html(record)
    assert "<!DOCTYPE html>" in out
    assert "Alpine Arctic Torngat Mountains" in out
    assert "Identity" in out and "Physical setting" in out
    assert "Page 1" in out and "Page 2" in out
    # Build 07: reader-facing cleanup
    assert "Highlights and special features" in out
    assert "Ecodistricts" in out and "Cape Chidley" in out  # deterministic ecodistrict list
    assert "number-fidelity passed" not in out  # badge removed
    assert "reliance" not in out and "NL crosswalk" not in out  # internal signals gone
    assert "Nature Atlas" in out  # document-sourced citation tag
    assert "—" not in out  # no em dash anywhere in the rendered sheet
