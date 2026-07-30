"""Build 10 — tree-species IndVal wiring.

Number join (DT#### <-> ED####) + coverage-failure path, area-weighted roll-up, blank
self-exclude, validator acceptance, and the "not a percentage / General-only" discipline.
Data-dependent tests skip when the heavy data or the species CSV is absent.
"""

import csv

import pytest

from ctef.rollup import LOOKUP, METRICS_DIR
from ctef.species import INDVAL_CSV, _num_key

_DATA = LOOKUP.exists() and METRICS_DIR.exists() and INDVAL_CSV.exists()
_data_only = pytest.mark.skipif(not _DATA, reason="real data / IndVal CSV not present")

COTE_NORD = "Middle and Lower Côte-Nord Plateau"
SAGLEK_ECO = "Boreal Woodland Torngat Mountains"  # single ecodistrict ED0749 (Saglek)


def test_num_key_prefix_agnostic():
    assert _num_key("ED0703") == "0703"
    assert _num_key("DT0703") == "0703"
    assert _num_key("ED1424") == "1424"  # 4 digits kept, leading zeros preserved
    assert _num_key("DT0703") == _num_key("ED0703")  # the join is the shared number


@_data_only
def test_coverage_failure_omits_and_flags():
    """A used ecodistrict with no IndVal twin must omit the metric and flag it, never guess."""
    from ctef.species import indval_for_ecoregion

    res = indval_for_ecoregion(["ED0703", "ED9999"])  # ED9999 has no DT twin
    assert res.general is None                      # metric omitted
    assert res.qa_notes and "no IndVal twin" in res.qa_notes[0]
    assert "ED9999" in res.note


@_data_only
def test_single_ecodistrict_equals_its_value():
    """Saglek is a single-ecodistrict ecoregion: its area-weighted mean is its own value."""
    from ctef.ingest import load_factsheet_data
    from ctef.species import GENERAL_METRIC_NAME

    rows = {_num_key(r["Ecodistrict_code"]): r for r in csv.DictReader(open(INDVAL_CSV, encoding="utf-8-sig"))}
    expected = float(rows["0749"]["IndVal_General"])  # ED0749 = Saglek

    f = load_factsheet_data(SAGLEK_ECO)
    m = next(c for c in f.continuous if c.name == GENERAL_METRIC_NAME)
    assert m.mean == pytest.approx(expected, abs=0.01)
    assert m.unit == ""                    # IndVal is unitless, not a percentage
    assert "%" not in m.name and "—" not in m.name and "–" not in m.name


@_data_only
def test_area_weighted_matches_independent_recompute():
    from ctef.ingest import load_factsheet_data
    from ctef.rollup import area_weights, resolve_name
    from ctef.rollup import _lookup_rows
    from ctef.species import GENERAL_METRIC_NAME

    name = "Michikamau-Smallwood"
    linkids = [r["LINKID"] for r in _lookup_rows() if r["Ecoregion"] == resolve_name(name)]
    rows = {_num_key(r["Ecodistrict_code"]): r for r in csv.DictReader(open(INDVAL_CSV, encoding="utf-8-sig"))}
    w = area_weights(tuple(linkids))
    num = den = 0.0
    for lid in linkids:
        r = rows.get(_num_key(lid))
        if not r or not r["IndVal_General"].strip():
            continue
        wt = w.get(lid, 0.0)
        if wt:
            num += float(r["IndVal_General"]) * wt
            den += wt
    expected = num / den

    f = load_factsheet_data(name)
    m = next(c for c in f.continuous if c.name == GENERAL_METRIC_NAME)
    assert m.mean == pytest.approx(expected, abs=1e-6)
    assert m.mean > 50  # interior boreal -> strong signal


@_data_only
def test_blank_value_self_excludes_with_note():
    from ctef.ingest import load_factsheet_data

    f = load_factsheet_data(COTE_NORD)  # ED1424 has a row but a blank IndVal_General
    note = " ".join(f.qa_notes)
    assert "ED1424" in note and "no value" in note


@_data_only
def test_only_general_reader_facing_western_withheld():
    from ctef.ingest import load_factsheet_data
    from ctef.species import GENERAL_METRIC_NAME

    f = load_factsheet_data("Michikamau-Smallwood")
    indval_metrics = [c for c in f.continuous if "Indicator value" in c.name]
    assert [m.name for m in indval_metrics] == [GENERAL_METRIC_NAME]  # only General surfaced
    # All five computed into the audit record...
    assert set(f.species_indval) == {
        "General", "EasternTemperate", "EasternTemperateToBoreal",
        "WesternTemperate", "WesternMontane",
    }
    # ...and the impossible Western columns are flagged, not shipped. Build 12 item 1 moved that
    # flag out of the reader-facing source_note and into the internal qa_notes.
    qa = " ".join(f.qa_notes)
    assert "anomalous" in qa and "Western" in qa
    assert "anomalous" not in f.source_note and "Western" not in f.source_note


@_data_only
def test_validator_accepts_indval_and_no_percent_in_preview():
    from ctef.ingest import load_factsheet_data
    from ctef.datacontract import to_dict
    from ctef.preview import render_html
    from ctef.validate import validate_slots
    from ctef.species import GENERAL_METRIC_NAME

    f = load_factsheet_data(SAGLEK_ECO)
    m = next(c for c in f.continuous if c.name == GENERAL_METRIC_NAME)
    disp = round(m.mean, 1)
    ok = validate_slots(
        {"vegetation_landcover": f"Boreal indicator species are strongly expressed (IndVal {disp})."}, f
    )
    assert ok.passed

    record = {**to_dict(f), "slots": {}, "section_provenance": {},
              "validation": {"passed": True, "flagged": {}}, "ecodistrict_count": 1,
              "provenance": {"provider": "mock", "model": "mock", "generated_at": "now", "data_status": ""}}
    html = render_html(record)
    assert "Boreal tree-species indicator" in html  # Build 12 heading/label
    # The IndVal figure must never carry a percent sign.
    import re
    assert not re.search(r"IndVal[^<]*\d+(\.\d+)?\s*%", html)
