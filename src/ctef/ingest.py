"""Load real data for ONE ecoregion -> FactsheetData (Build 02).

Delegates to the deterministic roll-up. The ecoregion name is attacker-controllable
(arrives via the CLI), but it is used only to *filter* lookup rows — never to build a
filesystem path — so the relevant guard is an allowlist: the name must resolve to a real
``Ecoregion`` in Nadele's lookup, otherwise we fail loudly. The pilot manifest only scopes
the batch; the pipeline accepts any real ecoregion.
"""

from __future__ import annotations

from .crosswalk import crosswalk_matches, ecodistrict_origins
from .datacontract import FactsheetData
from .quebec import cerq_bundle, jurisdiction_fragments
from .references import references_for
from .rollup import resolve_name, rollup_ecoregion
from .sources import compose_source_note, sources_for_matches
from .species import indval_for_ecoregion


def load_factsheet_data(ecoregion: str) -> FactsheetData:
    if not isinstance(ecoregion, str) or not ecoregion.strip():
        raise ValueError("ecoregion must be a non-empty name string")
    if resolve_name(ecoregion) is None:
        raise ValueError(
            f"Unknown ecoregion {ecoregion!r}: not present in the ClORP ecodistrict lookup. "
            f"See data/labrador/labrador_ecoregions.txt for the pilot batch."
        )
    fdata = rollup_ecoregion(ecoregion)
    # Authoritative NL crosswalk: which NL unit(s) this CTEF ecoregion overlaps, and how
    # much (authoritative percentages). Drives which source description(s) to feed.
    fdata.crosswalk_matches = crosswalk_matches(fdata.ecoregion_name)
    # Per-ecodistrict former-NL origin (dominant match) for the deterministic change section.
    fdata.ecodistrict_origins = ecodistrict_origins(fdata.ecoregion_name)
    # Build 12 item 1: `source_note` is assembled from short reader-facing fragments only; every
    # caveat behind them goes to `qa_notes`, which are recorded and fed to the model but never
    # rendered on the sheet.
    excerpts, note = sources_for_matches(fdata.ecoregion_name, fdata.crosswalk_matches)
    fdata.excerpts = excerpts
    fragments = [note.fragment]
    fdata.qa_notes.extend(note.qa_notes)
    # How much of each source was actually read (Build 13) — auditable, never rendered.
    fdata.source_budget = note.budget
    # Quebec CERQ (Build 11): decode the QC component's abiotic attributes and feed the compact
    # bundle as a source excerpt, alongside the NL Atlas text (the multi-jurisdiction hierarchy).
    cerq = cerq_bundle(fdata.ecoregion_name)
    if cerq.excerpt is not None:
        fdata.excerpts.append(cerq.excerpt)
    juris_fragments, juris_qa = jurisdiction_fragments(fdata, cerq)
    fragments.extend(juris_fragments)
    fdata.qa_notes.extend(juris_qa)
    # Tree-species IndVal (General boreal group) as an area-weighted continuous metric (Build 10).
    iv = indval_for_ecoregion(fdata.ecodistrict_ids)
    fdata.species_indval = iv.groups
    if iv.general is not None:
        fdata.continuous.append(iv.general)
    fdata.qa_notes.extend(iv.qa_notes)
    fdata.source_note = compose_source_note(fragments)
    # APA references for the datasets this sheet actually used (Build 12 item 5).
    fdata.references, ref_qa = references_for(fdata)
    fdata.qa_notes.extend(ref_qa)
    return fdata
