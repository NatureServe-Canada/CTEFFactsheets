# Architecture

Read this second, after the README. It explains how the system is put together and, more
usefully, why each part is shaped the way it is.

## Vocabulary

Terms used throughout, defined once:

- **Ecoregion**, **ecodistrict**, **ecozone**: nested units of ecological land classification.
  An ecozone contains ecoregions; an ecoregion contains ecodistricts. All measured data arrives
  at the ecodistrict grain and is aggregated upward.
- **ClORP**: the grouping used for the environmental evidence compiled for this project.
  Climate, Organisms (land cover), Relief (terrain), Parent material (surficial and bedrock
  geology, permafrost). The metric tables are named after it.
- **LINKID**: the reporting key that identifies one ecodistrict polygon. Every metric table is
  keyed by it.
- **Crosswalk**: a table of spatial overlaps between the new ecological units and a previous
  delineation, giving the area shared between each pair. It is how the system can say what a
  new unit is composed of without guessing.
- **CERQ** (Cadre ecologique de reference du Quebec): Quebec's own ecological classification.
  It describes territory as coded abiotic attributes rather than as prose, so the codes must be
  decoded against lookup tables before they mean anything.
- **IndVal**: an indicator value, a published statistic measuring how strongly a species group
  characterises a set of sites. It combines how exclusive the species are to those sites with
  how consistently they occur there. It is a relative index, not a percentage.
- **Slot**: one of the nine text blocks of the factsheet template that the language model fills.

## The two-lane model

The system has two lanes, and the boundary between them is the whole design.

**The deterministic lane owns every quantity.** It reads the metric tables, aggregates them,
computes crosswalk shares, and produces a data structure in which every number is traceable to
a source file. It also writes the "change since the former delineation" paragraph, which is
assembled from crosswalk arithmetic rather than generated.

**The language-model lane owns only prose.** It receives the computed numbers as fenced data
and is instructed to reproduce them verbatim. It never calculates, never converts, never
rounds, and never derives.

**A validator then enforces the boundary.** Every number appearing in generated text must match
some authoritative value from the record, or the record is flagged for human review.

The reason for this shape is the failure mode that matters. This is an auditable government
deliverable. A sentence that is merely awkward is a nuisance; a sentence that states a
plausible, well-formed, entirely fabricated number is a serious defect that a reviewer may not
catch, because it looks exactly like a correct one. Every structural decision in this system
trades some fluency for the guarantee that this cannot happen silently.

## Pipeline stages

```
  ecoregion name
        |
        v
  [ resolve ]        rollup.resolve_name        name must exist in the lookup, else fail loudly
        |
        v
  [ roll up ]        rollup.rollup_ecoregion    ecodistrict metrics -> one FactsheetData
        |                                       area-weighted means, summed class areas
        v
  [ crosswalk ]      crosswalk.py               overlap with the former delineation;
        |                                       per-ecodistrict origin; change paragraph
        v
  [ sources ]        sources.py                 pick contributing descriptive sources,
        |                                       allocate a character budget across them
        v
  [ jurisdiction ]   quebec.py                  decode CERQ attributes for a Quebec component
        |
        v
  [ species ]        species.py                 tree-species indicator, area-weighted
        |
        v
  [ prompt ]         prompt.py                  stable system prefix + per-unit data fences
        |
        v
  [ generate ]       providers.py, generate.py  one provider call, structured JSON out,
        |                                       parsed and sanitised
        v
  [ validate ]       validate.py                every number traceable, or flag for review
        |
        v
  [ references ]     references.py              APA list of what this sheet actually used
        |
        v
  [ record ]         pipeline.py                outputs/<ecoregion>.json
        |
        v
  [ preview ]        preview.py                 outputs/<ecoregion>.html
```

Orchestration lives in `pipeline.py`. `ingest.py` composes the stages between "resolve" and
"species" into a single `load_factsheet_data(name)` call.

## Module reference

### `config/settings.py`

Responsibility: turn environment variables into validated settings, and keep secrets out of
everything else.

- `get_settings()` returns the provider, model, API key, base URL and region. The key is held
  in a dataclass whose `__repr__` redacts it, so it cannot reach a log through casual printing.
  Raises `RuntimeError` when a provider is selected without its key, or when the provider name
  is unknown.
- `get_source_budget()` returns the per-prompt character budget for descriptive source text and
  the per-source minimum. Both are environment-overridable and validated as positive integers,
  with the floor required to be no larger than the total.

Invariant: secrets are read only from the environment or a local `.env`, never from source, and
never appear in a record, a log line or an output file.

### `src/ctef/datacontract.py`

Responsibility: define the shapes everything else passes around.

`FactsheetData` is the single structure the whole pipeline builds up and consumes.
`ContinuousMetric` carries an area-weighted mean with a range; `CategoricalMetric` carries a
class composition; `SourceExcerpt` carries qualitative text with the share of the unit it
accounts for. `to_dict` and `from_dict` serialise tolerantly: unknown keys are ignored and new
fields default to empty, so an older record still loads.

Invariant: numbers are stored at full precision. Rounding happens only at the prompt boundary
and in the validator, which compares precision-aware, so faithful rounding by the model is
accepted while fabrication is not.

### `src/ctef/rollup.py`

Responsibility: the only producer of quantities. See "Aggregation rules" below.

Key functions: `rollup_ecoregion(name)` builds a `FactsheetData`; `resolve_name` maps a
user-supplied name to a canonical one; `owning_jurisdiction` returns the jurisdiction holding
the largest area share; `area_weights` exposes the per-ecodistrict weighting so other modules
aggregate the same way; `load_manifest` reads the pilot list.

Invariant: every metric records the CSV it came from.

### `src/ctef/crosswalk.py`

Responsibility: relate each new unit to the previous delineation, and write the change
paragraph deterministically.

`crosswalk_matches` returns ranked overlaps (the dominant former unit plus any secondary at or
above a ten percent share). `ecodistrict_origins` gives the dominant former unit per
ecodistrict. `change_section` assembles the paragraph.

Invariant, and a subtle one: the crosswalk's denominator is the unit's area **within the
jurisdiction whose crosswalk it is**. For a cross-border unit that is not the whole unit, so
the paragraph says "of its Labrador area", never "of its total area". Every percentage names
its denominator in words for exactly this reason.

### `src/ctef/sources.py`

Responsibility: choose the descriptive sources for a unit and decide how much of each is read.

The budget is **allocated**, not spent first come first served. Each contributing source is
guaranteed a floor; the remainder is divided in proportion to each source's overlap share,
capped at what each source needs, with unused allocation redistributed. Rank is not an input to
`allocate`. Each source's own text is filled overview first, then per-ecodistrict detail;
because every overview is smaller than the floor, this guarantees that every source's overview
is read before any source's detail.

Raises `SourceAllocationError` when a source with a readable file is allocated nothing, which
would be an allocator defect. A source with no file at all is a data gap, not a defect, and is
recorded as a note instead.

### `src/ctef/quebec.py`

Responsibility: turn Quebec's coded ecological attributes into evidence a model can write from,
and state what a unit corresponds to in Quebec's own framework.

`cerq_bundle` decodes landform, morphology, deposit and geology codes against the domain tables
and weights them by intersected area. `cerq_correspondence` counts the distinct Quebec
ecological districts a unit takes in and names their natural province.

Invariant: the decoded bundle is deliberately **digit-free**. The decode introduces no
quantities, so nothing new reaches the validator and the model cannot echo a count as if it
were a measurement.

### `src/ctef/species.py`

Responsibility: roll the tree-species indicator up to the ecoregion, and refuse to report what
cannot be trusted.

Joins the indicator table to ecodistricts on the shared numeric part of their two different
key formats. Reports one species group; the others are computed into the record but withheld,
because two of them carry values that are ecologically impossible for the pilot region and are
flagged as a suspect source column rather than published.

Invariant: if any ecodistrict in a unit has no matching indicator row, the metric is omitted
and flagged rather than computed over a partial set.

### `src/ctef/prompt.py`

Responsibility: assemble the prompt, and sanitise anything untrusted that goes into it.

The stable instructions (rules, fence descriptions, output spec, formatting) sit in the system
message so the prefix is identical across a batch and can be cached by the provider. Only the
per-unit data fences vary, in the user turn, last.

Invariant: source text is untrusted input. Fence-like tokens and instruction lines inside it are
neutralised before it is embedded, so a document cannot inject instructions into the prompt.

### `src/ctef/providers.py`

Responsibility: the single seam through which all model access passes.

One function, `generate(messages, provider, model, response_schema)`, returns a string.
Providers that support strict structured output receive a JSON schema; the others fall back to
tolerant parsing. A stub provider implements the same signature offline.

### `src/ctef/generate.py`

Responsibility: call the provider, parse the returned slots, and normalise the text.

Sanitising is not cosmetic. The hyphen and dash family, typographic quotes, ellipses and
non-breaking spaces are normalised to ASCII because they behave badly when a sheet is pasted
into a word processor. `non_ascii_offenders` implements an allowlist: any character that is
neither ASCII nor explicitly permitted is reported, so admitting a new one is a decision rather
than an oversight.

### `src/ctef/validate.py`

Responsibility: prove that every number in generated text is traceable. See "Validation" below.

### `src/ctef/references.py`

Responsibility: build the APA reference list for the datasets a sheet actually used.

Every entry was read out of the documentation shipped with its dataset, and each records where
in `stated_in`. A dataset that ships no citation drops to a name-only fallback, is marked
unverified, and emits a note. Nothing is reconstructed to fill a gap. Selection is usage-driven:
a sheet that drew on no Quebec data cites no Quebec source.

### `src/ctef/preview.py`

Responsibility: render a record as a self-contained HTML page for review.

This is a development preview, not the production template. It tags each block by lane so a
reviewer can see at a glance which text came from which lane.

Invariant: internal audit fields never render. Notes about truncation, suppressed variables,
coverage gaps and suspect source columns exist on the record and are shown to the model as
constraints, but must not appear on a sheet.

### `src/ctef/pipeline.py`

Responsibility: orchestrate one run and write the record.

Handles the command line, the batch loop, region filtering, and the retry policy (on a
validation failure, regenerate once, then surface the result rather than retry indefinitely).
Prints the provider banner.

## The data contract

**In:** `FactsheetData`, built by `ingest.load_factsheet_data(name)`. It carries the identity of
the unit, its continuous and categorical metrics, its constituent ecodistricts and their
jurisdictions, its crosswalk matches and per-ecodistrict origins, its source excerpts, its
qa notes, its references and its source-budget accounting.

**Out:** a JSON record per ecoregion. The reader-facing parts are `slots` (the nine text
blocks), `source_note`, `references` and the deterministic panels drawn from `continuous` and
`categorical`. The internal parts are `qa_notes`, `source_budget`, `label_quality` on each
categorical variable, and `validation`. `docs/OPERATIONS.md` lists which is which.

## Aggregation rules, and why

- **Continuous variables: area-weighted mean, weighted by the area the raster actually
  covered.** Weighting by polygon area would treat a district where the raster had no data as
  if it had contributed. Weighting by cell-derived area lets such a district self-exclude.
- **Ranges are min-of-minima and max-of-maxima**, which is exact.
- **Medians and percentiles are never averaged.** The mean of two medians is not the median of
  the union. A higher-level median can only come from re-running the source raster over the
  larger polygon, so the system does not offer one.
- **Categorical variables: sum the class areas, then divide by the summed mapped area.**
  Averaging per-district proportions would weight a tiny district the same as a huge one.
- **Coverage is tracked separately from value.** A variable can be present but mapped over only
  part of a unit; that is recorded, and absence of mapping is never reported as a measured zero.

## Validation

`allowed_numbers(data)` derives the set of quantities the text may contain: every continuous
mean, minimum and maximum; every categorical proportion, as both a fraction and a percentage;
the total area; the ecodistrict count; crosswalk overlap shares; jurisdiction shares;
per-ecodistrict origin shares; ecodistrict counts per jurisdiction; the Quebec correspondence
count where one exists; and any digit the system itself injected through a variable name or a
class label.

Matching is **precision-aware**. A model that faithfully rounds a stored value to fewer decimals
is correct, so a token passes if some authoritative value, rounded to the token's own precision,
equals it. A fabricated number matches no authoritative value at any precision, so it fails.

On failure the pipeline regenerates once, then writes the record with the flagged tokens
recorded and returns a non-zero exit code. It does not retry indefinitely and it does not
silently drop the offending sentence.

## Provenance

Each of the nine slots carries a basis: `data` when the section mainly restates a measured
value, `document` when it draws a qualitative fact from a fed source, `inference` when it is a
qualitative conclusion supported by neither. The preview renders this as a tag, and shows which
document family a `document` section drew on.

It is section-level, not sentence-level, for two reasons. A sentence-level claim would be a
claim about the model's introspection, which is not reliable enough to publish. And the useful
question for a reviewer is "which sections rest on a source I should check", which section-level
granularity answers.

## Extension points

- **A new jurisdiction.** Add its crosswalk under `data/<jurisdiction>/`, add a module that
  turns its native description format into `SourceExcerpt` objects (`quebec.py` is the worked
  example), and register its source in `references.py`. The roll-up and validator need no
  changes, because they key on the ecodistrict lookup rather than on jurisdiction.
- **A new provider.** Add a branch in `providers.generate` returning a string. If it supports
  strict structured output, pass the schema; otherwise the tolerant parser handles it. Nothing
  else in the system knows which provider ran.
- **A new ecolevel.** Aggregate from the ecodistrict grain, not from ecoregion means, or the
  weighting compounds incorrectly. `rollup.py` already takes a list of LINKIDs; the work is
  supplying the right list and deciding what the crosswalk means one level up.
