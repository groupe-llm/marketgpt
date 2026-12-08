<#
.SYNOPSIS
Screenshots of Market Intelligence and every Trading Lab tab for every experiment (for the defence).

.DESCRIPTION
Needs the app running (npm run dev). Installs playwright-core once into %LOCALAPPDATA%\marketgpt-tools
(nothing is added to the repository's package.json) and drives the installed Microsoft Edge, so no
browser download is needed.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File scripts\capture-lab.ps1
#>
param(
    [string]$App = "http://localhost:5173",
    [string]$Output = "data\training\screenshots"
)
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
$Tools = Join-Path $env:LOCALAPPDATA "marketgpt-tools"

if (-not (Test-Path (Join-Path $Tools "node_modules\playwright-core"))) {
    Write-Host "== Installing playwright-core into $Tools =="
    New-Item -ItemType Directory -Force $Tools | Out-Null
    npm install --prefix $Tools --no-save --no-audit --no-fund playwright-core@1
    if ($LASTEXITCODE -ne 0) { throw "npm install playwright-core failed" }
}
try { $null = Invoke-WebRequest $App -UseBasicParsing -TimeoutSec 5 }
catch { throw "The app is not reachable on ${App}: start it with 'npm run dev'" }

$env:NODE_PATH = Join-Path $Tools "node_modules"
node (Join-Path $PSScriptRoot "capture-lab.cjs") $App (Join-Path $Root $Output)
if ($LASTEXITCODE -ne 0) { throw "Screenshot capture failed" }
