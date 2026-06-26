"""Load real data for ONE ecoregion -> FactsheetData (Build 02).

Delegates to the deterministic roll-up. The ecoregion name is attacker-controllable
(arrives via the CLI), but it is used only to *filter* lookup rows — never to build a
filesystem path — so the relevant guard is an allowlist: the name must resolve to a real
``Ecoregion`` in Nadele's lookup, otherwise we fail loudly. The pilot manifest only scopes
the batch; the pipeline accepts any real ecoregion.
"""

from __future__ import annotations

from .datacontract import FactsheetData
from .rollup import resolve_name, rollup_ecoregion
from .sources import load_source_excerpts


def load_factsheet_data(ecoregion: str) -> FactsheetData:
    if not isinstance(ecoregion, str) or not ecoregion.strip():
        raise ValueError("ecoregion must be a non-empty name string")
    if resolve_name(ecoregion) is None:
        raise ValueError(
            f"Unknown ecoregion {ecoregion!r}: not present in the ClORP ecodistrict lookup. "
            f"See data/labrador/labrador_ecoregions.txt for the pilot batch."
        )
    fdata = rollup_ecoregion(ecoregion)
    # Attach qualitative source text (voice + facts only; never numbers) for the page-2
    # narrative. Empty when the draft source map has no confident match.
    fdata.excerpts = load_source_excerpts(fdata.ecoregion_name)
    return fdata
