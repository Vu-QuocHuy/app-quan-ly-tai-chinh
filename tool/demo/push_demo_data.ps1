# Copies the same receipts and voice clips to both demo apps.
# -Source has ocr/ (images, labels.csv) and voice/ (*.wav, transcripts.csv).
# Open each app once first: the app must create its own folders.
param([Parameter(Mandatory = $true)][string]$Source)
$ErrorActionPreference = "Stop"
$sync = Join-Path (Split-Path -Parent $PSScriptRoot) "device_bench/adb_sync.py"
$env:PYTHONIOENCODING = "utf-8"
foreach ($app in "demo.before", "demo.after") {
    Write-Host "Copying to $app"
    & python $sync push --src $Source --flavor $app
    if ($LASTEXITCODE -ne 0) { throw "Copy to $app failed." }
}
