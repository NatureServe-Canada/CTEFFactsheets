# Runs one ecoregion through OpenAI and Gemini and saves both to outputs\.
# Usage (from the repo root, with the venv active):  .\run_model_compare.ps1
# Requires OPENAI_API_KEY and GEMINI_API_KEY in your .env.
$ErrorActionPreference = "Stop"
$region = "Lake Melville"

Write-Host "== OpenAI ($region) =="
$env:PROVIDER = "openai"
python -m ctef.pipeline --ecoregion "$region" --preview --out outputs\lake_melville_openai.json

Write-Host "== Gemini ($region) =="
$env:PROVIDER = "gemini"
python -m ctef.pipeline --ecoregion "$region" --preview --out outputs\lake_melville_gemini.json

Write-Host ""
Write-Host "Done. Wrote:"
Write-Host "  outputs\lake_melville_openai.json  (+ .html)"
Write-Host "  outputs\lake_melville_gemini.json  (+ .html)"
