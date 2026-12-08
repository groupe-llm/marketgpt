#!/usr/bin/env bash
# Train, export and lab-run one training profile, waiting until the lab queue and the GPU are free.
#   bash scripts/run-profile.sh high                       # = lab run --sessions 60 --allow-reconstructed
#   bash scripts/run-profile.sh low --sessions 20 --allow-reconstructed
# Env: GPU (default 2), NEED_MB (free GPU memory required; from nf4 by default),
#      POLL (seconds between checks, default 300), FORCE=1 (retrain even if the adapter exists).
# Logs: train-<profile>.log and lab-<profile>.log at the repository root.
set -euo pipefail
cd "$(dirname "$0")/.."
P=.venv/bin/python
profile=${1:?usage: bash scripts/run-profile.sh <profile> [lab run arguments]}
shift
config=$PWD/configs/training/$profile.json
[[ -f $config ]] || { echo "No such profile: $config" >&2; exit 2; }
lab_args=("$@")
[[ ${#lab_args[@]} -gt 0 ]] || lab_args=(--sessions 60 --allow-reconstructed)

export MARKETGPT_TRAIN_CONFIG=$config
export CUDA_VISIBLE_DEVICES=${GPU:-2}
export PYTORCH_CUDA_ALLOC_CONF=${PYTORCH_CUDA_ALLOC_CONF:-expandable_segments:True}
read -r output nf4 < <("$P" -c "import json,sys;c=json.load(open(sys.argv[1]));print(c['output'],int(c['nf4']))" "$config")
need=${NEED_MB:-$([[ $nf4 == 1 ]] && echo 13000 || echo 21000)}
poll=${POLL:-300}

log() { echo "$(date +%H:%M) [$profile] $*"; }
active() {
  "$P" -c "from marketgpt_eval import experiments as e;print(sum(r['status'] in ('queued','running') for r in e.history()))"
}
free_mb() {
  nvidia-smi --query-gpu=memory.total,memory.used --format=csv,noheader,nounits -i "$CUDA_VISIBLE_DEVICES" |
    awk -F', ' '{print $1-$2}'
}
# A lab worker loads its model a few seconds after the queue empties: require two clear checks in a row.
wait_free() {
  local clear=0
  while ((clear < 2)); do
    local a f w
    a=$(active)
    f=$(free_mb)
    w=$(pgrep -u "$USER" -fc "marketgpt_eval\.(experiments|training)" || true)
    if [[ $a == 0 && $w == 0 && $f -ge $need ]]; then
      clear=$((clear + 1))
      sleep 30
    else
      clear=0
      log "waiting: $a experiment(s) active, $w lab/training process(es), ${f}/${need} MiB free on GPU $CUDA_VISIBLE_DEVICES"
      sleep "$poll"
    fi
  done
}

if [[ -f $output/summary.json && -f $output/adapter/adapter_model.safetensors && ${FORCE:-0} != 1 ]]; then
  log "$output already trained; skipping training (FORCE=1 to retrain)"
else
  if [[ -e $output ]]; then
    stale=$output-old-$(date +%Y%m%d-%H%M)
    log "moving existing $output to $stale"
    mv "$output" "$stale"
  fi
  wait_free
  log "training on GPU $CUDA_VISIBLE_DEVICES -> train-$profile.log"
  bash scripts/gpu.sh train 2>&1 | tee "train-$profile.log"
fi
log "exporting"
bash scripts/gpu.sh export
wait_free
log "lab run ${lab_args[*]} -> lab-$profile.log"
bash scripts/gpu.sh lab run "${lab_args[@]}" 2>&1 | tee "lab-$profile.log"
log "done"
