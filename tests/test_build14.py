"""Final output refinements: the distinguishing section, the two land-cover classifications,
the hyphen family, and class labels leaking into prose as database field names.

The codepoint test is deliberately an allowlist rather than a list of characters to remove: a
character that is neither ASCII nor explicitly allowed should fail the suite, so that admitting
it is a decision someone makes rather than a silent survivor of a sanitizer written before it
first appeared.
"""

import json
import re

import pytest

from ctef.generate import ALLOWED_NON_ASCII, clean_slots, non_ascii_offenders
from ctef.pipeline import OUTPUT_DIR
from ctef.rollup import LOOKUP, METRICS_DIR, _label_quality

_DATA = LOOKUP.exists() and METRICS_DIR.exists()
_data_only = pytest.mark.skipif(not _DATA, reason="real Labrador data not present")

_RECORDS = sorted(OUTPUT_DIR.glob("*.json")) if OUTPUT_DIR.exists() else []
_output_only = pytest.mark.skipif(not _RECORDS, reason="no generated records in outputs/")


def _load(name):
    from ctef.ingest import load_factsheet_data

    return load_factsheet_data(name)


def _records():
    return [json.loads(p.read_text(encoding="utf-8")) for p in _RECORDS]


def _mock_record(fdata):
    from ctef.datacontract import to_dict

    return {
        **to_dict(fdata),
        "slots": {},
        "section_provenance": {},
        "validation": {"passed": True, "flagged": {}},
        "ecodistrict_count": len(fdata.ecodistrict_ids),
        "provenance": {"provider": "mock", "model": "mock", "generated_at": "now", "data_status": ""},
    }


# --------------------------------------------------------------------------- #
# distinguishing is physical character, not a statistics summary
# --------------------------------------------------------------------------- #

def test_master_prompt_constrains_distinguishing_and_chips():
    from ctef.prompt import PROMPT_PATH

    mp = PROMPT_PATH.read_text(encoding="utf-8")
    assert "not a statistics summary" in mp.lower()
    assert "At most ONE numeric figure" in mp
    assert "Terrain ruggedness index is 46.8" in mp  # the observed failure, as the anti-pattern
    assert "never a measurement" in mp  # the same preference carried to chips


@_output_only
def test_distinguishing_carries_at_most_one_figure():
    over = {}
    for rec in _records():
        figures = re.findall(r"\d+(?:[.,]\d+)?", str(rec["slots"].get("distinguishing", "")))
        if len(figures) > 1:
            over[rec["ecoregion_id"]] = figures
    assert not over, f"more than one figure in distinguishing: {over}"


@_output_only
def test_chips_carry_no_measurements():
    bad = {
        rec["ecoregion_id"]: [c for c in rec["slots"].get("chips", []) if re.search(r"\d", str(c))]
        for rec in _records()
    }
    assert not {k: v for k, v in bad.items() if v}


# --------------------------------------------------------------------------- #
# One land-cover classification narrates; both stay on the record and the panel
# --------------------------------------------------------------------------- #

@_data_only
def test_only_one_land_cover_classification_reaches_the_prompt():
    from ctef.prompt import build_user_content

    f = _load("Paradise River")
    assert {"Land cover", "Land cover register"} <= {c.name for c in f.categorical}  # both roll up

    body = build_user_content(f).split("<authoritative_data", 1)[1].split(">", 1)[1]
    payload = json.loads(body.split("</authoritative_data>")[0])
    fed = {c["name"] for c in payload["categorical"]}
    assert "Land cover" in fed and "Land cover register" not in fed  # only one narrates


@_data_only
def test_both_registers_render_in_the_panel_under_their_own_headings():
    from ctef.preview import render_html

    html = render_html(_mock_record(_load("Paradise River")))
    assert "Land cover register" in html and "2020 Canada Land Cover" in html
    assert html.count('class="subhead"') >= 2  # each labelled, never silently juxtaposed


@_output_only
def test_no_sentence_mixes_two_classification_systems():
    """The reader-visible symptom: two percentages from different classifications side by side,
    which look like an arithmetic error and can exceed 100% together."""
    register_terms = ("treed non-wetland", "wetland non-treed", "treed wetland", "land-cover register")
    offenders = []
    for rec in _records():
        body = str(rec["slots"].get("vegetation_landcover", ""))
        for sentence in re.split(r"(?<=[.!?])\s+", body):
            low = sentence.lower()
            if len(re.findall(r"\d+(?:\.\d+)?%", sentence)) >= 2 and any(t in low for t in register_terms):
                offenders.append((rec["ecoregion_id"], sentence))
    assert not offenders, offenders


# --------------------------------------------------------------------------- #
# Class labels that cannot make a true sentence are withheld, not printed
# --------------------------------------------------------------------------- #

def test_label_quality_detects_both_failure_modes():
    from ctef.datacontract import ClassShare

    def cs(*labels):
        return [ClassShare(label=lb, proportion=0.1, area_m2=1.0) for lb in labels]

    assert "share one label" in _label_quality(cs("Low", "Low", "Low"))
    assert "raw source codes" in _label_quality(cs("T", "R", "M", "Gravel"))
    assert _label_quality(cs("Wetland", "Water", "Treed non-wetland")) == ""
    assert _label_quality([]) == ""


@_data_only
def test_degenerate_variables_are_withheld_but_kept_on_record():
    from ctef.preview import _class_table
    from ctef.prompt import build_user_content

    f = _load("Paradise River")
    withheld = [c for c in f.categorical if c.label_quality]
    assert {c.name for c in withheld} == {"Surficial geology", "Bedrock geology"}

    user = build_user_content(f)
    for c in withheld:
        assert f'"name": "{c.name}"' not in user   # never narrated
        assert _class_table(vars(c), c.name) == ""  # never rendered as a panel row
        assert c.classes                            # but still on the record, for audit
    assert any("withheld from the prose and the panel" in n for n in f.qa_notes)

    # ...and a withheld variable is no longer cited, because the sheet no longer uses it.
    keys = {r["key"] for r in f.references}
    assert "surficial" not in keys and "bedgeo" not in keys
    assert "landcov" in keys and "clorp" in keys  # what the sheet does use is still cited


# --------------------------------------------------------------------------- #
# The hyphen family, and the allowlist that closes it
# --------------------------------------------------------------------------- #

def test_hyphen_family_is_normalised():
    out = clean_slots(
        {
            "nb": "low‑relief, wind‑exposed sub‑polar terrain",
            "hy": "a well‐drained site",
            "fig": "‒",
            "minus": "−5 degrees",
            "bar": "a ridge ― then a valley",
        }
    )
    assert out["nb"] == "low-relief, wind-exposed sub-polar terrain"
    assert out["hy"] == "a well-drained site"
    assert out["fig"] == "-" and out["minus"] == "-5 degrees"
    assert out["bar"] == "a ridge, then a valley"
    assert not non_ascii_offenders(out)


def test_typographic_punctuation_is_normalised():
    """The allowlist found a curly apostrophe in a live sheet that the dash-only sanitizer had
    no rule for. That is the whole point of an allowlist over a list of known offenders."""
    out = clean_slots(
        {
            "apos": "the plateau’s edge",
            "quotes": "a so-called “barren” slope",
            "ell": "and so on…",
            "nbsp": "52,894 km²",
        }
    )
    assert out["apos"] == "the plateau's edge"
    assert out["quotes"] == 'a so-called "barren" slope'
    assert out["ell"] == "and so on..."
    assert out["nbsp"] == "52,894 km²"
    assert not non_ascii_offenders(out)


def test_allowlist_admits_only_deliberate_characters():
    assert set("°²") <= ALLOWED_NON_ASCII                  # units we ask for
    assert {"é", "è", "ô", "à", "ç"} <= ALLOWED_NON_ASCII   # French proper names
    for banned in ("‑", "–", "—", "‘", "“", " ", "…"):
        assert banned not in ALLOWED_NON_ASCII

    assert non_ascii_offenders({"a": "smart “quotes”", "b": ["ok", "ellipsis…"]}) == {
        "a": ["“", "”"], "b": ["…"]
    }
    assert non_ascii_offenders({"a": "-6.1 °C over 52,894 km² near Côte-Nord"}) == {}


@_output_only
def test_no_unexpected_codepoint_survives_in_any_generated_record():
    """Scans every generated slot in every record, so a new character has to be an explicit
    allowlist decision rather than something nobody noticed."""
    offenders = {}
    for rec in _records():
        found = non_ascii_offenders(rec["slots"])
        if found:
            offenders[rec["ecoregion_id"]] = found
    assert not offenders, offenders


# --------------------------------------------------------------------------- #
# Class labels read as English in prose
# --------------------------------------------------------------------------- #

@_output_only
def test_class_labels_are_not_capitalised_mid_sentence():
    labels = [
        "Water", "Wetland", "Treed non-wetland", "Inland water body", "Negligible",
        "Temperate or sub-polar needleleaf forest", "Sub-polar taiga needleleaf forest",
    ]
    pattern = re.compile(r"(?<=[a-z,] )(" + "|".join(re.escape(lb) for lb in labels) + r")\b")
    offenders = []
    for rec in _records():
        for key, value in rec["slots"].items():
            for item in (value if isinstance(value, list) else [value]):
                for m in pattern.finditer(str(item or "")):
                    offenders.append((rec["ecoregion_id"], key, m.group(1)))
    assert not offenders, offenders


def test_class_labels_are_lowercased_deterministically():
    """The prompt asks for this and the model complies on most runs but not all, so the
    sanitizer enforces it rather than leaving it to run-to-run variance."""
    labels = ("Temperate or sub-polar needleleaf forest", "Treed non-wetland", "Negligible",
              "Water", "Low", "Cape Chidley")
    out = clean_slots(
        {
            "a": "ground ice is Negligible across the unit",
            "b": "cover is Temperate or sub-polar needleleaf forest, with Water in the basins",
            "c": "Negligible ground ice is mapped here.",
            "d": "the ridge above Cape Chidley",
        },
        labels,
    )
    assert out["a"] == "ground ice is negligible across the unit"
    assert out["b"] == "cover is temperate or sub-polar needleleaf forest, with water in the basins"
    assert out["c"] == "Negligible ground ice is mapped here."  # sentence start is left alone
    assert out["d"] == "the ridge above Cape Chidley"           # proper noun is left alone


def test_master_prompt_states_the_label_and_classification_rules():
    from ctef.prompt import PROMPT_PATH

    mp = PROMPT_PATH.read_text(encoding="utf-8")
    assert "Class labels are data field names, not English" in mp
    assert "Never put two percentages from different classification systems in one sentence" in mp
