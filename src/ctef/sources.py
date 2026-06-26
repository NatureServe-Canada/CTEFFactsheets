"""Qualitative source-text ingestion (Build 04).

Loads the parks-ecoregion PDF text mapped to a new ecoregion by the **draft**
``data/labrador/old_source_map.json`` and returns it as ``SourceExcerpt``s for the
page-2 narrative.

Cardinal rule: this text is for **voice and qualitative facts only**. The PDFs describe
the OLD (1995) ecoregions and their numbers are stale for the re-composed new unit — so
every quantity in the output still comes from the deterministic roll-up, and the
number-fidelity validator rejects any number that leaks from here. Extraction is therefore
deliberately light, and numeric-heavy lines are dropped during cleaning.
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from .datacontract import SourceExcerpt

DATA_ROOT = (Path(__file__).resolve().parents[2] / "data" / "labrador").resolve()
SOURCE_MAP_PATH = DATA_ROOT / "old_source_map.json"
PDF_DIR = DATA_ROOT / "sources" / "parks_ecoregions"

_PER_SOURCE_CAP = 4000  # chars per PDF after cleaning (keeps the prompt reasonable)
_BOILER = re.compile(
    r"(?i)(www\.|https?:|@|parks and natural areas|department of environment|"
    r"government of newfoundland|all rights reserved|photo|illustration|copyright)"
)


def _norm(name: str) -> str:
    s = unicodedata.normalize("NFC", name or "")
    s = s.replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip()


@lru_cache(maxsize=1)
def _raw_map() -> dict:
    return json.loads(SOURCE_MAP_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _map_index() -> dict[str, list[dict]]:
    """Normalised ecoregion name -> list of {old, file} entries."""
    return {_norm(k): v for k, v in _raw_map().get("map", {}).items()}


def map_entries(ecoregion_name: str) -> list[dict]:
    return _map_index().get(_norm(ecoregion_name), [])


def extract_pdf_text(path: Path) -> str:
    from pypdf import PdfReader  # lazy

    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def clean_source_text(raw: str, cap: int = _PER_SOURCE_CAP) -> str:
    """Drop boilerplate and numeric/legend lines; collapse whitespace; cap length."""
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
    joined = re.sub(r"\s+", " ", " ".join(kept)).strip()
    return joined[:cap]


def load_source_excerpts(ecoregion_name: str) -> list[SourceExcerpt]:
    out: list[SourceExcerpt] = []
    for entry in map_entries(ecoregion_name):
        path = PDF_DIR / entry["file"]
        if not path.exists():
            continue
        text = clean_source_text(extract_pdf_text(path))
        if text:
            out.append(SourceExcerpt(text=text, document=entry["old"], kind="qualitative"))
    return out
