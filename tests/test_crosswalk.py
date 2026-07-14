"""Crosswalk aggregation regression tests (Build 05.1).

Pins the verified fixtures and the classification thresholds for the deterministic NL
crosswalk math. Skips cleanly when the crosswalk CSV is absent (it is heavy-ish data).
"""

import pytest

from ctef.crosswalk import (
    CROSSWALK_DIR,
    change_statement,
    classify_relationship,
    crosswalk_matches,
)
from ctef.rollup import load_manifest

pytestmark = pytest.mark.skipif(
    not list(CROSSWALK_DIR.glob("CTEF2026_PT_Crosswalk_ply_NL_*.csv")),
    reason="NL crosswalk CSV not present",
)

TORNGAT = "Alpine Arctic Torngat Mountains"


def test_torngat_fixture():
    m = crosswalk_matches(TORNGAT)[0]
    assert m.nl_unit == "Torngat"
    assert m.ctef_overlap_pct == pytest.approx(99.0, abs=0.5)
    assert m.nl_overlap_pct == pytest.approx(49.6, abs=0.5)
    assert m.relationship_type == "CTEF unit mostly within larger NL unit"
    assert m.rank == 1


def test_near_one_to_one():
    m = crosswalk_matches("Kingurutik-Fraser")[0]
    assert m.nl_unit == "Kingurutik-Fraser"
    assert m.ctef_overlap_pct >= 99 - 0.5 and m.nl_overlap_pct >= 99 - 0.5
    assert m.relationship_type == "near one-to-one match"


def test_containment():
    m = crosswalk_matches("Lake Melville")[0]
    assert m.nl_unit == "Lake Melville"
    assert m.ctef_overlap_pct == pytest.approx(100, abs=0.5)
    assert m.nl_overlap_pct == pytest.approx(81.5, abs=0.5)


def test_invariants():
    for name in load_manifest():
        matches = crosswalk_matches(name)
        assert matches, f"no crosswalk match for {name!r}"
        pcts = [m.ctef_overlap_pct for m in matches]
        assert all(p >= 10 for p in pcts)  # secondaries kept only at >=10%
        assert pcts == sorted(pcts, reverse=True)  # sorted descending
        assert matches[0].rank == 1
        assert matches[0].ctef_overlap_pct == max(pcts)


def test_classify_relationship_thresholds():
    assert classify_relationship(99, 99) == "near one-to-one match"
    assert classify_relationship(99, 40) == "CTEF unit mostly within larger NL unit"
    assert classify_relationship(40, 99) == "NL unit mostly within larger CTEF unit"
    assert "partial" in classify_relationship(80, 80)  # strong partial match
    assert "moderate" in classify_relationship(60, 60)  # split/merge
    assert classify_relationship(5, 5) == "minor overlap or sliver"


def test_change_statement():
    torn = change_statement(crosswalk_matches(TORNGAT))
    assert "refinement" in torn.lower() and "99" in torn and "Torngat" in torn
    kf = change_statement(crosswalk_matches("Kingurutik-Fraser"))
    assert "unchanged" in kf.lower()  # near one-to-one
    assert "not yet available" in change_statement([]).lower()


def test_change_statement_richness_and_polish():
    import re

    s = change_statement(crosswalk_matches("Michikamau-Smallwood"))
    # 2+ sentences, dominant + secondary named with 1-decimal percentages
    assert s.count(".") >= 2
    assert "Michikamau-Smallwood" in s and "Nipishish-Goose" in s
    assert "10.2%" in s
    assert "—" not in s  # no em dash
    assert not re.search(r"\d\.\d{2,}", s)  # every percentage is <=1 decimal


def test_reliance_non_empty_and_broad_for_torngat():
    for name in load_manifest():
        dom = crosswalk_matches(name)[0]
        assert dom.reliance  # non-empty for the dominant match
    # Torngat is a CTEF refinement of a broader NL unit
    assert "broader" in crosswalk_matches(TORNGAT)[0].reliance
