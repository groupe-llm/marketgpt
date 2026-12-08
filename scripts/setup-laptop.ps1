<#
.SYNOPSIS
Prepare a Windows laptop on the corporate network to run the app and the server scripts.

.DESCRIPTION
- pip-system-certs: trusts the Windows certificate store, so Python HTTPS works behind TLS inspection.
- CPU build of torch (huggingface.co is blocked here, so FinBERT news scoring runs on the server).
- an SSH key for the GPU server (one password prompt), used by sync-server/server-status.
The .venv has no pip of its own: packages are installed with the system Python's pip (--python).

.EXAMPLE
powershell -ExecutionPolicy Bypass -File scripts\setup-laptop.ps1
#>
param(
    [string]$Server = "adam.guizaoui@172.27.129.20",
    [string]$Torch = "2.15.0",
    [switch]$SkipKey
)
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
$Venv = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Venv)) { throw "$Venv not found: create the environment first (README, 'uv sync')" }

$system = (& py -3.12 -c "import sys;print(sys.executable)" 2>$null)
if (-not $system) { throw "Python 3.12 with pip not found (py -3.12)" }
function Install([string[]]$Packages) {
    & $system -m pip --python $Venv install --disable-pip-version-check @Packages
    if ($LASTEXITCODE -ne 0) { throw "pip install $($Packages -join ' ') failed" }
}

Write-Host "== Python packages =="
Install @("pip-system-certs")
& $Venv -c "import torch" 2>$null
if ($LASTEXITCODE -ne 0) {
    Install @("torch==$Torch", "--index-url", "https://download.pytorch.org/whl/cpu")
}
& $Venv -c "import torch, urllib.request; urllib.request.urlopen('https://pypi.org', timeout=10); print('torch', torch.__version__, '- HTTPS ok')"
if ($LASTEXITCODE -ne 0) { throw "Python HTTPS check failed" }

if (-not $SkipKey) {
    Write-Host "== SSH key for $Server =="
    ssh -o BatchMode=yes -o ConnectTimeout=10 $Server "echo already set up" 2>$null
    if ($LASTEXITCODE -ne 0) {
        & (Join-Path $PSScriptRoot "sync-server.ps1") -Server $Server -SetupKey
    }
}
Write-Host "Done. Start the app with 'npm run dev'."
