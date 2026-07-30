"""Build 09 — output-quality fixes + majority-jurisdiction manifest.

A1 (conditional jurisdiction prefix), A2 (thousands separators + year guard), A3 (four
change-sentence branches + single QC pending), A4 (en-dash + voice rules), B1 (owning
jurisdiction), B2 (region-scoped batches). Data-dependent tests skip when the heavy data is
absent; the pure-logic ones always run.
"""

import pytest

from ctef.rollup import LOOKUP, METRICS_DIR

_DATA = LOOKUP.exists() and METRICS_DIR.exists()
_data_only = pytest.mark.skipif(not _DATA, reason="real Labrador data not present")

COTE_NORD = "Middle and Lower Côte-Nord Plateau"
NORD_QC = "Nord-du-Québec Central Plateau"


# --------------------------------------------------------------------------- #
# A2 formatter + A4 sanitizer + mock coercion — no heavy data needed
# --------------------------------------------------------------------------- #

def test_grouped_thousands_separator_and_year_guard():
    from ctef.prompt import _grouped

    assert _grouped(52894) == "52,894"
    assert _grouped(1000) == "1,000"
    assert _grouped(1581.0) == "1,581"
    assert _grouped(621) == 621  # < 1,000 stays a bare number
    # A year is a magnitude-shaped number but must never be comma-grouped: the formatter is only
    # ever applied to magnitude fields, never to a year token like 1995 (guarded by scope).
    assert _grouped(1995) == "1,995"  # formatter itself is generic...
    # ...so the guard is that we never pass a year through it — verified in the prompt test below.


def test_en_dash_sanitizer():
    from ctef.generate import clean_slots

    out = clean_slots(
        {
            "prose": "a north–south ridge",
            "range": "elevations of 5–10 m",
            "name": "Michikamau – Smallwood",
        }
    )
    assert out["prose"] == "a north-south ridge"          # mid-prose en-dash -> hyphen
    assert "5 to 10" in out["range"]                       # numeric range -> "to"
    assert out["name"] == "Michikamau-Smallwood"           # name en-dash -> hyphen
    assert "–" not in " ".join(out.values())               # no U+2013 survives
    assert "—" not in " ".join(out.values())               # no U+2014 survives


def test_mock_num_coercion():
    from ctef.providers import _num

    assert _num("1,581") == 1581.0
    assert _num("621") == 621.0
    assert _num(430) == 430
    assert _num(None) is None
    assert _num("not-a-number") is None


def test_region_and_only_require_batch():
    from ctef.pipeline import main

    with pytest.raises(SystemExit):
        main(["--region", "QC"])
    with pytest.raises(SystemExit):
        main(["--only", "Lake Melville"])


def test_master_prompt_has_new_directives():
    from ctef.prompt import PROMPT_PATH

    mp = PROMPT_PATH.read_text(encoding="utf-8").lower()
    assert "do not list every land-cover class" in mp          # A4b veg rule
    assert "english" in mp                                     # B4 language directive
    assert "separators" in mp and "52,894" in mp                # A2 note (thousands separators)


# --------------------------------------------------------------------------- #
# A1 — conditional jurisdiction prefix in the prompt
# --------------------------------------------------------------------------- #

@_data_only
def test_jurisdiction_prefix_only_when_cross_border():
    from ctef.ingest import load_factsheet_data
    from ctef.prompt import build_user_content

    single = build_user_content(load_factsheet_data("Kingurutik-Fraser"))
    assert "jurisdiction_split" not in single  # 100% NL -> no split injected

    multi = build_user_content(load_factsheet_data("Michikamau-Smallwood"))
    assert "jurisdiction_split" in multi  # 91.2% NL / 8.8% QC -> split injected


@_data_only
def test_area_comma_formatted_year_not():
    from ctef.ingest import load_factsheet_data
    from ctef.prompt import build_user_content
    from ctef.validate import validate_slots

    f = load_factsheet_data("Kingurutik-Fraser")
    uc = build_user_content(f)
    assert '"52,894"' in uc              # area injected pre-formatted (matches DoD example)
    assert "1,995" not in uc and "1,996" not in uc  # years never comma-grouped
    # And 1995 stays a valid (structural) token end-to-end.
    assert validate_slots({"physical_setting": "little changed since 1995."}, f).passed


@_data_only
def test_mock_survives_comma_string_magnitudes():
    from ctef.generate import generate_slots
    from ctef.ingest import load_factsheet_data

    # Torngat has elevation max >= 1000 -> injected as "1,581"; the mock must coerce it.
    slots, _ = generate_slots(
        load_factsheet_data("Alpine Arctic Torngat Mountains"), provider="mock", model="mock"
    )
    assert slots["identity"] and slots["physical_setting"]


# --------------------------------------------------------------------------- #
# A3 — the four change-sentence branches + single QC pending
# --------------------------------------------------------------------------- #

def _cs(name):
    from ctef.crosswalk import change_section
    from ctef.ingest import load_factsheet_data

    return change_section(load_factsheet_data(name))


@_data_only
def test_change_same_name_one_to_one():
    s = _cs("Kingurutik-Fraser")
    assert "essentially the former NL Kingurutik-Fraser" in s
    assert "99.7%" in s


@_data_only
def test_change_same_name_split():
    s = _cs("Michikamau-Smallwood")
    # Build 12: the denominator is named, and it is the LABRADOR area (the crosswalk's own
    # denominator), not the whole cross-border unit.
    assert "About 89.5% of this unit's Labrador area is drawn from the former NL Michikamau-Smallwood" in s
    assert "10.2% from the former NL Nipishish-Goose" in s
    assert "essentially" not in s  # a real split, not identity continuity


@_data_only
def test_change_different_name_shared_secondary_flagged():
    s = _cs("Nipishish-Goose")
    assert "Despite the shared name" in s
    assert "53.8% comes from the former NL Michikamau-Smallwood" in s
    assert "46.2% from the former NL Nipishish-Goose" in s


@_data_only
def test_change_plain_different_name_entire():
    s = _cs("Boreal Woodland Torngat Mountains")
    assert "drawn entirely from the former NL Torngat ecoregion (100% of its total area)" in s
    assert "About 100%" not in s  # the awkward phrasing is special-cased away


@_data_only
def test_change_qc_owned_single_pending_non_circular():
    s = _cs(COTE_NORD)
    assert "this unit's Labrador area" in s or "Within Labrador" in s  # scoped, not "the new unit"
    # Build 12: the closing sentence states the Quebec CHANGE (the CERQ correspondence), not
    # where the Quebec text came from. That belongs in source_note, and only there.
    assert "In Quebec, the unit takes in 225 CERQ ecological districts" in s
    assert "described from" not in s
    assert "not yet extracted" not in s
    assert "pending" not in s                                   # double "pending" collapsed
    assert "described in that jurisdiction's factsheet" not in s  # not the circular wording
    assert "corresponds to about" not in s                      # old ambiguous phrasing gone


@_data_only
def test_change_sections_have_no_dashes_and_validate():
    from ctef.crosswalk import change_section
    from ctef.ingest import load_factsheet_data
    from ctef.rollup import load_manifest
    from ctef.validate import validate_slots

    for name in load_manifest():
        f = load_factsheet_data(name)
        s = change_section(f)
        assert "—" not in s and "–" not in s
        assert validate_slots({"change_since_1995": s}, f).passed, name


# --------------------------------------------------------------------------- #
# B1 / B2 — owning jurisdiction + region-scoped manifest
# --------------------------------------------------------------------------- #

@_data_only
def test_owning_jurisdiction():
    from ctef.rollup import owning_jurisdiction

    assert owning_jurisdiction("Michikamau-Smallwood") == "Newfoundland and Labrador"
    assert owning_jurisdiction("Nipishish-Goose") == "Newfoundland and Labrador"
    assert owning_jurisdiction(COTE_NORD) == "Quebec"
    assert owning_jurisdiction(NORD_QC) == "Quebec"


@_data_only
def test_region_partitions_manifest_11_and_2():
    from ctef.rollup import load_manifest, owning_jurisdiction

    m = load_manifest()
    nl = [n for n in m if owning_jurisdiction(n) == "Newfoundland and Labrador"]
    qc = [n for n in m if owning_jurisdiction(n) == "Quebec"]
    assert len(m) == 13
    assert len(nl) == 11  # the Labrador deliverable: no QC-majority shells
    assert sorted(qc) == sorted([COTE_NORD, NORD_QC])
