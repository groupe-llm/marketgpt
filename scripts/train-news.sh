#!/usr/bin/env bash
# Train a news profile in a detached tmux session, then register the adapter.
#   bash scripts/train-news.sh [news-text|news] [GPU index as shown by nvidia-smi]
# Re-running the same command resumes an interrupted run or skips finished steps.
set -euo pipefail
cd "$(dirname "$0")/.."
PROFILE="${1:-news-text}"
GPU="${2:-2}"
CONFIG="$PWD/configs/training/$PROFILE.json"
SESSION="train-$PROFILE"

if [[ "${3:-}" != --inside ]]; then
  [[ -f "$CONFIG" ]] || { echo "Profil introuvable : $CONFIG" >&2; exit 1; }
  [[ -f data/training/pilot-news/manifest.json ]] \
    || { echo "Dataset absent : lancer d'abord bash scripts/gpu.sh news-data" >&2; exit 1; }
  if tmux has-session -t "$SESSION" 2>/dev/null; then
    echo "Session déjà active : tmux attach -t $SESSION" >&2; exit 1
  fi
  tmux new-session -d -s "$SESSION" "bash $0 $PROFILE $GPU --inside"
  echo "Lancé. Suivre : tmux attach -t $SESSION (Ctrl-b d pour sortir) ou tail -f train-$PROFILE.log"
  exit 0
fi

export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES="$GPU"
export MARKETGPT_ARCHIVE="$PWD/data/archive/spy-point-in-time.json"
export MARKETGPT_TRAIN_CONFIG="$CONFIG"
OUT="$PWD/$(.venv/bin/python -c 'import json,sys; print(json.load(open(sys.argv[1]))["output"])' "$CONFIG")"
{
  echo "== $(date '+%F %T') profil=$PROFILE GPU=$GPU commit=$(git rev-parse --short HEAD)"
  nvidia-smi -i "$GPU" --query-gpu=name,memory.used --format=csv,noheader
  bash scripts/gpu.sh validate
  [[ -d "$OUT-smoke" ]] && echo "== smoke déjà fait" || bash scripts/gpu.sh smoke
  if [[ -f "$OUT/summary.json" ]]; then echo "== entraînement déjà terminé"
  elif [[ -d "$OUT" ]]; then bash scripts/gpu.sh resume
  else bash scripts/gpu.sh train
  fi
  bash scripts/gpu.sh export
  echo "== $(date '+%F %T') TERMINÉ : $OUT"
} 2>&1 | tee -a "train-$PROFILE.log"
exec bash
