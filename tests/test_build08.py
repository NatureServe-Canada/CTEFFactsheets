"""Build 08 — Labrador QA fixes.

Covers: jurisdiction split, per-ecodistrict former-NL origin, the reworked deterministic
change section (per-ecoregion-unique, QC-scoped, single-ecodistrict), the Saglek source-name
fix, OpenAI Structured-Outputs schema shape, item-7 formatting sanitizers, and the --only CLI.
Data-dependent tests skip cleanly when the heavy metric/crosswalk data is absent.
"""

import re

import pytest

from ctef.rollup import LOOKUP, METRICS_DIR

_DATA = LOOKUP.exists() and METRICS_DIR.exists()
_data_only = pytest.mark.skipif(not _DATA, reason="real Labrador data not present")

TORNGAT_ALPINE = "Alpine Arctic Torngat Mountains"
TORNGAT_BOREAL = "Boreal Woodland Torngat Mountains"
COTE_NORD = "Middle and Lower Côte-Nord Plateau"


# --------------------------------------------------------------------------- #
# Schema / sanitizers / CLI — no heavy data needed
# --------------------------------------------------------------------------- #

def test_structured_output_schema_shape():
    from ctef.generate import FACTSHEET_SCHEMA, LIST_SLOTS, SLOT_KEYS

    assert FACTSHEET_SCHEMA["strict"] is True
    schema = FACTSHEET_SCHEMA["schema"]
    assert schema["additionalProperties"] is False
    # every slot + provenance present and required
    assert set(schema["properties"]) == set(SLOT_KEYS) | {"provenance"}
    assert set(schema["required"]) == set(SLOT_KEYS) | {"provenance"}
    for k in LIST_SLOTS:
        assert schema["properties"][k]["type"] == "array"
    prov = schema["properties"]["provenance"]
    assert prov["additionalProperties"] is False
    assert set(prov["required"]) == set(SLOT_KEYS)


def test_item7_sanitizers():
    from ctef.generate import clean_slots

    out = clean_slots(
        {
            "s": "The ctef unit spans 18,132 km2 and 40 km^2 of wetland.",
            "chips": ["Ctef mosaic"],
        }
    )
    assert "CTEF" in out["s"] and "ctef" not in out["s"]
    assert "km²" in out["s"] and "km2" not in out["s"] and "km^2" not in out["s"]
    assert out["chips"] == ["CTEF mosaic"]


def test_ctef_word_boundary_preserved():
    from ctef.generate import clean_slots

    # A token like CTEF2026 must not be mangled (no word boundary before the digits).
    out = clean_slots({"s": "the CTEF2026 crosswalk"})
    assert "CTEF2026" in out["s"]


def test_tolerant_parser_still_works():
    """The Gemini/Anthropic fallback path (parse_slots) must keep parsing fenced JSON."""
    from ctef.generate import SLOT_KEYS, parse_slots

    raw = '```json\n{"identity": "x", "chips": ["a"], "highlights": ["b"]}\n```'
    parsed = parse_slots(raw)
    assert set(parsed) == set(SLOT_KEYS)
    assert parsed["identity"] == "x" and parsed["chips"] == ["a"]


def test_only_flag_rejects_unknown(capsys):
    from ctef.pipeline import main

    code = main(["--batch", "--only", "Nowhere Land"])
    assert code == 2
    assert "unknown ecoregion" in capsys.readouterr().err.lower()


# --------------------------------------------------------------------------- #
# Data-dependent — jurisdiction, origins, change section
# --------------------------------------------------------------------------- #

@_data_only
def test_jurisdiction_split():
    from ctef.rollup import rollup_ecoregion

    torn = rollup_ecoregion(TORNGAT_ALPINE)
    j = dict(torn.jurisdictions)
    assert set(j) == {"Newfoundland and Labrador", "Quebec", "Nunavut"}
    assert j["Newfoundland and Labrador"] == pytest.approx(83.3, abs=1.0)
    # sorted descending, sums to ~100
    pcts = [p for _, p in torn.jurisdictions]
    assert pcts == sorted(pcts, reverse=True)
    assert sum(pcts) == pytest.approx(100.0, abs=0.1)

    single = rollup_ecoregion("Kingurutik-Fraser")
    assert single.jurisdictions == [("Newfoundland and Labrador", pytest.approx(100.0, abs=0.01))]


@_data_only
def test_ecodistrict_origins_parts_of_both():
    """Nipishish-Goose draws from TWO former NL units — the bug was crediting only one."""
    from ctef.crosswalk import ecodistrict_origins

    origins = ecodistrict_origins("Nipishish-Goose")
    by_name = {o.name: o.former_nl_ecoregion for o in origins}
    assert by_name["Benedict Mountains"] == "Michikamau-Smallwood"
    assert by_name["Seal Lake-Postvlle"] == "Michikamau-Smallwood"
    assert by_name["Goose River"] == "Nipishish-Goose"
    assert by_name["Nipishish Lake"] == "Nipishish-Goose"


@_data_only
def test_change_section_twin_torngats_differ():
    """The July-15 bug: both Torngat ecoregions shared one change summary. They must not."""
    from ctef.crosswalk import change_section
    from ctef.ingest import load_factsheet_data

    alpine = change_section(load_factsheet_data(TORNGAT_ALPINE))
    boreal = change_section(load_factsheet_data(TORNGAT_BOREAL))
    assert alpine != boreal
    # Boreal Woodland Torngat is a single ecodistrict (Saglek) — worded as such, not confused
    # with the ecoregion.
    assert "single ecodistrict" in boreal.lower() and "Saglek" in boreal
    # Alpine names its four Labrador ecodistricts and flags the QC/Nunavut remainder.
    assert "Cape Chidley" in alpine and "pending" in alpine.lower()


@_data_only
def test_change_section_qc_majority_scoped():
    from ctef.crosswalk import change_section
    from ctef.ingest import load_factsheet_data

    cs = change_section(load_factsheet_data(COTE_NORD))
    assert "Within Labrador" in cs and "of its Labrador area" in cs  # Build 12 wording
    assert "In Quebec, the unit takes in" in cs
    # Build 12 item 2: the whole-unit Quebec share (88.4%) is deliberately gone from this
    # paragraph — it was a third, unlabelled denominator. It still appears in the page header.
    assert "88.4%" not in cs


@_data_only
def test_change_section_formatting_and_validation():
    from ctef.crosswalk import change_section
    from ctef.ingest import load_factsheet_data
    from ctef.validate import validate_slots

    for name in ("Nipishish-Goose", TORNGAT_ALPINE, TORNGAT_BOREAL, COTE_NORD, "Kingurutik-Fraser"):
        f = load_factsheet_data(name)
        cs = change_section(f)
        assert "—" not in cs  # no em dash (voice rule)
        # every percentage carries a % and is at most 1 decimal (no snapping artifacts)
        assert not re.search(r"\d\.\d{2,}", cs)
        assert "km2" not in cs
        # deterministic change text must pass number fidelity (it feeds a validated slot)
        assert validate_slots({"change_since_1995": cs}, f).passed, name


@_data_only
def test_identity_jurisdiction_pct_allowed():
    """A jurisdiction share the LLM restates in identity is authoritative (validator allows it)."""
    from ctef.ingest import load_factsheet_data
    from ctef.validate import validate_slots

    f = load_factsheet_data(TORNGAT_ALPINE)
    # 83.3% NL is the injected split; a faithful restatement must pass.
    r = validate_slots({"identity": "About 83.3% lies in Newfoundland and Labrador."}, f)
    assert r.passed


@_data_only
def test_saglek_source_labels_old_name():
    """Item 6: the excerpt must cite the OLD NL unit (Torngat/Saglek), never the new CTEF name."""
    from ctef.crosswalk import crosswalk_matches
    from ctef.sources import sources_for_matches

    ex, _ = sources_for_matches(TORNGAT_BOREAL, crosswalk_matches(TORNGAT_BOREAL))
    assert ex
    assert all("Boreal Woodland Torngat" not in e.document for e in ex)
    assert any("Torngat" in e.document for e in ex)  # old jurisdictional name


@_data_only
def test_multi_jurisdiction_source_note():
    from ctef.ingest import load_factsheet_data

    f = load_factsheet_data(COTE_NORD)
    # Build 11 retired "not yet extracted"; Build 12 compressed the clause to one short phrase.
    assert f.source_note.startswith("Description:")
    assert "the Quebec portion from CERQ Level 3/4 abiotic attributes" in f.source_note
    assert "not yet extracted" not in f.source_note
