"""Qualitative source-text ingestion — crosswalk-driven (Build 05).

The authoritative NL crosswalk (``crosswalk.py``) names which NL jurisdictional unit(s) a
CTEF ecoregion overlaps. This module turns those matches into ``SourceExcerpt``s, using the
parks-ecoregion PDFs **only where a confident place-name match to an NL unit exists**.

Important gap (per the crosswalk guide + Build-05 brief): the crosswalk names NL
*jurisdictional* units, but the repo's parks PDFs are an older, different delineation. Where
an NL unit has no confident parks-PDF match (e.g. McPhayden Plateau, Eagle Plateau – Mealy
Mountains, Nipishish – Goose), its authoritative description lives in **Nature Atlas Volume
Two** (keyed to NL units), which is not in the repo yet — so we leave it empty and flag it,
never guessing.

Cardinal rule unchanged: source text is voice + qualitative facts only; every number comes
from the deterministic roll-up / crosswalk, and the validator rejects leaked source numbers.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from .crosswalk import CrosswalkMatch
from .datacontract import SourceExcerpt

DATA_ROOT = (Path(__file__).resolve().parents[2] / "data" / "labrador").resolve()
PDF_DIR = DATA_ROOT / "sources" / "parks_ecoregions"

_PER_SOURCE_CAP = 4000
_BOILER = re.compile(
    r"(?i)(www\.|https?:|@|parks and natural areas|department of environment|"
    r"government of newfoundland|all rights reserved|photo|illustration|copyright)"
)

# Confident NL jurisdictional unit -> parks-ecoregion PDF (place-name match). Keys are
# normalised (dash + case folded). NL units absent here have no parks PDF (Nature Atlas
# Vol 2 pending) and are never guessed.
NL_UNIT_TO_PDF = {
    "torngat": "publications-parks-ecoregions-lab-2-alpine-tundra.pdf",
    "kingurutik-fraser": "publications-parks-ecoregions-lab-3-high-subarctic-tundra.pdf",
    "coastal barrens": "publications-parks-ecoregions-lab-4-coastal-barrens.pdf",
    "lake melville": "publications-parks-ecoregions-lab-6-high-boreal.pdf",
    "mecatina river": "publications-parks-ecoregions-lab-8-low-subarctic.pdf",
    "paradise river": "publications-parks-ecoregions-lab-7-boreal-forest.pdf",
    "michikamau - smallwood": "publications-parks-ecoregions-lab-5-mid-subarctic.pdf",
}


def _key(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip().casefold()


def extract_pdf_text(path: Path) -> str:
    from pypdf import PdfReader  # lazy

    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def clean_source_text(raw: str, cap: int = _PER_SOURCE_CAP) -> str:
    text = (raw or "").replace("−", "-")
    kept: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if len(line) < 4 or _BOILER.search(line):
            continue
        letters = sum(c.isalpha() for c in line)
        if letters < max(4, 0.5 * len(line)):  # legends, page numbers, numeric tables
            continue
        kept.append(line)
    return re.sub(r"\s+", " ", " ".join(kept)).strip()[:cap]


def pdf_for_nl_unit(nl_unit: str) -> str | None:
    return NL_UNIT_TO_PDF.get(_key(nl_unit))


def sources_for_matches(matches: list[CrosswalkMatch]) -> tuple[list[SourceExcerpt], str]:
    """Return (excerpts, source_note). Excerpts come only from confident NL-unit→PDF
    matches; the note names which NL unit(s) were actually fed vs. left data-only
    (pending Nature Atlas Vol 2)."""
    excerpts: list[SourceExcerpt] = []
    fed: list[str] = []
    pending: list[str] = []
    for m in matches:
        pdf = pdf_for_nl_unit(m.nl_unit)
        path = (PDF_DIR / pdf) if pdf else None
        if path and path.exists():
            text = clean_source_text(extract_pdf_text(path))
            if text:
                excerpts.append(
                    SourceExcerpt(text=text, document=f"NL:{m.nl_unit} (parks atlas)", kind="qualitative")
                )
                fed.append(m.nl_unit)
                continue
        pending.append(m.nl_unit)

    if not pending:
        return excerpts, ""

    pend = ", ".join(dict.fromkeys(pending))
    atlas = "pending Nature Atlas Volume Two (keyed to NL jurisdictional units)"
    if fed:
        used = ", ".join(dict.fromkeys(fed))
        note = (
            f"Used the NL {used} parks-atlas description. NL unit(s) {pend} have no confident "
            f"parks-atlas match — those sections rely on the deterministic data only, {atlas}."
        )
    else:
        note = (
            f"No confident parks-atlas match for NL unit(s) {pend} — sections rely on the "
            f"deterministic data only, {atlas}."
        )
    return excerpts, note
