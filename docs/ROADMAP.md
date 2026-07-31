# Roadmap

What is not built, roughly in priority order. Each item says what already exists that it builds
on, what is missing, and a concrete first step.

The pilot produces the **text** of ecoregion factsheets for one region. Everything below is
outside that boundary.

## 1. Per-ecodistrict quantitative summary table

A factsheet currently reports one area-weighted value per variable for the whole ecoregion. That
hides within-region variability, which is often the interesting part: a unit whose mean annual
temperature is the average of a mild coast and a cold plateau is not described by its mean.

- **Exists:** every metric is already read at the ecodistrict grain and discarded after
  aggregation. The record already carries the constituent ecodistricts with names, keys,
  jurisdictions and areas.
- **Missing:** retention of the per-ecodistrict values, a decision about which variables are
  worth tabulating (all of them would be unreadable), and a table layout for the second page.
- **First step:** have the roll-up keep the per-district values it already reads for a small
  chosen set of variables, and add them to the record. Rendering can follow separately.
- **Watch:** this adds a table of numbers to a sheet that is already number-dense, and every one
  of them must pass validation if any prose refers to it.

## 2. Spatial figures

A factsheet about a place should show where the place is. There is currently no map of any kind.

- **Needed:** a locator map showing the unit within the country, and a detail map showing its
  ecodistricts.
- **Exists:** the constituent ecodistricts and their areas are on the record. The jurisdiction
  split is computed.
- **Missing:** polygon geometry. The pipeline reads attribute tables, not spatial data, so no
  geometry is currently loaded at all.
- **First step:** decide the source of truth for geometry and whether it ships with the
  repository or is fetched. Then generate figures **deterministically** from that geometry, as
  image files referenced by the record. A map must never be produced by the language-model lane.
- **Watch:** map projection and simplification are presentation decisions with correctness
  consequences; they belong in the deterministic lane and should be reviewed as data, not as
  styling.

## 3. Higher ecolevels

Factsheets for ecoprovinces and ecozones, the levels above ecoregion.

- **Exists:** the roll-up already takes a list of ecodistrict keys, so it is not specific to
  ecoregions. The lookup carries the full hierarchy.
- **Missing:** manifests per level, and a decision about what the crosswalk section means one
  level up.
- **First step:** aggregate from the **ecodistrict** grain, never from ecoregion means.
  Averaging ecoregion means would weight a small ecoregion equally with a large one and compound
  the weighting error at every level. The roll-up already takes the right input for this; the
  work is supplying the full district list for the higher unit.
- **Watch:** the change paragraph does not generalise upward unchanged. At ecozone level a
  composition sentence naming every contributing former unit would be unreadable, so that
  wording needs rethinking rather than reusing.

## 4. National rollout

Extending beyond the pilot region to all jurisdictions and ecoregions.

- **Exists:** the roll-up, validator, prompt assembly and record format are jurisdiction-neutral.
  They key on the ecodistrict lookup, not on a region. A second jurisdiction has already been
  integrated end to end, which is the proof that the seams are in the right places.
- **Missing, per jurisdiction:** a crosswalk to that jurisdiction's previous delineation; a
  description source and a module that turns its native format into source excerpts; a
  registered citation; and a decision about which language its proper names are kept in.
- **First step:** pick one further jurisdiction and work it end to end before generalising. The
  Quebec integration is the template: a decode module, a source-note fragment, a correspondence
  sentence, and a citation entry.
- **Watch:** the source budget is tuned to the pilot's file sizes. Larger source files change
  the allocation arithmetic, which is why the budget is configurable.

## 5. Comparative provider evaluation

Only one provider has been used in anger. The seam supports others, but nothing has measured
whether the choice matters.

- **Exists:** a single provider seam with one signature, and a stub provider. Provider and model
  are recorded on every record, so outputs are attributable.
- **Missing:** a comparison harness and a definition of "better" that is not just a personal
  impression.
- **First step:** generate the same set through two providers into separate directories, then
  compare on measurable properties first: validation pass rate, figure counts in the sections
  that should carry none, classification-mixing, non-ASCII survivors, prose length. Those are
  already computable. Reserve human reading for the qualities the measurements cannot reach.
- **Watch:** run-to-run variance within one provider is real and was measured during development.
  A single sample per sheet cannot distinguish a provider difference from noise.

## 6. Expert review workflow

Nothing in the system records that a human read a sheet and agreed with it.

- **Exists:** per-section provenance, a validation result, and an internal notes field. The
  record is already the natural place to attach a judgement.
- **Missing:** a review state on the record, an identity for the reviewer, a timestamp, and a
  way to express "approved except for this section".
- **First step:** add a review block to the record with per-section sign-off, and treat it as
  append-only: a regeneration must invalidate a prior sign-off rather than silently inherit it.
  That is the property that makes the sign-off mean anything.
- **Watch:** sign-off has to bind to a specific generated version, or it will be inherited by
  text the reviewer never saw.

## 7. Production rendering

The current HTML is a development preview, not the deliverable.

- **Exists:** a self-contained HTML renderer that lays out every block in the right order, tags
  each by lane, and is a working reference for what belongs on a page.
- **Missing:** the production two-page template, typography, the print pipeline, and the figures
  from item 2.
- **First step:** treat the preview as a specification of content and ordering, and rebuild it
  against the real template rather than extending the preview toward production.
- **Watch, and this is the important one:** the record separates reader-facing fields from
  internal audit fields, and several internal notes are candid about data problems in a way that
  is right for a maintainer and wrong for a published sheet. A production renderer must carry
  that distinction forward. `docs/OPERATIONS.md` lists which fields are which.
