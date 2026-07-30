"""Build 11 — Quebec CERQ decode path.

CR_DOM decode join (prefix-strip, one per table); a QC-owned ecoregion produces a non-empty,
digit-free decoded bundle in English-ready form; unresolved codes are flagged not fabricated;
blank overlay pieces self-exclude; NL-only ecoregions are untouched (QC_NOT_PRESENT); and no
new numbers reach the validator.
"""

import re

import pytest

from ctef.quebec import DOM_DIR, _csv_path, _dom_table

_QC = _csv_path() is not None and DOM_DIR.exists()
_qc_only = pytest.mark.skipif(not _QC, reason="Quebec CERQ package not present")

from ctef.rollup import LOOKUP, METRICS_DIR

_DATA = LOOKUP.exists() and METRICS_DIR.exists() and _QC
_data_only = pytest.mark.skipif(not _DATA, reason="real data + QC package not present")

COTE_NORD = "Middle and Lower Côte-Nord Plateau"
NORD_QC = "Nord-du-Québec Central Plateau"
TORNGAT = "Alpine Arctic Torngat Mountains"


@_qc_only
def test_dom_tables_decode_and_strip_prefix():
    # One assertion per CR_DOM table: the code maps to its French phrase with the
    # "<CODE> : " prefix stripped.
    forme = _dom_table("FORME")
    assert forme.get("BC") == "Basse colline"                 # not "BC : Basse colline"
    assert not any(v.startswith(k + " :") for k, v in forme.items())
    for name in ("MORPHO", "DEPOT", "GEOLOGIE", "STRUCTURE_RELIEF", "SALINITE", "COURANT"):
        t = _dom_table(name)
        assert t, f"{name} decoded empty"
        # no decoded phrase still carries a "CODE :" prefix
        assert not any(re.match(r"^[A-Z0-9]+\s*:", v) for v in t.values() if v)


@_qc_only
def test_cote_nord_bundle_nonempty_and_expected_terms():
    from ctef.quebec import cerq_bundle

    b = cerq_bundle(COTE_NORD)
    assert b.present and b.excerpt is not None
    text = b.excerpt.text
    assert "Plateau" in text                       # dominant landform
    assert "Moraine de fond" in text               # dominant thin-till deposit
    assert "felsiques" in text or "gneissiques" in text  # dominant geology
    assert b.excerpt.document.startswith("CERQ")


@_qc_only
def test_bundle_has_no_digits():
    """CERQ introduces no numbers: the bundle text must be digit-free so nothing new reaches
    the validator and the model cannot echo a count or level number as a quantity."""
    from ctef.quebec import cerq_bundle

    for name in (COTE_NORD, NORD_QC, TORNGAT):
        b = cerq_bundle(name)
        if b.excerpt:
            assert not re.search(r"\d", b.excerpt.text), name


@_qc_only
def test_unresolved_code_flagged_not_fabricated():
    from ctef.quebec import cerq_bundle

    b = cerq_bundle(TORNGAT)  # the Labrador-border target carries PT_QC_N4_FORME = MA
    assert ("PT_QC_N4_FORME", "MA") in b.unresolved
    assert "MA" in b.note and "undecoded rather than guessed" in b.note


@_qc_only
def test_nl_only_ecoregion_has_no_quebec_component():
    from ctef.quebec import cerq_bundle

    b = cerq_bundle("Kingurutik-Fraser")
    assert b.present is False and b.excerpt is None


@_data_only
def test_qc_owned_sheet_carries_cerq_excerpt_and_note():
    from ctef.ingest import load_factsheet_data

    f = load_factsheet_data(NORD_QC)
    cerq = [e for e in f.excerpts if e.document.startswith("CERQ")]
    assert cerq and cerq[0].caveat != "former ecoregion; new unit is a re-composition"
    # Build 12 compressed the Build 11 clause; the Quebec sourcing is still stated, once.
    assert "CERQ Level 3/4 abiotic attributes" in f.source_note
    assert "not yet extracted" not in f.source_note


@_data_only
def test_cross_border_nl_unit_gets_cerq_for_qc_part():
    from ctef.ingest import load_factsheet_data

    f = load_factsheet_data("Michikamau-Smallwood")  # NL-owned, but has QC ecodistricts
    assert any(e.document.startswith("CERQ") for e in f.excerpts)
    assert "CERQ Level 3/4 abiotic attributes" in f.source_note


@_data_only
def test_cerq_introduces_no_validator_failure():
    """Feeding the CERQ bundle must not change number-fidelity: a data-only slot set validates."""
    from ctef.ingest import load_factsheet_data
    from ctef.crosswalk import change_section
    from ctef.validate import validate_slots

    for name in (COTE_NORD, NORD_QC, TORNGAT):
        f = load_factsheet_data(name)
        assert validate_slots({"change_since_1995": change_section(f)}, f).passed, name


@_data_only
def test_preview_cerq_citation_label():
    from ctef.datacontract import to_dict
    from ctef.ingest import load_factsheet_data
    from ctef.preview import render_html

    f = load_factsheet_data(NORD_QC)
    record = {
        **to_dict(f),
        "slots": {"physical_setting": "Broad plateaus of felsic bedrock mantled by thin till."},
        "section_provenance": {"physical_setting": "document"},
        "validation": {"passed": True, "flagged": {}}, "ecodistrict_count": len(f.ecodistrict_ids),
        "provenance": {"provider": "mock", "model": "mock", "generated_at": "now", "data_status": ""},
    }
    html = render_html(record)
    # Nord-du-Québec is QC-owned but its small Labrador portion still has an Atlas match, so a
    # document-basis section cites both: "Atlas / CERQ". The point is CERQ is now credited.
    assert "CERQ" in html and "basis-document" in html
