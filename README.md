<<<<<<< HEAD
# CTEF Factsheet Pipeline

This system generates the prose of standardised two-page ecoregion factsheets from
authoritative ecological data. A deterministic lane computes every quantity from source
tables; a language model writes only the narrative around those quantities; a validation step
then proves that every number in the finished text traces back to the data. The output is a
JSON record per ecoregion plus an HTML preview, not a finished PDF.

An **ecoregion** is a mapped unit of ecological land classification. Ecoregions are built from
smaller units called **ecodistricts** and roll up into larger ones called ecoprovinces and
ecozones. All source data here is measured per ecodistrict and aggregated upward.

## Status

Pilot phase: complete for what it covers, and no further.

- Covers one pilot region (Labrador, plus the cross-border units adjacent to it), at the
  ecoregion level only. Thirteen ecoregions, of which eleven are the Labrador deliverable.
- **Text generation only.** There is no page rendering, no mapping, no user interface and no
  national rollout. See `docs/ROADMAP.md` for what is missing and where to start.
- Quantitative inputs are **drafts pending final delivery**. No number in the current output
  set should be treated as final.

## Quick start

Requires Python 3.11 or later (developed and verified on 3.13).

```bash
py -m venv .venv
```

Activate it (`.venv\Scripts\Activate.ps1` on Windows PowerShell, `source .venv/bin/activate`
otherwise), then install:

```bash
pip install -r requirements.txt
```

```bash
pip install -e .
```

The editable install is what makes `python -m ctef.pipeline` resolve, because the package uses
a `src/` layout.

Run offline, with no API key and no cost. This exercises the whole pipeline with a stub
provider that returns placeholder prose built from the rolled-up numbers:

```bash
python -m ctef.pipeline --batch --preview
```

Run for real, against a configured provider:

```bash
./run_openai_labrador.ps1
```

Output lands in `outputs/`: one `<ecoregion>.json` record and one `<ecoregion>.html` preview
per ecoregion. The directory is git-ignored.

> **Check which provider actually ran.** The provider defaults to the offline stub, so a batch
> launched without configuration produces a full set of placeholder sheets that look completely
> normal in the summary line. Every batch prints a `[provider]` banner as its first line, and
> every record carries `provenance.model`. Confirm one of them before believing any output.
> `docs/OPERATIONS.md` covers this in full.

## The five rules the architecture enforces

1. **The language model never owns a number.** Every quantity is computed by the deterministic
   lane and injected into the prompt to be reproduced verbatim. A plausible but wrong number is
   the failure mode that matters most for an auditable government deliverable.
2. **Source documents supply voice and qualitative facts, never numbers.** The descriptive
   sources describe the *former* ecological delineation, so their figures do not apply to the
   re-composed units this system describes.
3. **One prompt serves every ecoregion.** Behaviour varies by the data fed in, not by
   per-region prompt forks, so a wording fix applies everywhere at once.
4. **The provider is swappable by configuration, not by code.** All model access goes through a
   single seam with one function signature.
5. **Everything is auditable.** Validation rejects any number in the generated text that cannot
   be traced to the data, and each record carries the inputs, sources and citations it used.

## Repository map

| Path | What it holds |
| --- | --- |
| `src/ctef/` | The pipeline. One module per stage; see `docs/ARCHITECTURE.md`. |
| `config/` | Settings loading: provider selection, secrets, source budget. |
| `prompts/` | The master prompt and the voice guide, as plain Markdown. |
| `data/` | Input data per jurisdiction: lookups, metric tables, crosswalks, source text. |
| `tests/` | The test suite. Run with `python -m pytest -q`. |
| `outputs/` | Generated records and previews. Git-ignored. |
| `docs/` | Architecture, data, operations and roadmap documents. |

The large metric tables under `data/` are git-ignored and must be copied in from the data
package; `data/labrador/DATA_INVENTORY.md` says what belongs where. Tests that need them skip
cleanly when they are absent.

Secrets live only in `.env`, which is git-ignored. `.env.example` lists the variable names with
placeholder values. Never commit a real key.

## Documentation

- `docs/ARCHITECTURE.md` - how the system is put together, module by module, and why.
- `docs/DATA.md` - every input dataset, its join keys, its citation and its known problems.
- `docs/OPERATIONS.md` - the runbook: how to configure, run, verify and troubleshoot.
- `docs/ROADMAP.md` - what is not built, in priority order, with a first step for each.
- `CHANGELOG.md` - how the system arrived at its current shape.
=======
# CTEFFactsheets
LLM API coding to help generate factsheets for CTEF delineations at each ecolevel
>>>>>>> d16ac9918b77c0b32c2899d8d4913c308d968177
