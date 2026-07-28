# Runs the Labrador (NL) factsheet set through OpenAI, saving JSON + HTML into outputs\.
# `--batch` defaults to `--region NL`, so this generates the 11 ecoregions whose owning
# jurisdiction is Newfoundland and Labrador. The manifest also lists 2 Quebec-owned
# cross-border units; generate those separately with `--region QC` (or all 13 with `--region ALL`).
# Usage (repo root, venv active):  .\run_openai_labrador.ps1
# Requires OPENAI_API_KEY in your .env.
$ErrorActionPreference = "Stop"
$env:PROVIDER = "openai"

Write-Host "Running all Labrador ecoregions through OpenAI..."
python -m ctef.pipeline --batch --preview

Write-Host ""
Write-Host "Done. Each ecoregion's factsheet (JSON + .html) is in outputs\."
