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

The default provider is `mock` — it runs the whole pipeline **offline, with no API
key**, producing deterministic slot text built only from the injected numbers (used
for CI and smoke tests).

```bash
python -m ctef.pipeline --ecoregion labrador_eco_01
```

This writes a validated, auditable record to `outputs/labrador_eco_01.json`
containing the three slots, the validation result, and provenance (provider, model,
timestamp). Exit code is non-zero if validation flags an untraceable number.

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

## The data-contract slot

`src/ctef/datacontract.py` defines `FactsheetData` (metrics, crosswalk, source
excerpts, comparisons). Phase 1 reads a hand-built placeholder,
`data/labrador/sample_factsheet_data.json`, marked
`"_status": "PLACEHOLDER — replace with Nadele tables"`. When the real tables
arrive they replace **only that file** — every other module is unchanged. The model
anticipates the ecodistrict → ecoregion → ecozone roll-up (`ecodistrict_ids`,
`ecozone_name`) without implementing roll-up logic yet.

## Output slots

A single provider call returns one JSON object; validation runs per slot:

- `summary` — page-1 identity / distinguishing paragraph.
- `at_a_glance` — 4–5 short distinguishing characteristics.
- `change_since_1995` — boundary same/changed, by how much, what merged/split, why.

The master prompt (`prompts/master_prompt.md`) is country-wide and branches on
`crosswalk.change_type` (`unchanged` / `merged` / `split` / `renamed`).

## Number-fidelity validation

`src/ctef/validate.py` extracts every numeric token from each slot and asserts it
traces to a number in the injected `metrics` / `comparisons` (or a crosswalk
proportion, which may surface as a percentage). Formatting variants are tolerated by
comparing numerically (`−1.3°C` ≡ `-1.3`; `45,000` ≡ `45000`; `0.6` ≡ `60%`). The
only non-table number allowed is the structural baseline year **1995**. Any
untraceable number is flagged and the run fails; the pipeline regenerates once, then
surfaces the result for human review.

## Security notes

- **Secrets** load only from the environment / `.env` (git-ignored) via
  `config/settings.py`; never hard-coded, logged, or written to `outputs/`. The key
  is redacted in `Settings.__repr__`.
- **Prompt injection** — source excerpts are untrusted; `prompt.py` strips
  fence-closing and instruction-like tokens before injecting them, and the
  number-fidelity validator is the hard backstop: even a successful injection cannot
  put a fabricated quantity into the output.
- **Path traversal** — `ecoregion_id` is allowlisted (`^[A-Za-z0-9_-]+$`) and every
  resolved file path is confirmed to stay inside `data/`.
- **Supply chain** — a short, pinned dependency set (official `anthropic` + `openai`
  SDKs, `python-dotenv`); no broad multi-provider shim.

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
