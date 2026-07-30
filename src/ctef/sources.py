"""Qualitative source-text ingestion — Nature Atlas Vol 2, crosswalk-driven (Build 06).

The authoritative descriptions are the **Labrador Nature Atlas Vol 2** (already extracted to
``data/labrador/sources/nature_atlas/*.txt``). ``crosswalk.py`` names which NL jurisdictional
unit(s) a CTEF ecoregion overlaps; ``nature_atlas_map.json`` maps each NL unit to its Atlas
file. The parks-ecoregion PDFs are retired to a labelled fallback (used only if an NL unit has
no Atlas entry).

Cardinal rule unchanged: source text supplies **voice and qualitative facts only**; every
number in the output comes from the deterministic roll-up / crosswalk, and the validator
rejects any number that leaks from the source.

Build 13 replaces the old shared, first-come-first-served character budget. That budget was
consumed in rank order, so a large rank-1 file could take all of it and a rank-2 source
contributing nearly half an ecoregion was read as zero characters (Nipishish-Goose). The budget
is now **allocated**: every contributing source is guaranteed a floor, the remainder is split in
proportion to each source's crosswalk overlap share, unused allocation is redistributed, and
each source's own text is filled ecoregion-overview first. Rank never enters the allocation.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .crosswalk import CrosswalkMatch
from .datacontract import SourceExcerpt

DATA_ROOT = (Path(__file__).resolve().parents[2] / "data" / "labrador").resolve()
ATLAS_DIR = DATA_ROOT / "sources" / "nature_atlas"
ATLAS_MAP_PATH = DATA_ROOT / "nature_atlas_map.json"
PDF_DIR = DATA_ROOT / "sources" / "parks_ecoregions"  # fallback only

#: An Atlas file is an ecoregion overview followed by per-ecodistrict sections, each opening on
#: a heading like "K-01 Rigolet Ecodistrict". One file in the set is malformed ("A-01Cape Chidley
#: Ecodistrict", no space after the code), hence the tolerant gap.
ATLAS_SECTION_HEADING = re.compile(r"(?m)^[A-Z]-\d{1,2}\s*\S.*?Ecodistrict\s*$")

# The two Torngat CTEF units both overlap NL "Torngat"; disambiguate the Boreal-Woodland one
# to the Saglek Atlas entry (the Alpine/Arctic one uses the default NL Torngat -> torngat.txt).
CTEF_ATLAS_OVERRIDE = {"boreal woodland torngat mountains": ["saglek.txt"]}

# Parks-PDF fallback (retired as primary). Keys normalised like the Atlas map.
NL_UNIT_TO_PDF = {
    "torngat": "publications-parks-ecoregions-lab-2-alpine-tundra.pdf",
    "kingurutik-fraser": "publications-parks-ecoregions-lab-3-high-subarctic-tundra.pdf",
    "coastal barrens": "publications-parks-ecoregions-lab-4-coastal-barrens.pdf",
    "lake melville": "publications-parks-ecoregions-lab-6-high-boreal.pdf",
    "mecatina river": "publications-parks-ecoregions-lab-8-low-subarctic.pdf",
    "paradise river": "publications-parks-ecoregions-lab-7-boreal-forest.pdf",
    "michikamau - smallwood": "publications-parks-ecoregions-lab-5-mid-subarctic.pdf",
}

_BOILER = re.compile(
    r"(?i)(www\.|https?:|@|parks and natural areas|department of environment|"
    r"government of newfoundland|all rights reserved|photo|illustration|copyright)"
)


def _key(s: str) -> str:
    """Normalise an NL unit name: NFC, dash + period + whitespace collapsed, casefolded."""
    s = unicodedata.normalize("NFC", s or "").replace("–", "-").replace("—", "-").replace(".", " ")
    return re.sub(r"\s+", " ", s).strip().casefold()


@lru_cache(maxsize=1)
def _atlas_map() -> dict[str, str]:
    raw = json.loads(ATLAS_MAP_PATH.read_text(encoding="utf-8")).get("map", {})
    return {_key(k): v for k, v in raw.items()}


def atlas_file_for_nl_unit(nl_unit: str) -> str | None:
    return _atlas_map().get(_key(nl_unit))


def pdf_for_nl_unit(nl_unit: str) -> str | None:
    return NL_UNIT_TO_PDF.get(_key(nl_unit))


def clean_atlas_text(raw: str) -> str:
    """Light cleaning: drop markdown headings, collapse blank runs. Keep the prose."""
    lines = [ln.rstrip() for ln in (raw or "").splitlines() if not ln.lstrip().startswith("#")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def extract_pdf_text(path: Path) -> str:
    from pypdf import PdfReader  # lazy (fallback only)

    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def clean_source_text(raw: str, cap: int | None = None) -> str:
    """Aggressive cleaning for the column-scrambled parks-PDF fallback. Uncapped by default —
    the allocator decides how much of it is fed (Build 13)."""
    text = (raw or "").replace("−", "-")
    kept: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if len(line) < 4 or _BOILER.search(line):
            continue
        letters = sum(c.isalpha() for c in line)
        if letters < max(4, 0.5 * len(line)):
            continue
        kept.append(line)
    cleaned = re.sub(r"\s+", " ", " ".join(kept)).strip()
    return cleaned[:cap] if cap else cleaned


def split_atlas_sections(raw: str) -> tuple[str, str, bool]:
    """An Atlas file split into (ecoregion overview, ecodistrict detail, boundary_found).

    The overview is everything before the first ecodistrict heading: it is the unit's defining
    description, so it must be read before any source's detail. ``saglek.txt`` is a
    single-ecodistrict extract with no ecoregion-level preamble at all, so there is genuinely no
    boundary to find; the whole file becomes the "overview" (a head-of-file fallback) and the
    caller records ``boundary_found=False``.
    """
    match = ATLAS_SECTION_HEADING.search(raw or "")
    if match is None:
        return clean_atlas_text(raw), "", False
    overview = clean_atlas_text(raw[: match.start()])
    detail = clean_atlas_text(raw[match.start() :])
    if not overview:
        return detail, "", False
    return overview, detail, True


def _cut(text: str, limit: int) -> str:
    """Trim to at most ``limit`` characters on a paragraph, line or sentence boundary rather
    than mid-word. Never gives back less than 60% of the allowance chasing a boundary."""
    if limit <= 0:
        return ""
    if limit >= len(text):
        return text
    head = text[:limit]
    for sep, keep in (("\n\n", 0), ("\n", 0), (". ", 1)):
        i = head.rfind(sep)
        if i >= int(limit * 0.6):
            return head[: i + keep].rstrip()
    return head.rstrip()


def allocate(needs: list[int], weights: list[float], total: int, floor: int) -> tuple[list[int], int]:
    """Split ``total`` characters across contributing sources. Returns (allocations, effective
    total), where the effective total is raised above ``total`` only if the floors demand it.

    Every source is guaranteed ``min(floor, its own size)`` first, so a source that contributes
    at or above the crosswalk's secondary threshold can never be allocated zero. The remainder
    is divided in proportion to ``weights`` (each source's overlap share), capped at what each
    source actually needs, and the spare from a satisfied source is redistributed among the
    unsatisfied until nothing moves.

    **Rank is not an input.** The old behaviour — satisfy rank 1 to its need, then hand on the
    remainder — is exactly the defect this replaces, and it is not recoverable from this
    function's arguments.
    """
    if len(needs) != len(weights):
        raise ValueError("needs and weights must be the same length")
    floors = [min(floor, need) for need in needs]
    # Floors win over the nominal total: dropping a contributor to respect a budget would be a
    # silent loss of source, which is the very thing we are fixing. Raise the total and record it.
    effective = max(total, sum(floors))
    alloc = list(floors)
    remaining = effective - sum(alloc)
    unsatisfied = {i for i in range(len(needs)) if alloc[i] < needs[i]}

    while remaining > 0 and unsatisfied:
        wsum = sum(max(weights[i], 0.0) for i in unsatisfied)
        moved = 0
        if wsum > 0:
            for i in sorted(unsatisfied):
                take = min(int(remaining * max(weights[i], 0.0) / wsum), needs[i] - alloc[i])
                alloc[i] += take
                moved += take
        if moved == 0:
            # Integer truncation (or all-zero weights) stalled the split: hand the rest to the
            # heaviest unsatisfied source. Deterministic tie-break so runs are reproducible.
            i = max(unsatisfied, key=lambda k: (weights[k], -k))
            take = min(remaining, needs[i] - alloc[i])
            alloc[i] += take
            moved = take
        remaining -= moved
        unsatisfied = {i for i in unsatisfied if alloc[i] < needs[i]}
    return alloc, effective


ATLAS_LABEL = "Labrador Nature Atlas Vol. 2"
# Standing second sentence: the sheet's quantities always come from the same deterministic place.
QUANT_SENTENCE = "Quantitative values from the CTEF ClORP ecodistrict metrics."


@dataclass
class SourceNote:
    """Split note (Build 12 item 1). ``fragment`` is the short reader-facing clause naming
    where the *description* came from; ``qa_notes`` carry the internal caveats, which are
    recorded on the record but never rendered."""

    fragment: str = ""
    qa_notes: list[str] = field(default_factory=list)
    #: Per-source budget accounting (Build 13): what each source had, what it was fed, whether
    #: it was truncated. Auditable on the record; never rendered.
    budget: list[dict] = field(default_factory=list)


def compose_source_note(fragments: list[str]) -> str:
    """The whole reader-facing ``source_note``: one sentence naming the description source(s),
    one naming the quantitative source. Nothing else belongs here (Build 12 item 1)."""
    body = "; ".join(f for f in fragments if f)
    return f"Description: {body}. {QUANT_SENTENCE}" if body else QUANT_SENTENCE


def _note(used: list[str], pending: list[str], dominant_missing: str = "") -> SourceNote:
    used_u = ", ".join(dict.fromkeys(used))
    pend_u = ", ".join(dict.fromkeys(pending))
    qa: list[str] = []
    if pending:
        qa.append(
            f"No Labrador Nature Atlas entry for NL unit(s) {pend_u}; those sections rely on "
            "the deterministic data only."
        )
    fragments: list[str] = []
    if used:
        fragments.append(f"{ATLAS_LABEL} ({used_u})")
    if dominant_missing:
        # A secondary source with no entry is a qa note; the DOMINANT source having no entry
        # leaves the sheet substantially undescribed, and the reader is entitled to know
        # (Build 13). Kept to one short clause so the note stays inside its two sentences.
        fragments.append(f"no Atlas entry for the main former unit, NL {dominant_missing}")
    if not fragments:
        if pending:
            fragments.append("no matched source text; deterministic data only")
        else:
            return SourceNote()
    return SourceNote(fragment="; ".join(fragments), qa_notes=qa)


class SourceAllocationError(RuntimeError):
    """A contributing source that has a readable file was allocated no text. That is an
    allocator defect, not a data gap, so it fails the run loudly instead of producing a sheet
    that silently omits a source (Build 13 item 4)."""


@dataclass
class _Contributor:
    label: str  # the OLD/jurisdictional NL unit name, never the new CTEF name
    document: str
    overview: str
    detail: str
    pct: float  # crosswalk overlap share of this unit's Labrador area
    boundary_found: bool
    is_fallback: bool = False

    @property
    def whole(self) -> str:
        return f"{self.overview}\n\n{self.detail}".strip() if self.detail else self.overview

    @property
    def available(self) -> int:
        """Length of the fully-joined text, so ``chars_fed`` and ``chars_available`` are measured
        on the same string and a complete source reads as exactly 100%."""
        return len(self.whole)

    def fill(self, limit: int) -> str:
        """This contributor's text up to ``limit`` characters, ecoregion overview first. Because
        every Atlas overview is smaller than the budget floor, allocating floors before anything
        else means every contributor's overview is read before any contributor's detail."""
        if limit >= self.available:
            return self.whole
        head = _cut(self.overview, limit)
        tail = _cut(self.detail, limit - len(head) - 2)  # -2 for the paragraph join
        return f"{head}\n\n{tail}".strip() if tail else head


def _contributors(
    ecoregion: str, matches: list[CrosswalkMatch]
) -> tuple[list[_Contributor], list[str], str]:
    """Resolve each crosswalk match to a readable source. Returns (contributors, pending unit
    names, the dominant unit's name if it has no source at all)."""
    override = CTEF_ATLAS_OVERRIDE.get(_key(ecoregion))
    contributors: list[_Contributor] = []
    pending: list[str] = []
    dominant_missing = ""
    seen: set[str] = set()

    for i, m in enumerate(matches):
        # Label the excerpt with the OLD/jurisdictional NL unit name (e.g. "Torngat"), never the
        # new CTEF name — the Atlas has no entry under the new name (Build 08 item 6).
        files = list(override) if (i == 0 and override) else (
            [fn] if (fn := atlas_file_for_nl_unit(m.nl_unit)) else []
        )
        resolved = False
        for fn in files:
            path = ATLAS_DIR / fn
            if fn in seen:
                resolved = True
                continue
            if not path.exists():
                continue
            seen.add(fn)
            overview, detail, found = split_atlas_sections(path.read_text(encoding="utf-8"))
            if overview or detail:
                contributors.append(
                    _Contributor(
                        label=m.nl_unit,
                        document=f"Nature Atlas Vol 2 — {m.nl_unit}",
                        overview=overview,
                        detail=detail,
                        pct=m.ctef_overlap_pct,
                        boundary_found=found,
                    )
                )
                resolved = True
        if resolved:
            continue

        # No Atlas entry -> the parks-PDF fallback, else genuinely pending.
        pdf = pdf_for_nl_unit(m.nl_unit)
        path = (PDF_DIR / pdf) if pdf else None
        if path is not None and path.exists():
            text = clean_source_text(extract_pdf_text(path))
            if text:
                contributors.append(
                    _Contributor(
                        label=f"{m.nl_unit} (parks fallback)",
                        document=f"parks atlas (fallback) — NL {m.nl_unit}",
                        overview=text,  # the PDF text has no reliable section structure
                        detail="",
                        pct=m.ctef_overlap_pct,
                        boundary_found=False,
                        is_fallback=True,
                    )
                )
                continue
        pending.append(m.nl_unit)
        if i == 0:
            dominant_missing = m.nl_unit

    # The parks fallback is a dirtier, column-scrambled source: keep it last in the prompt so the
    # Atlas text leads, while the allocator itself stays order-independent.
    contributors.sort(key=lambda c: c.is_fallback)
    return contributors, pending, dominant_missing


def sources_for_matches(
    ecoregion: str, matches: list[CrosswalkMatch]
) -> tuple[list[SourceExcerpt], SourceNote]:
    """Feed source text for the CTEF ecoregion's NL match(es), budget-allocated across every
    contributing source (Build 13). Returns (excerpts, SourceNote); the note's ``budget`` records
    what each source had available and what it actually received."""
    from config.settings import get_source_budget

    budget = get_source_budget()
    contributors, pending, dominant_missing = _contributors(ecoregion, matches)
    note = _note([c.label for c in contributors], pending, dominant_missing)
    if not contributors:
        return [], note

    allocations, effective = allocate(
        [c.available for c in contributors],
        [c.pct for c in contributors],
        budget.total_chars,
        budget.floor_chars,
    )
    if effective > budget.total_chars:
        note.qa_notes.append(
            "Source budget raised for this ecoregion so that every contributing source could "
            "meet its minimum; see source_budget on the record."
        )

    excerpts: list[SourceExcerpt] = []
    for c, limit in zip(contributors, allocations):
        text = c.fill(limit)
        if not text:
            raise SourceAllocationError(
                f"{ecoregion}: source {c.document!r} has {c.available} characters available but "
                f"was allocated {limit}. A contributing source must never be fed zero text."
            )
        excerpts.append(
            SourceExcerpt(
                text=text,
                document=c.document,
                kind="qualitative",
                overlap_pct=c.pct,
            )
        )
        truncated = len(text) < c.available
        note.budget.append(
            {
                "document": c.document,
                "overlap_pct": round(c.pct, 2),
                "chars_available": c.available,
                "chars_fed": len(text),
                "truncated": truncated,
                "overview_detected": c.boundary_found,
            }
        )
        # Digit-free qa notes on purpose: the exact counts live in `source_budget[]` on the
        # record, so no number that is not an ecological quantity is ever put in front of the
        # model (the Build 11 CERQ-bundle discipline).
        if truncated:
            note.qa_notes.append(
                f"{c.label} source text was truncated to fit the source budget; exact character "
                "counts are in source_budget on the record."
            )
        if not c.boundary_found and not c.is_fallback:
            note.qa_notes.append(
                f"{c.label} source has no ecoregion-level overview section; the head of the file "
                "was used instead."
            )
    return excerpts, note
