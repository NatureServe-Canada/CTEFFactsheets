"""Load source docs + authoritative tables for ONE ecoregion -> FactsheetData.

Phase 1 reads the hand-built placeholder JSON. The function is written so that
swapping in Nadele's real per-ecoregion files later requires no change here.

Security: ``ecoregion_id`` is attacker-controllable (it reaches us via the CLI),
so it is validated against a strict allowlist and every resolved path is confirmed
to stay inside the ``data/`` tree — no path traversal.
"""

from __future__ import annotations

import re
from pathlib import Path

from .datacontract import FactsheetData, from_json

DATA_ROOT = (Path(__file__).resolve().parents[2] / "data").resolve()
_REGION = "labrador"  # Phase 1 scope
_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def load_factsheet_data(ecoregion_id: str) -> FactsheetData:
    if not _ID_RE.match(ecoregion_id or ""):
        raise ValueError(
            f"Invalid ecoregion_id {ecoregion_id!r}: only letters, digits, '_' and '-' allowed."
        )

    region_dir = (DATA_ROOT / _REGION).resolve()
    if not region_dir.is_relative_to(DATA_ROOT):
        raise ValueError("Resolved region directory escapes the data root.")

    # Prefer a per-ecoregion file; fall back to the shared placeholder.
    candidate = (region_dir / f"{ecoregion_id}.json").resolve()
    if not candidate.is_relative_to(region_dir):
        raise ValueError("Resolved data file escapes the region directory.")

    path = candidate if candidate.exists() else (region_dir / "sample_factsheet_data.json")
    if not path.exists():
        raise FileNotFoundError(
            f"No factsheet data found for {ecoregion_id!r} (looked for {candidate} "
            f"and the placeholder sample)."
        )

    return from_json(path.read_text(encoding="utf-8"))
