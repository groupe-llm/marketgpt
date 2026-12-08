#!/usr/bin/env bash
# Run from any directory after installing the dependencies in .venv.
set -euo pipefail
cd "$(dirname "$0")/.."
P=.venv/bin/python
export MARKETGPT_ARCHIVE="${MARKETGPT_ARCHIVE:-$PWD/data/archive/spy-point-in-time.json}"
export MARKETGPT_TRAIN_CONFIG="${MARKETGPT_TRAIN_CONFIG:-$PWD/configs/training/standard.json}"
export MARKETGPT_COMPARISON_DIR="${MARKETGPT_COMPARISON_DIR:-$PWD/data/training/final}"
module=marketgpt_eval.training
if [[ "${1:-}" == lab ]]; then shift; exec "$P" -m marketgpt_eval.experiments "$@"; fi
case "${1:-}" in
  preflight) exec "$P" -m "$module.train" --preflight ;;
  validate) exec "$P" -m "$module.quality" ;;
  smoke|resume) exec "$P" -m "$module.train" --config "$MARKETGPT_TRAIN_CONFIG" "--$1" ;;
  train) exec "$P" -m "$module.train" --config "$MARKETGPT_TRAIN_CONFIG" ;;
  export) exec "$P" -m "$module.export" data/training/registry.json ;;
  baseline) exec "$P" -m "$module.evaluate" --baseline --output data/training/base-validation ;;
  evaluate) shift; exec "$P" -m "$module.evaluate" --output "$MARKETGPT_COMPARISON_DIR" "$@" ;;
  news-data)
    # Prices and dividends, then Guardian news assumed available 15 min after publication.
    [[ -f data/news/spy-news.json ]] || { echo "data/news/spy-news.json manquant" >&2; exit 1; }
    "$P" -m marketgpt_market_data.collect --archive-end 2026-11-30
    "$P" -m marketgpt_news.collect merge --assume-published 15
    "$P" -m "$module.data" --protocol configs/training/protocol.json       --output data/training/pilot-news --receipts "$PWD/data/archive/first-seen.json"
    exec "$P" -m "$module.validate" data/training/pilot-news ;;
  app) exec npm run dev:app -w apps/web ;;
  *) echo "Usage: bash scripts/gpu.sh {preflight|validate|smoke|train|resume|export|baseline|evaluate|news-data|app}" >&2; exit 2 ;;
esac
