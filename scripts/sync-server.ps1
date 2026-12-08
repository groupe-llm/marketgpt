<#
.SYNOPSIS
Pull GPU-server results into the local app: completed Trading Lab bundles and scored news.

.DESCRIPTION
1. (news) uploads data\raw\guardian and runs `marketgpt_news.collect build` on the server CPU
   (Hugging Face is reachable there). `merge` is never run on the server: it would change the
   archive used by training and running lab experiments.
2. exports every completed experiment on the server to data/training/sync/bundles.
3. downloads data/training/sync, merges the news locally and imports each bundle through the
   local API (re-importing the same bundle is a no-op).

Without an SSH key, expect one password prompt per ssh/scp call (2, or 3 with news).
Run once with -SetupKey to install a key and remove the prompts.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File scripts\sync-server.ps1
powershell -ExecutionPolicy Bypass -File scripts\sync-server.ps1 -News
#>
param(
    [string]$Server = "adam.guizaoui@172.27.129.20",
    [string]$RemoteDir = "~/marketgpt",
    [string]$Api = "http://127.0.0.1:8000",
    # Rebuild the news on the server even if data\news\spy-news.json already exists locally.
    [switch]$News,
    [switch]$SkipNews,
    [switch]$SetupKey,
    # Poll the server until no experiment is running, then sync (needs -SetupKey done once).
    [switch]$Wait,
    [int]$PollMinutes = 5
)
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Sync = Join-Path $Root "data\training\sync"
$NewsFile = Join-Path $Root "data\news\spy-news.json"

function Invoke-Native([string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Exe $($Arguments -join ' ') failed (exit $LASTEXITCODE)" }
}

function Send-Toast([string]$Title, [string]$Text) {
    try {
        $null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
        $xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
        $nodes = $xml.GetElementsByTagName("text")
        $null = $nodes.Item(0).AppendChild($xml.CreateTextNode($Title))
        $null = $nodes.Item(1).AppendChild($xml.CreateTextNode($Text))
        $app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
        [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($xml))
    } catch {
        [Console]::Beep(880, 400)
    }
}

# Unattended (-Wait) runs report their outcome with a Windows notification.
trap {
    if ($Wait) { Send-Toast "MarketGPT sync failed" "$_" }
    break
}

if ($SetupKey) {
    $key = Join-Path $env:USERPROFILE ".ssh\id_ed25519"
    if (-not (Test-Path $key)) { Invoke-Native ssh-keygen @("-t", "ed25519", "-N", '""', "-f", $key) }
    Get-Content "$key.pub" | ssh $Server "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
    if ($LASTEXITCODE -ne 0) { throw "Key installation failed" }
    Write-Host "Key installed. Testing passwordless login..."
    Invoke-Native ssh @("-o", "BatchMode=yes", $Server, "echo ok")
    return
}

if ($Wait) {
    $probe = "cd $RemoteDir && .venv/bin/python -c `"from marketgpt_eval import experiments as e;print(sum(r['status'] in ('queued','running') for r in e.history()))`""
    $probeB64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($probe))
    while ($true) {
        $active = ssh -o BatchMode=yes $Server "echo $probeB64 | base64 -d | bash"
        if ($LASTEXITCODE -ne 0) { throw "Passwordless SSH failed: run this script once with -SetupKey" }
        if ([int]$active -eq 0) { break }
        Write-Host "$(Get-Date -Format HH:mm) $active experiment(s) still running; next check in $PollMinutes min"
        Start-Sleep -Seconds (60 * $PollMinutes)
    }
}

$buildNews = -not $SkipNews -and ($News -or -not (Test-Path $NewsFile))
if ($buildNews) {
    if (-not (Test-Path "data\raw\guardian")) { throw "data\raw\guardian is missing: run 'marketgpt_news.collect fetch' first" }
    Write-Host "== Uploading raw Guardian pages =="
    Invoke-Native scp @("-q", "-r", "data\raw\guardian", "${Server}:$RemoteDir/data/raw/")
}

# Sent base64-encoded so Windows line endings and quoting cannot corrupt it.
$remote = @"
set -euo pipefail
cd $RemoteDir
export MARKETGPT_ARCHIVE=`$PWD/data/archive/spy-point-in-time.json
out=data/training/sync
rm -rf `$out && mkdir -p `$out/bundles
if [ "$([int]$buildNews)" = 1 ]; then
  echo "== Scoring news on the server CPU (a few minutes) =="
  # Detached and locked: Ctrl+C here cannot orphan a build, and two builds never overlap.
  mkdir -p data/news && lock=data/news/.build.lock && : >> news-build.log
  setsid flock -n -E 75 `$lock env CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=8 PYTHONUNBUFFERED=1 \
    .venv/bin/python -m marketgpt_news.collect build >> news-build.log 2>&1 < /dev/null &
  pid=`$!
  tail -n 0 -f --pid=`$pid news-build.log
  code=0; wait `$pid || code=`$?
  if [ `$code = 75 ]; then
    echo "Another news build is running; waiting for it to finish (see news-build.log)"
    flock `$lock true
  elif [ `$code != 0 ]; then
    echo "News build failed (exit `$code); see ~/marketgpt/news-build.log" >&2; exit `$code
  fi
  mkdir -p `$out/news && cp data/news/spy-news.json `$out/news/
fi
echo "== Exporting completed experiments =="
for id in `$(.venv/bin/python -c "from marketgpt_eval import experiments as e;print(' '.join(r['id'] for r in e.history() if r['status']=='completed'))"); do
  bash scripts/gpu.sh lab export "`$id" --output "`$out/bundles/`$id.json" && echo "  `$id"
done
"@
$unix = $remote -replace "`r", ""
$encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($unix))
Invoke-Native ssh @($Server, "echo $encoded | base64 -d | bash")

Write-Host "== Downloading =="
if (Test-Path $Sync) { Remove-Item $Sync -Recurse -Force }
New-Item -ItemType Directory -Force (Split-Path $Sync) | Out-Null
Invoke-Native scp @("-q", "-r", "${Server}:$RemoteDir/data/training/sync", (Split-Path $Sync))

$env:PYTHONIOENCODING = "utf-8"
$scored = Join-Path $Sync "news\spy-news.json"
if (Test-Path $scored) {
    Write-Host "== Merging news into the local archive =="
    New-Item -ItemType Directory -Force (Split-Path $NewsFile) | Out-Null
    Copy-Item $scored $NewsFile -Force
    Invoke-Native $Python @("-m", "marketgpt_news.collect", "merge")
}

$bundles = @(Get-ChildItem (Join-Path $Sync "bundles") -Filter *.json -ErrorAction SilentlyContinue)
Write-Host "== Importing $($bundles.Count) bundle(s) into $Api =="
$failed = 0
foreach ($b in $bundles) {
    try {
        $r = Invoke-RestMethod "$Api/api/research/experiments/import" -Method Post -ContentType "application/json" -InFile $b.FullName
        Write-Host "  $($b.BaseName) -> $($r.id)"
    } catch {
        $failed++
        Write-Warning "  $($b.BaseName): $($_.Exception.Message) (is the API running on $Api?)"
    }
}
Write-Host "Done. Refresh http://localhost:5173/#lab and #intelligence."
if ($Wait) { Send-Toast "MarketGPT sync done" "$($bundles.Count - $failed)/$($bundles.Count) experiment(s) imported. Refresh #lab." }
