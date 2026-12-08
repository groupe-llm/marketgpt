<#
.SYNOPSIS
One-screen, read-only status of the GPU server: lab experiments, training logs, GPU, tmux, jobs.

.DESCRIPTION
Needs passwordless SSH (run scripts\sync-server.ps1 -SetupKey once). Nothing on the server is changed.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File scripts\server-status.ps1
powershell -ExecutionPolicy Bypass -File scripts\server-status.ps1 -Lines 10 -Watch 5
#>
param(
    [string]$Server = "adam.guizaoui@172.27.129.20",
    [string]$RemoteDir = "~/marketgpt",
    # Last lines shown per log file.
    [int]$Lines = 3,
    # Refresh every N minutes until Ctrl+C (0 = once).
    [int]$Watch = 0
)
$ErrorActionPreference = "Stop"

# Sent base64-encoded so Windows line endings and quoting cannot corrupt it.
$remote = @"
cd $RemoteDir
echo "== Commit ==";  git log --oneline -1
echo "== tmux ==";    tmux ls 2>/dev/null || echo "(no sessions)"
echo "== GPU ==";     nvidia-smi --query-gpu=index,name,memory.used,memory.total,utilization.gpu --format=csv,noheader
nvidia-smi --query-compute-apps=gpu_uuid,pid,used_memory --format=csv,noheader 2>/dev/null | while IFS=', ' read -r uuid pid mem unit; do
  idx=`$(nvidia-smi --query-gpu=index,uuid --format=csv,noheader | awk -F', ' -v u="`$uuid" '`$2==u{print `$1}')
  echo "  gpu `$idx  pid `$pid  `$mem `$unit  `$(ps -o user= -p "`$pid" 2>/dev/null)"
done
echo "== Experiments (latest 5) =="
.venv/bin/python - <<'PY'
from marketgpt_eval import experiments as e
with e.database(False) as db:
    total = dict(db.execute("SELECT id,json_array_length(manifest,'$.dates') FROM cohorts").fetchall())
for r in e.history()[:5]:
    print(f"  {r['id'][:8]}  {r['status']:<9} {r['checkpoints']:>3}/{total.get(r['id']) or '?':<3} {r['created'][:16]}  {r['detail']}")
PY
echo "== Background jobs =="
ps -u "`$USER" -o pid,etime,%cpu,args | grep -E "marketgpt_(news|eval)|run-profile" | grep -v grep | cut -c1-150 || echo "  (none)"
echo "== Logs (last $Lines lines) =="
for f in train-*.log lab-*.log news-build.log; do
  [ -f "`$f" ] || continue
  echo "-- `$f  (modified `$(date -r "`$f" +%H:%M))"
  tr '\r' '\n' < "`$f" | grep -v '^\s*`$' | grep -v 'generation flags are not valid' | tail -n $Lines | cut -c1-160
done
"@
$encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($remote -replace "`r", "")))

while ($true) {
    Write-Host "#### $Server  $(Get-Date -Format 'yyyy-MM-dd HH:mm')" -ForegroundColor Cyan
    ssh -o BatchMode=yes -o ConnectTimeout=15 $Server "echo $encoded | base64 -d | bash"
    if ($LASTEXITCODE -ne 0) { throw "Passwordless SSH failed: run scripts\sync-server.ps1 -SetupKey once" }
    if ($Watch -le 0) { break }
    Start-Sleep -Seconds (60 * $Watch)
}
