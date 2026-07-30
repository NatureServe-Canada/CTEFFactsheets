"""Build 13 — source budget allocation.

The defect: a shared, first-come-first-served budget consumed in rank order let a large rank-1
file take everything, so Nipishish-Goose (46.2% from the former NL Nipishish-Goose) was written
from Michikamau-Smallwood text alone. These tests pin the allocation maths, the overview-first
fill order, the loud failure on a zero allocation, and the fact that none of the new accounting
reaches the reader. Prose quality is judged on the regenerated outputs, not here.
"""

import re

import pytest

from ctef.rollup import LOOKUP, METRICS_DIR
from ctef.sources import ATLAS_DIR, allocate, split_atlas_sections

_DATA = LOOKUP.exists() and METRICS_DIR.exists()
_data_only = pytest.mark.skipif(not _DATA, reason="real Labrador data not present")
_ATLAS = ATLAS_DIR.exists() and any(ATLAS_DIR.glob("*.txt"))
_atlas_only = pytest.mark.skipif(not _ATLAS, reason="Atlas source text not present")

NIPISHISH = "Nipishish-Goose"
MICHIKAMAU = "Michikamau-Smallwood"
LAKE_MELVILLE = "Lake Melville"
PARADISE = "Paradise River"  # the control: already complete before this build


def _load(name):
    from ctef.ingest import load_factsheet_data

    return load_factsheet_data(name)


def _by_doc(fdata):
    return {b["document"]: b for b in fdata.source_budget}


# --------------------------------------------------------------------------- #
# The allocator, in isolation — no data needed
# --------------------------------------------------------------------------- #

def test_floor_guarantees_every_contributor():
    """The core fix: a dominant source can never take the whole budget."""
    alloc, effective = allocate([28_190, 16_493], [53.77, 46.21], total=40_000, floor=6_000)
    assert min(alloc) >= 6_000
    assert sum(alloc) == effective == 40_000


def test_nipishish_allocation_is_proportional_not_greedy():
    """Floors first, remainder proportional, spare redistributed. The greedy-by-rank answer
    (28,190 / 11,810 — rank 1 satisfied to need first) is the defect, not the target."""
    alloc, _ = allocate([28_190, 16_493], [53.77, 46.21], total=40_000, floor=6_000)
    michikamau, nipishish = alloc
    assert nipishish == 16_493            # the previously-starved source gets its whole file
    assert michikamau == 40_000 - 16_493  # and the dominant source still gets 83%
    assert 0.83 == pytest.approx(michikamau / 28_190, abs=0.01)


def test_michikamau_allocation_caps_the_dominant_source():
    """Same allocator, different split: at 89.5/10.2 the dominant source is the one that caps,
    and its spare flows to the secondary. Nothing about rank changes."""
    alloc, _ = allocate([28_190, 16_493], [89.46, 10.18], total=40_000, floor=6_000)
    assert alloc[0] == 28_190                    # capped at need, not at its proportional share
    assert alloc[1] == 40_000 - 28_190 == 11_810  # the spare is redistributed, not wasted
    assert alloc[1] > 6_000                       # comfortably above its floor


def test_rank_is_not_an_input():
    """Reversing the argument order must permute the result and nothing else."""
    a, _ = allocate([28_190, 16_493], [53.77, 46.21], total=40_000, floor=6_000)
    b, _ = allocate([16_493, 28_190], [46.21, 53.77], total=40_000, floor=6_000)
    assert a == list(reversed(b))


def test_unused_allocation_is_redistributed_not_wasted():
    alloc, _ = allocate([2_000, 30_000], [50.0, 50.0], total=40_000, floor=6_000)
    assert alloc == [2_000, 30_000]  # both fully satisfied, nothing lost chasing proportions
    alloc2, _ = allocate([2_000, 30_000], [90.0, 10.0], total=20_000, floor=6_000)
    assert alloc2[0] == 2_000 and alloc2[1] == 18_000 and sum(alloc2) == 20_000


def test_floors_raise_the_total_rather_than_drop_a_contributor():
    """Five contributors x a 6,000 floor exceeds a 20,000 budget. Nobody is dropped."""
    alloc, effective = allocate([9_000] * 5, [20.0] * 5, total=20_000, floor=6_000)
    assert effective == 30_000 and alloc == [6_000] * 5
    assert min(alloc) > 0


def test_allocator_never_returns_zero_for_a_real_source():
    alloc, _ = allocate([50_000, 10], [99.9, 0.1], total=40_000, floor=6_000)
    assert alloc[1] == 10  # a tiny file is fed whole, never zeroed
    assert all(a > 0 for a in alloc)


def test_allocator_terminates_on_degenerate_weights():
    alloc, _ = allocate([10_000, 10_000], [0.0, 0.0], total=15_000, floor=1_000)
    assert sum(alloc) == 15_000 and all(a >= 1_000 for a in alloc)


# --------------------------------------------------------------------------- #
# Section detection
# --------------------------------------------------------------------------- #

@_atlas_only
def test_section_split_on_every_atlas_file():
    """The overview boundary resolves on all 12 files, including the malformed
    'A-01Cape Chidley Ecodistrict' heading with no space after the code."""
    seen_no_boundary = []
    for path in sorted(ATLAS_DIR.glob("*.txt")):
        overview, detail, found = split_atlas_sections(path.read_text(encoding="utf-8"))
        assert overview, path.name  # never empty: the fallback promotes the detail
        if found:
            assert detail and not re.match(r"^[A-Z]-\d", overview)
            assert re.match(r"^[A-Z]-\d", detail)
            assert len(overview) < 6_000, f"{path.name}: overview exceeds the budget floor"
        else:
            seen_no_boundary.append(path.name)
    # saglek.txt is a single-ecodistrict extract with no ecoregion preamble — the one real
    # head-of-file fallback in the set.
    assert seen_no_boundary == ["saglek.txt"]


@_atlas_only
def test_cape_chidley_malformed_heading_is_caught():
    overview, detail, found = split_atlas_sections((ATLAS_DIR / "torngat.txt").read_text(encoding="utf-8"))
    assert found and detail.startswith("A-01Cape Chidley Ecodistrict")
    assert "Cape Chidley" not in overview


# --------------------------------------------------------------------------- #
# End to end — the acceptance cases
# --------------------------------------------------------------------------- #

@_data_only
def test_nipishish_goose_is_fed_both_sources():
    """The acceptance case. Before this build `source_documents` was literally
    ['Nature Atlas Vol 2 — Michikamau – Smallwood'] on a sheet named Nipishish-Goose."""
    f = _load(NIPISHISH)
    docs = [e.document for e in f.excerpts]
    assert len(docs) == 2
    assert any("Nipishish" in d for d in docs) and any("Michikamau" in d for d in docs)
    budget = _by_doc(f)
    nip = next(b for d, b in budget.items() if "Nipishish" in d)
    mic = next(b for d, b in budget.items() if "Michikamau" in d)
    assert nip["chars_fed"] == nip["chars_available"]  # the starved source now gets its whole file
    assert nip["truncated"] is False
    assert 0.83 == pytest.approx(mic["chars_fed"] / mic["chars_available"], abs=0.01)
    # ...and both are weighted by their real share, roughly 54/46.
    assert 53.77 == pytest.approx(mic["overlap_pct"], abs=0.05)
    assert 46.21 == pytest.approx(nip["overlap_pct"], abs=0.05)


@_data_only
def test_michikamau_gains_its_ten_percent_secondary():
    """Same rule, same defect: the >=10% secondary was always admitted, only the budget
    starved it."""
    f = _load(MICHIKAMAU)
    budget = _by_doc(f)
    assert len(budget) == 2
    nip = next(b for d, b in budget.items() if "Nipishish" in d)
    assert nip["chars_fed"] > 6_000 and nip["overlap_pct"] == pytest.approx(10.18, abs=0.05)


@_data_only
def test_no_contributing_source_is_ever_fed_zero():
    from ctef.rollup import load_manifest

    for name in load_manifest():
        for b in _load(name).source_budget:
            assert b["chars_fed"] > 0, f"{name}: {b['document']} fed zero"


@_data_only
def test_zero_allocation_fails_loudly(monkeypatch):
    """Defensive, and deliberately so: after this build a resolvable source can no longer be fed
    zero characters, so if it ever happens it is an allocator defect and must stop the run for
    that ecoregion rather than quietly ship a sheet missing a source. A source with no file at
    all is a different thing entirely — a data gap, handled as a note (see the source_note
    tests) — and the two must never be conflated."""
    from ctef import sources
    from ctef.crosswalk import crosswalk_matches

    monkeypatch.setattr(sources._Contributor, "fill", lambda self, limit: "")
    with pytest.raises(sources.SourceAllocationError, match="never be fed zero"):
        sources.sources_for_matches(NIPISHISH, crosswalk_matches(NIPISHISH))


@_data_only
def test_missing_dominant_source_reaches_the_reader():
    """A secondary with no source file is a qa_note; the DOMINANT one missing leaves the sheet
    substantially undescribed, so it belongs in the reader-facing note (still two sentences)."""
    from ctef.sources import SourceNote, _note, compose_source_note

    secondary = _note(["Kingurutik-Fraser"], ["Some Secondary"])
    assert "Some Secondary" not in secondary.fragment
    assert any("Some Secondary" in n for n in secondary.qa_notes)

    dominant = _note([], ["Big Unit"], dominant_missing="Big Unit")
    assert "no Atlas entry for the main former unit, NL Big Unit" in dominant.fragment
    note = compose_source_note([dominant.fragment])
    assert note.startswith("Description:") and note.count("Description:") == 1
    assert isinstance(dominant, SourceNote)


@_data_only
def test_lake_melville_now_reads_most_of_its_source():
    f = _load(LAKE_MELVILLE)
    b = f.source_budget[0]
    assert b["truncated"] is True
    assert 0.875 == pytest.approx(b["chars_fed"] / b["chars_available"], abs=0.01)  # was 22%


@_data_only
def test_paradise_river_control_is_unchanged():
    """Already complete before this build: it must still be fed whole and untruncated, which is
    how we know the change is targeted and not just perturbing every sheet."""
    f = _load(PARADISE)
    b = f.source_budget[0]
    assert b["truncated"] is False and b["chars_fed"] == b["chars_available"]
    assert b["chars_fed"] < 6_000  # smaller than the floor, so the floor is not what saved it


@_data_only
def test_every_overview_precedes_any_detail():
    """The ordering guarantee falls out of floors-first, because every overview is smaller than
    the floor. Verified on the sheet where the budget actually binds."""
    f = _load(NIPISHISH)
    for e in f.excerpts:
        head = e.text.split("\n\n", 1)[0]
        assert not re.match(r"^[A-Z]-\d", head), e.document  # leads with prose, not a section code
    for name in ("Michikamau – Smallwood", "Nipishish - Goose"):
        text = next(e.text for e in f.excerpts if name in e.document)
        assert re.search(r"(?m)^[A-Z]-\d", text), f"{name}: detail never reached"


@_data_only
def test_budget_accounting_matches_the_actual_text():
    from ctef.rollup import load_manifest

    for name in load_manifest():
        f = _load(name)
        assert len(f.source_budget) == len([e for e in f.excerpts if not e.document.startswith("CERQ")])
        for e, b in zip([x for x in f.excerpts if not x.document.startswith("CERQ")], f.source_budget):
            assert b["document"] == e.document
            assert b["chars_fed"] == len(e.text)
            assert b["chars_fed"] <= b["chars_available"]
            assert b["truncated"] == (b["chars_fed"] < b["chars_available"])


# --------------------------------------------------------------------------- #
# The overlap share reaches the model; the accounting reaches nobody
# --------------------------------------------------------------------------- #

@_data_only
def test_prompt_states_each_source_overlap_share():
    """The floor guarantees presence, not parity: a 10% source can receive ~15% of the fed
    characters, so the prompt has to carry the real share."""
    from ctef.prompt import build_user_content

    uc = build_user_content(_load(MICHIKAMAU))
    assert 'overlap="89.5%"' in uc and 'overlap="10.2%"' in uc
    assert uc.index('overlap="89.5%"') < uc.index('overlap="10.2%"')


def test_master_prompt_tells_the_model_to_weight_by_share():
    from ctef.prompt import PROMPT_PATH

    mp = PROMPT_PATH.read_text(encoding="utf-8").lower()
    assert "weight your prose by that share" in mp
    assert "not by how long each block is" in mp


@_data_only
def test_truncation_is_recorded_internally_and_renders_nowhere():
    from ctef.datacontract import to_dict
    from ctef.preview import render_html

    f = _load(LAKE_MELVILLE)
    qa = " ".join(f.qa_notes)
    assert "truncated to fit the source budget" in qa
    assert "source_budget" not in f.source_note and "truncat" not in f.source_note.lower()
    # Digit-free on purpose: exact counts live on the record, never in front of the model.
    note = next(n for n in f.qa_notes if "truncated" in n)
    assert not re.search(r"\d", note), note

    record = {
        **to_dict(f), "slots": {}, "section_provenance": {},
        "validation": {"passed": True, "flagged": {}}, "ecodistrict_count": 1,
        "source_documents": [e.document for e in f.excerpts],
        "provenance": {"provider": "mock", "model": "mock", "generated_at": "now", "data_status": ""},
    }
    html = render_html(record)
    for leak in ("truncat", "source budget", "chars_fed", "overview"):
        assert leak not in html.lower(), leak


@_data_only
def test_saglek_missing_overview_is_flagged_not_hidden():
    f = _load("Boreal Woodland Torngat Mountains")
    assert f.source_budget[0]["overview_detected"] is False
    assert any("no ecoregion-level overview" in n for n in f.qa_notes)


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

def test_source_budget_is_configurable_and_validated(monkeypatch):
    from config import settings

    settings.get_source_budget.cache_clear()
    assert settings.get_source_budget().total_chars == 40_000
    assert settings.get_source_budget().floor_chars == 6_000

    settings.get_source_budget.cache_clear()
    monkeypatch.setenv("SOURCE_BUDGET_CHARS", "80000")
    assert settings.get_source_budget().total_chars == 80_000

    for bad in ("0", "-1", "lots"):
        settings.get_source_budget.cache_clear()
        monkeypatch.setenv("SOURCE_BUDGET_CHARS", bad)
        with pytest.raises(RuntimeError):
            settings.get_source_budget()

    settings.get_source_budget.cache_clear()
    monkeypatch.setenv("SOURCE_BUDGET_CHARS", "1000")
    monkeypatch.setenv("SOURCE_FLOOR_CHARS", "5000")
    with pytest.raises(RuntimeError, match="exceeds"):
        settings.get_source_budget()

    monkeypatch.undo()
    settings.get_source_budget.cache_clear()


@_data_only
def test_validator_still_passes_on_every_sheet():
    """More source text is more opportunity for a stale number to leak. The cardinal rule holds."""
    from ctef.crosswalk import change_section
    from ctef.rollup import load_manifest
    from ctef.validate import validate_slots

    for name in load_manifest():
        f = _load(name)
        assert validate_slots({"change_since_1995": change_section(f)}, f).passed, name
