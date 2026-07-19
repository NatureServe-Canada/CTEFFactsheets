# Runs ALL Labrador pilot ecoregions (the 11 in labrador_ecoregions.txt) through OpenAI,
# saving JSON + HTML for each into outputs\.
# Usage (repo root, venv active):  .\run_openai_labrador.ps1
# Requires OPENAI_API_KEY in your .env.
$ErrorActionPreference = "Stop"
$env:PROVIDER = "openai"

Write-Host "Running all Labrador ecoregions through OpenAI..."
python -m ctef.pipeline --batch --preview

Write-Host ""
Write-Host "Done. Each ecoregion's factsheet (JSON + .html) is in outputs\."
