# Operations

The runbook. Written so it can be followed without asking anyone.

## Setup

Python 3.11 or later. From the repository root:

```bash
py -m venv .venv
```

Activate the environment, then:

```bash
pip install -r requirements.txt
```

```bash
pip install -e .
```

The editable install is required, not optional: the package uses a `src/` layout, so
`python -m ctef.pipeline` does not resolve without it.

Copy the large data tables into place per `data/labrador/DATA_INVENTORY.md`. Without them the
pipeline fails with a message naming the missing file, and data-dependent tests skip rather
than fail.

## Environment variables

Set in `.env` (git-ignored) or in the environment. An environment variable wins over `.env`.

| Variable | Default | What it does |
| --- | --- | --- |
| `PROVIDER` | `mock` | Which model provider to call: `mock`, `openai`, `anthropic`, `gemini`. `mock` runs the whole pipeline offline with no key and no cost. |
| `MODEL` | per provider | Model name. Blank uses that provider's default. |
| `OPENAI_API_KEY` | none | Required when `PROVIDER=openai`. Same pattern for the other providers. |
| `SOURCE_BUDGET_CHARS` | `40000` | Total characters of descriptive source text fed to one prompt. |
| `SOURCE_FLOOR_CHARS` | `6000` | Minimum characters guaranteed to each contributing source. |
| `CTEF_DEBUG` | unset | When set, a failure raises with a full traceback instead of being summarised. |

A malformed or non-positive budget value is refused with an error rather than coerced, because
a wrong budget silently starves source text, which is difficult to notice in the output.

## How to run

List the pilot ecoregions:

```bash
python -m ctef.pipeline --list
```

List every ecoregion present in the lookup, not just the pilot set:

```bash
python -m ctef.pipeline --list --all
```

Generate one ecoregion:

```bash
python -m ctef.pipeline --ecoregion "Paradise River" --preview
```

Generate the whole pilot batch. `--batch` defaults to the Labrador region and says so:

```bash
python -m ctef.pipeline --batch --preview
```

Generate a specific region. `NL` is the Labrador deliverable (11 units), `QC` the two
Quebec-owned cross-border units, `ALL` all 13:

```bash
python -m ctef.pipeline --batch --region ALL --preview
```

Generate a named subset, regardless of region:

```bash
python -m ctef.pipeline --batch --only "Lake Melville,Paradise River" --preview
```

Run against the configured live provider:

```bash
./run_openai_labrador.ps1
```

Exit codes: `0` all passed; `1` at least one record was flagged by validation and needs human
review; `2` bad input, such as an unknown ecoregion name; `3` a provider or transient error.

## Confirming which provider actually ran

This is the easiest mistake to make in this repository, and it has been made. `PROVIDER`
defaults to `mock`, so running the module directly without setting it produces a complete set of
placeholder sheets that pass validation, render normally and read plausibly. Nothing in the
batch summary distinguishes them from real output.

Three defences, in order of convenience:

1. **The banner.** Every batch prints its provider as the first line:

   ```
   [provider] openai / gpt-5-mini
   ```

   If that says `mock / mock`, the output is placeholder text.

2. **The record.** Every record carries `provenance.provider` and `provenance.model`. To check a
   whole directory at once:

   ```bash
   python -c "import json,glob;print({json.load(open(p,encoding='utf-8'))['provenance']['model'] for p in glob.glob('outputs/*.json')})"
   ```

3. **Use the run script** rather than the module directly for live runs. It sets the provider
   explicitly.

Treat a run as mock until one of these says otherwise.

## Cost and token control

The source budget governs how much descriptive text one prompt carries. It is allocated across
the contributing sources rather than spent first come first served: each source is guaranteed a
floor, the rest is split in proportion to how much of the unit each source accounts for, and
unused allocation is redistributed.

- Raise `SOURCE_BUDGET_CHARS` when a jurisdiction's source files are larger. Lower it to reduce
  input tokens.
- When a source exceeds its allocation it is truncated on a paragraph boundary, its overview
  first. The truncation is recorded per source on the record, and an internal note is raised.
  Nothing about it renders on the sheet.
- If the per-source floors together exceed the total budget, the total is raised for that run
  rather than a source being dropped, and that is recorded too. A contributing source is never
  fed zero characters; if it were, the run fails loudly rather than shipping a sheet that
  silently omits a source.

Prompt size in the pilot ranges from roughly 15,000 to 52,000 characters in the user turn. The
system prefix is identical across a batch so it can be cached by the provider.

## Reading the output

Each ecoregion produces `outputs/<ecoregion>.json` and `outputs/<ecoregion>.html`.

**Reader-facing fields:**

| Field | What it is |
| --- | --- |
| `slots` | The nine text blocks of the template. |
| `source_note` | Two sentences naming where the description and the quantities came from. |
| `continuous`, `categorical` | The deterministic panels. |
| `ecodistricts`, `jurisdictions` | The constituent units and the jurisdiction split. |
| `references` | The APA reference list for what this sheet used. |

**Internal audit fields. These must never be rendered on a sheet:**

| Field | What it is |
| --- | --- |
| `qa_notes` | Coverage gaps, method caveats, suppressed variables, suspect source columns, truncation flags. Fed to the model as constraints; never reader content. |
| `source_budget` | Characters available and fed per source, and whether it was truncated. |
| `label_quality` | On a categorical variable, why its labels cannot be shown. |
| `validation` | Whether every number traced, which tokens did not, and whether it regenerated. |
| `provenance` | Provider, model, timestamp, data status. |

The distinction matters. Several of these notes are candid about data problems in a way that is
right for a maintainer and wrong for a reviewer reading a factsheet.

## Testing

```bash
python -m pytest -q
```

**What the suite guarantees:** the aggregation arithmetic, the crosswalk composition logic and
its wording branches, the budget allocation maths, the validator's precision-aware matching, the
sanitisers and the non-ASCII allowlist, source selection, the Quebec decode, and that internal
notes do not reach rendered HTML. Data-dependent tests skip cleanly when the large tables are
absent, so a fresh clone still runs a meaningful subset.

**What it does not catch, stated plainly because it happened here:** a test that constructs its
own record can pass while the real pipeline is broken. A feature was once verified by a test
that built its input directly from the data structure, while the actual pipeline omitted that
field from the record it wrote. The test passed for months; every generated sheet was wrong.

The rule that follows: **at least one assertion per feature must run through the real entry
point**, on a real generated record, not on a hand-assembled one. Several tests deliberately
read `outputs/` for this reason and skip when it is empty.

The suite also cannot judge prose quality. Changes aimed at output quality have to be assessed
by reading regenerated sheets side by side against a baseline generated by the previous code on
the same model.

## Troubleshooting

| Symptom | Cause | What to do |
| --- | --- | --- |
| Output reads plausibly but is generic, and every sheet resembles every other | The run used the offline stub. `PROVIDER` defaults to `mock`. | Check the `[provider]` banner and `provenance.model`. Re-run through the run script. |
| `ModuleNotFoundError: ctef` | The editable install was skipped. | `pip install -e .` |
| `FileNotFoundError: Missing metric table for MAT` | The large data tables are not in place. | Copy them in per `data/labrador/DATA_INVENTORY.md`. |
| `SourceAllocationError` | A source with a readable file was allocated no text. This is an allocator defect, not a data gap. | File it as a bug; do not work around it by lowering the floor. |
| Batch summary reports `FAIL` for a unit | Validation found a number in the text that does not trace to the data. The record is still written. | Open `validation.flagged` in the record. It lists the exact tokens. Usually a figure leaked from a source document. |
| A unit reports "no Atlas entry" in its source note | Data gap: the dominant former unit has no description file. | Expected and reported by design. Supply the source file, or accept a sheet written from data alone. |
| Every module in the repository looks corrupted at once | A bulk edit ran a regular expression over source files. | `git checkout -- <paths>` to restore from the last commit. Never run a text-substitution pass over code without a reviewed diff. |
| A generated sheet contains an unexpected character | A new typographic character arrived from the model. | The allowlist test names it. Decide whether to normalise it in the sanitiser or add it to the allowlist. Do not silently widen the allowlist. |
