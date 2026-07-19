"""Qualitative source-text ingestion — Nature Atlas Vol 2, crosswalk-driven (Build 06).

The authoritative descriptions are the **Labrador Nature Atlas Vol 2** (already extracted to
``data/labrador/sources/nature_atlas/*.txt``). ``crosswalk.py`` names which NL jurisdictional
unit(s) a CTEF ecoregion overlaps; ``nature_atlas_map.json`` maps each NL unit to its Atlas
file. The parks-ecoregion PDFs are retired to a labelled fallback (used only if an NL unit has
no Atlas entry).

Cardinal rule unchanged: source text supplies **voice and qualitative facts only**; every
number in the output comes from the deterministic roll-up / crosswalk, and the validator
rejects any number that leaks from the source.
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from .crosswalk import CrosswalkMatch
from .datacontract import SourceExcerpt

DATA_ROOT = (Path(__file__).resolve().parents[2] / "data" / "labrador").resolve()
ATLAS_DIR = DATA_ROOT / "sources" / "nature_atlas"
ATLAS_MAP_PATH = DATA_ROOT / "nature_atlas_map.json"
PDF_DIR = DATA_ROOT / "sources" / "parks_ecoregions"  # fallback only

TOTAL_ATLAS_CAP = 10000  # chars of source text fed per prompt (token control)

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


def clean_source_text(raw: str, cap: int = TOTAL_ATLAS_CAP) -> str:
    """Aggressive cleaning for the column-scrambled parks-PDF fallback."""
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
    return re.sub(r"\s+", " ", " ".join(kept)).strip()[:cap]


def _note(used: list[str], pending: list[str]) -> str:
    used_u = ", ".join(dict.fromkeys(used))
    pend_u = ", ".join(dict.fromkeys(pending))
    if used and pending:
        return (
            f"Description drawn from the Labrador Nature Atlas Vol 2 ({used_u}). NL unit(s) "
            f"{pend_u} have no Atlas entry — those sections rely on the deterministic data only."
        )
    if used:
        return f"Description drawn from the Labrador Nature Atlas Vol 2 ({used_u})."
    if pending:
        return (
            f"No Labrador Nature Atlas entry for NL unit(s) {pend_u} — sections rely on the "
            "deterministic data only."
        )
    return ""


def multi_jurisdiction_note(note: str, fdata) -> str:
    """Append a 'description pending' flag when the ecoregion extends outside NL. Quebec
    source-text extraction is a separate data-prep step (item 8) — never fabricate it."""
    from .crosswalk import nonnl_ecodistrict_counts

    nonnl = nonnl_ecodistrict_counts(fdata)
    if not nonnl:
        return note
    parts = ", ".join(f"{c} in {j}" for j, c in nonnl)
    flag = (
        f"This unit extends outside Newfoundland and Labrador ({parts}); those portions' "
        "descriptions are pending (Quebec source text not yet extracted)."
    )
    return f"{note} {flag}".strip() if note else flag


def sources_for_matches(ecoregion: str, matches: list[CrosswalkMatch]) -> tuple[list[SourceExcerpt], str]:
    """Feed Atlas text for the CTEF ecoregion's NL match(es). Returns (excerpts, source_note)."""
    override = CTEF_ATLAS_OVERRIDE.get(_key(ecoregion))
    excerpts: list[SourceExcerpt] = []
    used: list[str] = []
    pending: list[str] = []
    budget = TOTAL_ATLAS_CAP
    seen: set[str] = set()

    for i, m in enumerate(matches):
        if budget <= 0:
            break
        if i == 0 and override:
            # Label the excerpt with the OLD/jurisdictional NL unit name (e.g. "Torngat"),
            # never the new CTEF name — the Atlas has no entry under the new name (item 6).
            files, label = list(override), m.nl_unit
        else:
            fn = atlas_file_for_nl_unit(m.nl_unit)
            files, label = ([fn] if fn else []), m.nl_unit

        if not files:  # no Atlas entry -> parks-PDF fallback, else pending
            pdf = pdf_for_nl_unit(m.nl_unit)
            path = (PDF_DIR / pdf) if pdf else None
            if path and path.exists():
                text = clean_source_text(extract_pdf_text(path), cap=budget)
                if text:
                    excerpts.append(
                        SourceExcerpt(text=text, document=f"parks atlas (fallback) — NL {m.nl_unit}", kind="qualitative")
                    )
                    used.append(f"{m.nl_unit} (parks fallback)")
                    budget -= len(text)
                    continue
            pending.append(m.nl_unit)
            continue

        for fn in files:
            if fn in seen or budget <= 0:
                continue
            path = ATLAS_DIR / fn
            if not path.exists():
                pending.append(label)
                continue
            seen.add(fn)
            text = clean_atlas_text(path.read_text(encoding="utf-8"))[:budget]
            if text:
                excerpts.append(
                    SourceExcerpt(text=text, document=f"Nature Atlas Vol 2 — {label}", kind="qualitative")
                )
                used.append(label)
                budget -= len(text)

    return excerpts, _note(used, pending)
