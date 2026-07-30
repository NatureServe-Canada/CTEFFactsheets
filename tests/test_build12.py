"""Build 12 — readability pass + APA references block.

One test per definition-of-done bullet: the split `source_note` (item 1), named denominators and
the CERQ correspondence sentence (item 2), the anchored IndVal row (item 3), the deduplicated
ecodistrict table (item 4), and usage-driven APA references (item 5). Plus the two regressions
this build had to fix: the crosswalk denominator is the Labrador portion, and the preview's
citation tag now actually reaches production records.
"""

import re

import pytest

from ctef.rollup import LOOKUP, METRICS_DIR
from ctef.quebec import DOM_DIR, _csv_path

_DATA = LOOKUP.exists() and METRICS_DIR.exists()
_data_only = pytest.mark.skipif(not _DATA, reason="real Labrador data not present")
_QC = _DATA and _csv_path() is not None and DOM_DIR.exists()
_qc_only = pytest.mark.skipif(not _QC, reason="real data + Quebec CERQ package not present")

COTE_NORD = "Middle and Lower Côte-Nord Plateau"
NORD_QC = "Nord-du-Québec Central Plateau"
TORNGAT_ALPINE = "Alpine Arctic Torngat Mountains"
NL_ONLY = "Kingurutik-Fraser"


def _load(name):
    from ctef.ingest import load_factsheet_data

    return load_factsheet_data(name)


_ABBR = re.compile(r"\b(St|Vol|Mt|No)\.")


def _sentences(text: str) -> list[str]:
    """Split on sentence ends only. A naive ``split(". ")`` breaks on "St. Lawrence" and
    "Vol. 2", which is exactly the kind of text these sheets are full of."""
    masked = _ABBR.sub(r"\1<DOT>", text)
    parts = re.split(r"\.\s+(?=[A-Z])", masked)
    return [p.replace("<DOT>", ".").strip() for p in parts if p.strip()]


def _record(name, **extra):
    """A record shaped like the pipeline's, so preview tests exercise the real shape."""
    from ctef.datacontract import to_dict
    from ctef.species import indval_pilot_range

    f = _load(name)
    rec = {
        **to_dict(f),
        "slots": {"physical_setting": "Broad plateaus mantled by thin till."},
        "section_provenance": {"physical_setting": "document"},
        "validation": {"passed": True, "flagged": {}},
        "ecodistrict_count": len(f.ecodistrict_ids),
        "source_documents": [e.document for e in f.excerpts],
        "indval_pilot_range": list(indval_pilot_range() or []),
        "provenance": {"provider": "mock", "model": "mock", "generated_at": "now", "data_status": ""},
    }
    rec.update(extra)
    return rec


# --------------------------------------------------------------------------- #
# Item 1 — source_note is two sentences of sourcing, and nothing else
# --------------------------------------------------------------------------- #

def test_compose_source_note_shape():
    from ctef.sources import QUANT_SENTENCE, compose_source_note

    note = compose_source_note(["Labrador Nature Atlas Vol. 2 (X)", "the Quebec portion from CERQ"])
    assert note == f"Description: Labrador Nature Atlas Vol. 2 (X); the Quebec portion from CERQ. {QUANT_SENTENCE}"
    assert compose_source_note([]) == QUANT_SENTENCE  # never a dangling "Description: ."


@_qc_only
def test_source_note_is_short_and_carries_no_internal_caveats():
    f = _load(COTE_NORD)  # the 803-character offender
    assert len(f.source_note) <= 260, f.source_note
    assert f.source_note == (
        "Description: Labrador Nature Atlas Vol. 2 (North St. Lawrence); the Quebec portion "
        "from CERQ Level 3/4 abiotic attributes. Quantitative values from the CTEF ClORP "
        "ecodistrict metrics."
    )
    for internal in ("IndVal", "WesternMontane", "anomalous", "coverage gap", "ED1424", "Dufrene"):
        assert internal not in f.source_note, internal


@_qc_only
def test_internal_caveats_land_in_qa_notes():
    """Nothing is dropped: every caveat removed from source_note must still be recorded."""
    qa = " ".join(_load(COTE_NORD).qa_notes)
    assert "not a percentage" in qa                     # the IndVal method caveat
    assert "WesternMontane" in qa and "anomalous" in qa  # the suspect source column
    assert "coverage gap" in qa                          # blank QC overlay pieces
    assert "ED1424" in qa                                # the blank-value district


# --------------------------------------------------------------------------- #
# Item 2 — denominators in words, no 99.5-100% noise, CERQ correspondence
# --------------------------------------------------------------------------- #

@_data_only
def test_every_percentage_names_its_denominator():
    """Any sentence stating a share must say what it is a share OF (Build 12 item 2)."""
    from ctef.crosswalk import change_section
    from ctef.rollup import load_manifest

    for name in load_manifest():
        s = change_section(_load(name))
        for sentence in (x for x in _sentences(s) if "%" in x):
            assert re.search(
                r"of (its|the unit's|this unit's) (total|Labrador) area", sentence
            ), f"{name}: {sentence}"


@_data_only
def test_cross_border_units_say_labrador_area_not_total():
    """The crosswalk's denominator is the unit's NL area, so a cross-border unit must never
    claim "of its total area" — the defect this build's wording exposed."""
    from ctef.crosswalk import change_section

    for name in (COTE_NORD, "Michikamau-Smallwood", TORNGAT_ALPINE, "Mecatina River"):
        s = change_section(_load(name))
        assert "Labrador area" in s, name
        assert "total area" not in s, name
    single = change_section(_load(NL_ONLY))  # 100% NL: "total area" is the truthful phrasing
    assert "of its total area" in single and "Labrador area" not in single


@_data_only
def test_per_ecodistrict_noise_percentages_are_gone():
    from ctef.crosswalk import change_section
    from ctef.rollup import load_manifest

    for name in load_manifest():
        s = change_section(_load(name))
        origin = next((x for x in _sentences(s) if x.startswith(("By ecodistrict", "Its single"))), None)
        if origin is None:
            continue
        # No 95%-and-up per-ecodistrict share survives as a number; the adverb carries it.
        for tok in re.findall(r"\((\d+(?:\.\d+)?)%\)", origin):
            assert float(tok) < 95.0, f"{name}: noise precision {tok}% in {origin}"
        assert "entirely" in origin or "%" in origin


@_data_only
def test_origin_sentence_follows_sentence_one_ranking():
    """The Côte-Nord bug: sentence 2 named Mecatina River first while sentence 1 named North
    St. Lawrence, reading as a contradiction."""
    from ctef.crosswalk import change_section

    first, origin = _sentences(change_section(_load(COTE_NORD)))[:2]
    assert "North St. Lawrence" in first
    assert origin.startswith("By ecodistrict")
    # Sentence 1 now also names the sub-threshold former unit sentence 2 uses...
    assert "with a small part from the former NL Mecatina River" in first
    # ...and sentence 2 leads with the dominant unit, not the alphabetically-first one.
    assert origin.index("North St. Lawrence") < origin.index("Mecatina River")


@_qc_only
def test_cerq_correspondence_is_a_change_statement():
    from ctef.crosswalk import change_section
    from ctef.quebec import cerq_correspondence

    corr = cerq_correspondence(COTE_NORD)
    assert corr is not None and corr.district_count == 225
    assert corr.province == "Plateau de la Moyenne-et-Basse-Côte-Nord"

    s = change_section(_load(COTE_NORD))
    assert "In Quebec, the unit takes in 225 CERQ ecological districts" in s
    assert "natural province" in s
    # No level digit: "ecological district" IS the CERQ Level 4 unit, so the parenthetical would
    # be redundant and would put a bare 4 into a validated slot.
    assert "Level 4" not in s and "(Level" not in s


@_data_only
def test_nl_only_unit_has_no_quebec_sentence():
    from ctef.crosswalk import change_section

    s = change_section(_load(NL_ONLY))
    assert "Quebec" not in s and "CERQ" not in s


@_qc_only
def test_cerq_district_count_is_authoritative_to_the_validator():
    from ctef.crosswalk import change_section
    from ctef.rollup import load_manifest
    from ctef.validate import allowed_numbers, validate_slots

    f = _load(COTE_NORD)
    assert 225.0 in allowed_numbers(f)
    # The validator is not widened for sheets with no Quebec part.
    assert 225.0 not in allowed_numbers(_load(NL_ONLY))
    for name in load_manifest():  # the whole deterministic paragraph still passes everywhere
        g = _load(name)
        assert validate_slots({"change_since_1995": change_section(g)}, g).passed, name


# --------------------------------------------------------------------------- #
# Item 3 — the IndVal value carries a scale anchor and one line of gloss
# --------------------------------------------------------------------------- #

@_data_only
def test_indval_pilot_range_brackets_every_published_value():
    from ctef.species import GENERAL_METRIC_NAME, indval_pilot_range
    from ctef.rollup import load_manifest

    lo, hi = indval_pilot_range()
    assert (lo, hi) == (24, 180)  # deterministic over the manifest, floored/ceiled
    for name in load_manifest():
        m = next((c for c in _load(name).continuous if c.name == GENERAL_METRIC_NAME), None)
        if m and m.mean is not None:
            assert lo <= m.mean <= hi, name  # no sheet reads as outside its own range


@_data_only
def test_indval_folded_into_land_cover_panel_with_anchor():
    from ctef.preview import render_html

    html = render_html(_record(NL_ONLY))
    assert "Boreal tree-species indicator" in html
    assert "pilot range 24 to 180" in html
    # Folded in, not its own section, and never a percentage.
    assert "<h2>Boreal" not in html
    assert not re.search(r"Boreal tree-species indicator</td><td>[\d.]+\s*%", html)
    # One line of gloss; the method definition is not on the page.
    assert "stronger boreal tree-species signal" in html
    assert "Dufrene" not in html and "negligible" not in html


# --------------------------------------------------------------------------- #
# Item 4 — all ecodistricts, as a jurisdiction-grouped table, deduplicated
# --------------------------------------------------------------------------- #

@_qc_only
def test_ecodistrict_table_lists_quebec_names_and_dedupes_cross_border():
    from ctef.preview import render_html

    html = render_html(_record(COTE_NORD))
    assert "<table class=\"eds\">" in html
    assert "<th>Ecodistrict</th><th>Jurisdiction</th>" in html
    # Quebec names are rendered now, in French, rather than collapsed to a count.
    assert "Basses collines de la Rivière Bujeault" in html  # Quebec-only ecodistrict
    assert "Forteau Barrens" in html                          # Labrador ecodistrict
    # Both border-split names (each carried by an NL and a QC LINKID) appear ONCE, with both
    # jurisdictions named, so neither reads as a duplication bug.
    for shared in ("Basses collines de la Rivière Mistanipisipou", "Basses collines du lac Gaffaret"):
        assert html.count(f"<td>{shared}</td>") == 1, shared
        row = re.search(rf"<td>{re.escape(shared)}</td><td>([^<]*)</td>", html).group(1)
        assert "Labrador" in row and "Quebec" in row, shared
    # The unit/name gap is explained by design, not left looking like an error.
    assert "39 ecodistrict units (37 distinct names)" in html
    assert "4 in Labrador" in html and "35 in Quebec" in html
    assert "2 names occur in both jurisdictions" in html


@_data_only
def test_single_jurisdiction_ecodistrict_table():
    from ctef.preview import render_html

    html = render_html(_record(NL_ONLY))
    assert "5 ecodistricts, all in Labrador." in html
    assert "Upper Kingurutik" in html and "distinct names" not in html


# --------------------------------------------------------------------------- #
# Item 5 — APA references, usage-driven, never invented
# --------------------------------------------------------------------------- #

def test_registry_entries_are_wellformed_and_sourced():
    from ctef.references import REFERENCES

    for key, r in REFERENCES.items():
        assert r.key == key
        # APA closes an entry with a period unless it ends on a DOI/URL, which takes none.
        assert r.apa.strip() == r.apa and r.apa
        assert r.apa.endswith(".") or "http" in r.apa.rsplit(" ", 1)[-1], f"{key}: {r.apa!r}"
        assert r.sort_key and r.sort_key == r.sort_key.lower()
        assert r.stated_in, f"{key}: every entry must record where its citation was read from"
        assert bool(r.qa_note) == (not r.verified), f"{key}: fallbacks must be flagged"
        assert "–" not in r.apa and "—" not in r.apa  # house dash rule


@_qc_only
def test_qc_sheet_cites_cerq_and_nl_only_sheet_does_not():
    qc = {r["key"] for r in _load(COTE_NORD).references}
    nl = {r["key"] for r in _load(NL_ONLY).references}
    assert {"cerq_data", "cerq_guide"} <= qc
    assert not ({"cerq_data", "cerq_guide"} & nl)
    # Usage-driven the other way too: both used the Atlas, the metrics, ClimateNA and SCANFI.
    for key in ("atlas", "clorp", "climatena", "scanfi", "indval"):
        assert key in qc and key in nl, key
    # ESWG 1995 is deliberately absent: it reaches us only through the Atlas.
    assert "eswg" not in qc and "eswg" not in nl


@_data_only
def test_references_are_alphabetical_and_fallbacks_flagged():
    f = _load(NL_ONLY)
    keys = [r["apa"] for r in f.references]
    assert keys and len(keys) == len(set(keys))
    from ctef.references import REFERENCES

    order = [REFERENCES[r["key"]].sort_key for r in f.references]
    assert order == sorted(order)
    # Every unverified entry produced a qa_note naming it, and ClimateNA carries the candidate.
    qa = " ".join(f.qa_notes)
    for r in f.references:
        if not r["verified"]:
            assert "References:" in qa
    assert "candidate reference, requires verification" in qa.lower()
    assert "PLoS ONE" in qa  # the lead is preserved for a human, not asserted by the pipeline
    # ...and the pipeline never asserts that journal in the rendered reference itself.
    climatena = next(r for r in f.references if r["key"] == "climatena")
    assert "PLoS" not in climatena["apa"] and climatena["verified"] is False


@_data_only
def test_references_render_at_the_end_of_page_two():
    from ctef.crosswalk import change_section
    from ctef.preview import render_html

    f = _load(NL_ONLY)
    html = render_html(
        _record(NL_ONLY, slots={"change_since_1995": change_section(f)},
                section_provenance={"change_since_1995": "data"})
    )
    assert "<h2>References" in html and 'class="refs"' in html
    assert "Riley, J. L., Notzl, L., &amp; Greene, R. (2013)" in html  # HTML-escaped ampersand
    assert html.index("<h2>References") > html.index("Change since the former delineation")
    # The heading avoids "1995": we compare against the former NL delineation, not the national
    # 1995 framework, and the reference list must not imply otherwise.
    assert "Change since the former delineation" in html


# --------------------------------------------------------------------------- #
# The Build 11 preview regression this build fixes
# --------------------------------------------------------------------------- #

@_qc_only
def test_pipeline_record_carries_sources_so_cerq_tag_renders():
    """Build 11's CERQ citation tag never reached production: `run_one` omitted the sources from
    the record, so `_doc_label` always fell through to "Nature Atlas"."""
    from ctef.preview import _doc_label, render_html

    rec = _record(NORD_QC)
    assert rec["source_documents"], "the record must name the documents that were fed"
    assert "CERQ" in _doc_label(rec)
    assert 'class="basis basis-document">Atlas / CERQ' in render_html(rec)
    # An NL-only sheet still says Nature Atlas, and never CERQ.
    assert _doc_label(_record(NL_ONLY)) == "Nature Atlas"
