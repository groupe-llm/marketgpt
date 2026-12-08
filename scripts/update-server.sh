#!/usr/bin/env bash
# Update the server checkout; rebuild the archive and pilot when their inputs changed, keeping the
# previous ones next to them (suffix = previous commit).
#   bash scripts/update-server.sh             # pull; rebuild only what the new commits require
#   REBUILD=1 bash scripts/update-server.sh   # pull and always rebuild archive + pilot
# Never runs `uv sync`: it would replace the CUDA build of torch installed for these GPUs.
# Env: REPO, BRANCH (default main), FORCE=1 (update even while experiments/jobs are active).
set -euo pipefail
cd "$(dirname "$0")/.."
P=.venv/bin/python
repo=${REPO:-https://github.com/guizaouiadam1234/marketgpt.git}
branch=${BRANCH:-main}

active=$("$P" -c "from marketgpt_eval import experiments as e;print(sum(r['status'] in ('queued','running') for r in e.history()))")
jobs=$(pgrep -u "$USER" -fc "marketgpt_(eval|news)\." || true)
if [[ ($active != 0 || $jobs != 0) && ${FORCE:-0} != 1 ]]; then
  echo "Refusing to update: $active experiment(s) queued/running, $jobs marketgpt process(es). FORCE=1 to override." >&2
  exit 1
fi
if [[ -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "Tracked files are modified; commit or stash them first:" >&2
  git status --short --untracked-files=no >&2
  exit 1
fi

old=$(git rev-parse --short HEAD)
git pull --ff-only "$repo" "$branch"
new=$(git rev-parse --short HEAD)
changed=$(git diff --name-only "$old" "$new")
echo "Updated $old -> $new"
[[ -n $changed ]] && git --no-pager log --oneline "$old..$new"

if grep -qE '(^|/)(pyproject\.toml|uv\.lock)$' <<<"$changed"; then
  echo "WARNING: dependencies changed. Do NOT run 'uv sync' (it removes the CUDA torch)." >&2
  echo "Install only the new packages, e.g. '.venv/bin/python -m pip install <pkg>==<version>'." >&2
fi

rebuild_archive=0
rebuild_pilot=0
[[ ${REBUILD:-0} == 1 ]] && rebuild_archive=1 && rebuild_pilot=1
grep -q '^packages/market_data/' <<<"$changed" && rebuild_archive=1
grep -qE '^(configs/training/protocol\.json|packages/evaluation/src/marketgpt_eval/(training/|portfolio\.py))' <<<"$changed" && rebuild_pilot=1
((rebuild_archive)) && rebuild_pilot=1

archive=data/archive/spy-point-in-time.json
if ((rebuild_archive)); then
  end=$("$P" -c "import json;print(json.load(open('configs/training/protocol.json'))['test'][1])")
  [[ -f $archive ]] && cp "$archive" "${archive%.json}-$old.json"
  echo "== Rebuilding the price archive up to $end (previous kept as ${archive%.json}-$old.json) =="
  "$P" -m marketgpt_market_data.collect --archive-end "$end"
  sha256sum "$archive"
fi

if ((rebuild_pilot)); then
  if [[ -d data/training/pilot ]]; then
    rm -rf "data/training/pilot-$old"
    mv data/training/pilot "data/training/pilot-$old"
  fi
  receipts=()
  [[ -f data/archive/first-seen.json ]] && receipts=(--receipts "$PWD/data/archive/first-seen.json")
  echo "== Rebuilding the pilot (previous kept as data/training/pilot-$old) =="
  "$P" -m marketgpt_eval.training.data --protocol configs/training/protocol.json \
    --output data/training/pilot ${receipts[@]+"${receipts[@]}"}
  "$P" -m marketgpt_eval.training.validate data/training/pilot
  echo "Adapters trained on the previous pilot are stale: retrain with 'FORCE=1 bash scripts/run-profile.sh <profile>'."
fi
((rebuild_archive || rebuild_pilot)) || echo "Archive and pilot inputs unchanged; nothing to rebuild."
