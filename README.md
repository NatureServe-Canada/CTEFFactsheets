# CTEF Factsheet Pilot — Phase 1

A runnable, provider-agnostic Python pipeline that generates the **text** of a
two-page ecoregion factsheet for **Labrador** (Yukon later). Text generation only
— no rendering, UI, or RAG. Built to `CTEF_Phase1_ClaudeCode_Build_Brief.md`.

The architecture enforces five rules, which are also the security posture:

1. **The LLM never owns numbers** — every quantity comes from Nadele's
   authoritative tables, injected as fenced data and reproduced verbatim.
2. **Source text is style + qualitative facts only** — never numbers, never citations.
3. **One master prompt** for the whole country, branching on scenario.
4. **Provider-swappable** by config, not code (OpenAI ⇄ Anthropic; Azure/Foundry later).
5. **Auditable** — a validation step proves every output number traces to the table.

## Install

Requires Python 3.11+ (verified on 3.13). From the project root:

```bash
py -m venv .venv
# Windows PowerShell:  .venv\Scripts\Activate.ps1
# Git Bash / Linux:    source .venv/bin/activate
pip install -r requirements.txt
pip install -e .          # makes `python -m ctef.pipeline` work (src layout)
```

> **Pinning:** `requirements.txt` carries lower bounds. After the first install,
> freeze exact versions for a reproducible, audited dependency set:
> `pip freeze > requirements.lock`.

## Run

The pipeline now runs on **Nadele's real ecodistrict tables**, rolled up
deterministically to the requested ecoregion (by name). The default provider is `mock`
— it runs the whole pipeline **offline, with no API key**, producing deterministic slot
text built only from the rolled-up numbers (used for CI and smoke tests).

```bash
# offline (mock)
python -m ctef.pipeline --ecoregion "Alpine Arctic Torngat Mountains"

# live, low-cost
PROVIDER=gemini python -m ctef.pipeline --ecoregion "Alpine Arctic Torngat Mountains"

# discover names; run the whole pilot batch; emit an HTML dev preview alongside the JSON
python -m ctef.pipeline --list                 # the 11 pilot manifest names
python -m ctef.pipeline --list --all           # every ecoregion in the lookup
python -m ctef.pipeline --batch                # run all 11 (PASS/FAIL summary; continues on error)
python -m ctef.pipeline --ecoregion "Lake Melville" --preview   # also writes outputs/<slug>.html
```

> The `--preview` HTML (`src/ctef/preview.py`) is a self-contained dev preview — **not** the
> production WeasyPrint template (deferred). It tags each block by lane (prose = LLM, numeric
> panels = deterministic) so you can see at a glance that numbers stay in the panels.

Writes a validated, auditable record to `outputs/<slug>.json` with the three slots, the
validation result, roll-up provenance (per-metric source CSVs), `qa_notes`, and the
generating provider/model. Exit codes: `0` pass, `1` validation flagged for human review,
`2` bad input (e.g. unknown ecoregion), `3` provider/transient error (set `CTEF_DEBUG=1`
for a traceback). The pilot batch is listed in `data/labrador/labrador_ecoregions.txt`;
any ecoregion present in the lookup is accepted.

## Swapping providers (one `.env` change, no code change)

```bash
cp .env.example .env        # then edit .env
```

```ini
PROVIDER=gemini             # mock | anthropic | openai | gemini
# MODEL=                    # blank uses the default per provider
GEMINI_API_KEY=...
```

Defaults: `anthropic` → `claude-opus-4-8`, `openai` → `gpt-4o-mini`, `gemini` →
`gemini-2.5-flash-lite` (lowest-cost tier — good for live testing). Switch
`PROVIDER` between `mock`, `anthropic`, `openai`, and `gemini` and re-run —
nothing else changes. **Never commit `.env`**; only `.env.example` (placeholders)
is tracked.

> Provider SDKs: official `anthropic`, `openai`, and Google `google-genai`
> (the current unified Gen AI SDK; the legacy `google-generativeai` is not used).

## The roll-up (deterministic; the LLM never owns numbers)

`src/ctef/rollup.py` turns Nadele's per-ecodistrict ClORP metric tables into a
per-ecoregion `FactsheetData`, following the rules in
`data/labrador/tables/README_ClORP_ecodistrict_metrics_20260622.md` §6 exactly:

- **Continuous** (MAT, MAP, …) → area-weighted mean (weight `area_from_cells_m2`) plus a
  `min…max` range across districts. Medians / percentiles are never aggregated.
- **Categorical** (land cover, …) → sum class areas, then divide by Σ`data_area_m2` (never
  average `_prop`); classes decoded via the `*_class_columns.csv` legends.
- **Total area** = Σ `Shape_Area` / 1e6 km². QA gaps (missing/sliver/no-coverage zones) are
  surfaced in `qa_notes`, never silently zeroed.

`src/ctef/datacontract.py` defines `FactsheetData` with `continuous: list[ContinuousMetric]`
and `categorical: list[CategoricalMetric]`. The verified regression case
("Alpine Arctic Torngat Mountains") is asserted in `tests/test_rollup.py`. The legacy
`sample_factsheet_data.json` is retained only as a historical artifact.

## Data (not committed)

The ~14 MB metric tables under `data/labrador/tables/ecodistrict_metrics/` are git-ignored
and pulled from the Teams `CTEF info` package (see `data/labrador/DATA_INVENTORY.md`). The
lookup, manifest, and `reference/` CSVs are committed. `tests/test_rollup.py` skips cleanly
when the metric tables are absent.

## Output slots — the template's nine text blocks

A single provider call returns one JSON object; number-fidelity validation runs on **every**
slot. Page 1: `identity`, `distinguishing`, `chips` (qualitative tags). Page 2:
`physical_setting`, `soils_parent_materials_permafrost`, `climate_hydrology`,
`vegetation_landcover`, `highlights` (list). Plus `change_since_1995` — **qualitative for
now**: the authoritative new↔old crosswalk and 1995 values are not yet delivered, so the slot
states the comparison is pending (no fabricated change figures), wired so the quantitative
narrative drops in unchanged later. (The deterministic "AT A GLANCE" box, climate/land-cover
tables, etc. are produced outside the LLM lane — out of scope here.)

### Source-text ingestion (Build 04)

The page-2 narrative is written in the readable voice of the parks-ecoregion source documents
(`data/labrador/sources/parks_ecoregions/*.pdf`, `pypdf`-extracted), mapped per new ecoregion
by the **draft** `data/labrador/old_source_map.json` (for Nadele/JP to verify). **Cardinal
rule, enforced:** those PDFs describe the *former* (1995) ecoregions, so their numbers are
stale — qualitative facts and voice come from the source, but **every number comes only from
the deterministic roll-up**, and the validator flags any number that leaks from a source PDF.
Where the draft map has no confident match, the source list is empty and page-2 degrades to
data-only — never guessed. (Verified anchor: *Alpine Arctic Torngat Mountains* draws on both
lab-1 and lab-2.)

The master prompt (`prompts/master_prompt.md`) is country-wide.

## Number-fidelity validation (precision-aware)

`src/ctef/validate.py` extracts every numeric token from each slot and asserts it traces
to a rolled-up authoritative value — every continuous `mean`/`min`/`max`, every categorical
proportion (as fraction and ×100 percentage), the total area, and the ecodistrict count.
Because real values are long floats that a model faithfully rounds, matching is
**precision-aware**: a token passes iff some authoritative value, rounded to the token's own
decimal precision, equals it (so `-6.07`/`-6.1`/`-6` all match `-6.0716`, and `32%` matches
`31.99…`). Fabricated numbers match nothing at any precision and are flagged. Structural
calendar references (`1995`, the documented `1995/96` framework) are allowed. Any flag fails
the run; the pipeline regenerates once, then surfaces the result for human review.

## Security notes

- **Secrets** load only from the environment / `.env` (git-ignored) via
  `config/settings.py`; never hard-coded, logged, or written to `outputs/`. The key
  is redacted in `Settings.__repr__`.
- **Prompt injection** — source excerpts are untrusted; `prompt.py` strips
  fence-closing and instruction-like tokens before injecting them, and the
  number-fidelity validator is the hard backstop: even a successful injection cannot
  put a fabricated quantity into the output.
- **Input validation** — the `--ecoregion` name is allowlisted against the real `Ecoregion`
  values in Nadele's lookup (unknown names fail loudly). It is used only to filter rows,
  never to build a filesystem path, so there is no path-traversal surface.
- **Supply chain** — a short, pinned dependency set (official `anthropic`, `openai`, and
  Google `google-genai` SDKs + `pypdf` + `python-dotenv`); no broad multi-provider shim.
- **Untrusted source text** — parks-PDF text is sanitised (fence/instruction tokens stripped)
  before injection, carries a "former ecoregion" caveat, and the number-fidelity validator is
  the hard backstop against stale numbers leaking from it.

## Tests

```bash
pytest -q
```

Covers the data-contract round-trip, number fidelity **including the
catch-a-wrong-number case**, formatting-variant tolerance, prompt-injection
sanitisation, JSON parsing, and a mock end-to-end run.

## Phase 2 path — Microsoft Foundry, Canadian region (recommendation, not a dependency)

This code is written to lift to **Microsoft Foundry** in a **Canadian region**
(Canada Central / East) as a *config swap, not a rewrite*:

- `providers.py` already fronts everything behind one `generate()` call; a
  `foundry`/`azure` target is one more branch with the same signature. Foundry now
  serves both OpenAI **and** Claude first-party.
- `config/settings.py` reads secrets from the environment today and from **Azure Key
  Vault** later via the same code path (placeholders `AZURE_OPENAI_ENDPOINT`,
  `AZURE_REGION` already exist in `.env.example`); `base_url`/`region` are wired
  through.
- No machine-specific paths or local-only dependencies — it runs unchanged in an
  Azure Function.
- A Canadian region keeps data **in-country** and adds **Entra ID** (identity) and
  **Microsoft Purview** (governance).
