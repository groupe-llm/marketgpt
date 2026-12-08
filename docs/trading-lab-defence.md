# Trading Lab · December defence

The primary result is the continuous held-out SPY portfolio comparison. Model Intelligence measures both Qwen variants on identical inputs. Decision Replay explains the four independent portfolio decisions, then reveals the following open, costs and closing values. Demonstration screenshots in this guide use **synthetic prices and scripted model responses**.

## Academic GPU

From the repository root, use the same commit for training, registration and every resume. The following installation targets Linux and a driver compatible with CUDA 12.8. The team supplies its private pilot ZIP and academic GPU. Prepare the model cache while internet access is available.

```bash
git switch feat/trading-lab-final
uv sync --all-packages --locked
uv pip install --python .venv/bin/python torch==2.8.0 --index-url https://download.pytorch.org/whl/cu128
uv pip install --python .venv/bin/python -r configs/training/requirements.txt
unzip -n ~/MarketGPT-SPY-pilot.zip
sha256sum -c data/SHA256SUMS
export MARKETGPT_ARCHIVE="$PWD/data/archive/spy-point-in-time.json"
export MARKETGPT_TRAIN_CONFIG="$PWD/configs/training/standard.json"
export MARKETGPT_LAB_DB="$PWD/data/training/defence.sqlite3"
bash scripts/gpu.sh preflight
bash scripts/gpu.sh validate
bash scripts/gpu.sh smoke
bash scripts/gpu.sh train
bash scripts/gpu.sh export
bash scripts/gpu.sh lab smoke-inference
```

The training smoke writes a separate artifact. Registration checks the full adapter digest. The inference smoke uses a validation input and both installed variants. The shared model uses the pinned tokenizer, greedy decoding, inference mode, KV cache and adapter disabling for original Qwen. Sequential requests have a fixed token budget. Generation metrics include input and output token counts and observed allocated GPU bytes. A worker locks the local GPU slot. Point all workers at the same database directory on local disk.

## Frozen protocol

1. Use the validation partition for prompt, token budget, failure-policy and runtime decisions. Decide session count and thresholds before evaluating the held-out set. The private pilot here yielded 248 training, 75 validation and 371 eligible test examples. The next-session outcome must remain inside its split.
2. Run the short pilot for operational verification. Its test sessions overlap the primary experiment. Report this overlap. Resolve model-output or scientific design issues using validation before freezing a new protocol.
3. Choose the largest affordable **continuous** window based on measured throughput. The commands below illustrate a preregistered 60-session primary experiment. Each decision day requires up to four Qwen calls, two per evaluation mode. Identical requests can reuse cached outputs. The teacher and SPY require zero model calls. The cache includes the full context, code/prompt, base revision, adapter identity and configuration, tokenizer, software/hardware identity and decoding budget.
4. Use the frozen secondary regime batch if time permits. Starting at the first eligible decision date, partition the test set into consecutive non-overlapping blocks of the requested length. Use the earliest qualifying block. A close-to-close move of at least +3% is bullish, at most −3% bearish, otherwise sideways. Annualized daily sample volatility of at least 25% qualifies as high volatility. Omit unsupported regimes. The batch freezes all eligible windows before starting inference. Regime metadata never enters a model input. The batch includes a continuous control run, whose matching requests may hit the cache.

```bash
bash scripts/gpu.sh lab plan --sessions 20 --allow-reconstructed
bash scripts/gpu.sh lab run --sessions 20 --allow-reconstructed
bash scripts/gpu.sh lab run --sessions 60 --allow-reconstructed
bash scripts/gpu.sh lab batch --sessions 60 --allow-reconstructed
```

Each run prints its experiment ID before computation. Set `RUN_ID` to the printed ID when using the commands below. Inspect partial results or recover the original job after interruption. Training recovery uses `bash scripts/gpu.sh resume`.

```bash
bash scripts/gpu.sh lab inspect "$RUN_ID"
bash scripts/gpu.sh lab resume "$RUN_ID"
bash scripts/gpu.sh lab export "$RUN_ID" --output defence.json
```

Resume re-checks every frozen prerequisite (dataset, archive, adapter, source code identity) before computing. A change aborts with `Frozen experiment prerequisites changed: <paths>`. Commit and dirty-tree changes alone are tolerated because the manifest pins a hash of the evaluation sources. Environment-only drift (installed package versions, GPU identity) can be accepted explicitly with `bash scripts/gpu.sh lab resume "$RUN_ID" --accept-drift`; the acceptance is logged in the run. Methodological drift cannot be accepted: start a new cohort. Only one worker can hold a cohort; the monitor flags a running cohort whose worker has died so it can be resumed. Cohorts started under the previous protocol (`marketgpt.experiment/1`) remain readable and exportable but cannot be resumed.

Export writes the checksummed JSON bundle and a CSV of comparative metrics. The bundle contains only the study manifest, recorded market inputs, per-strategy decisions, fills and outcomes, fixed examples, automatic and assigned human scores, training summary, logs and limitations. A checksum detects accidental changes. Import also verifies schema, study chronology, teacher decisions, model allocations, portfolio accounting and the reported metrics. Use a trusted source for the bundle. Review redistribution rights for recorded prices, text and generated explanations before sharing it outside the team.

## Scientific interpretation

Each account starts with $10,000 by default. Fractional long-only fills use the next XNYS opening price with identical costs. Passive SPY buys once, pays those costs and holds. The existing deterministic `reference` function supplies both training labels and teacher decisions. Each Qwen portfolio sees its own pre-decision cash, exposure and equity. Scores for reasoning use separate fixed portfolio inputs.

An invalid portfolio response (unparseable JSON, schema violation, or a BUY/SELL that moves exposure the wrong way) is not applied: that strategy holds its shares for the session, the decision is flagged `fallback` with the raw generation and reason, and the run continues. The fallback rate is reported per model in Model Intelligence and the CSV. HOLD keeps shares and ignores its target; no order is placed when the target differs from current exposure by less than the frozen rebalance band (`min_trade`, 2% of equity by default). A provider or runtime exception still stops the entire four-strategy run at its last completed session. Recovery retries the incomplete session, reusing validated identical requests. Previously committed accounts and fills remain intact. Invalid fixed responses returned by the model are scored as failures of the appropriate checks. A runtime exception stops the experiment. Report completion and failures alongside scores. A deterministic invalid output may recur on retry.

Prediction accuracy is conditional on a schema-valid direction. Coverage uses all committed fixed examples. Valid evidence IDs only establish that referenced signals exist. The blinded rubric assesses substantive grounding, reasoning and risk. A teacher match measures imitation. A lower training loss or a higher return in one historical window cannot establish general investment skill.

For slides, open **Entraînement** and select **Ajouter une expérience** to overlay a second profile’s losses (dashed lines). The horizontal coordinate is the optimizer step, not the number of examples or tokens. Compare rank, maximum sequence length and the other hyperparameters before interpreting a gap. The tab separates the last logged training loss from the Trainer’s run-wide mean, and reports validation perplexity as the exponential of validation loss. An imported run without a training summary still supports portfolio and answer-quality analysis.

In **Qualité des réponses**, read the confusion matrices by observed row; hover for the count and share, including missing predictions. The rolling curve uses predictions within the last 20 sessions, so read it alongside coverage. In **Vue d'ensemble**, compare strategies *within* each metric group: Sharpe is a ratio, not a percent. Use the export icon at the upper right of each new plot to save a double-resolution PNG.

Performance uses USD price returns plus cash dividends: shares held before the ex-date opening receive the archive's per-share dividend as cash at that session's close, without reinvestment. Archives built before dividend collection are flagged in the plan and must be rebuilt. Volatility uses the sample standard deviation of session returns annualized by √252. Sharpe uses zero risk-free return and requires at least 20 returns with nonzero dispersion. Drawdown includes initial capital. Turnover is gross traded notional divided by average equity. Return deltas are percentage points. Account-level PnL includes overnight movement on already-held shares and execution costs. Return comparisons are descriptive. The pilot has reconstructed Yahoo vintages, assumed historical price availability, unverified pretraining exposure and no verified historical news or approved forecasts.

## Blinded review

```bash
bash scripts/gpu.sh lab review "$RUN_ID" blind-review.json
bash scripts/gpu.sh lab score "$RUN_ID" assigned-scores.json
bash scripts/gpu.sh lab export "$RUN_ID" --output defence.json
```

Give reviewers only the anonymized review document. It pairs both models for up to 20 reproducibly sampled sessions, shuffles response identities and includes scoring anchors. Reviewers supply a JSON array with each reviewed item's opaque `id`, integer `reasoning`, `grounding` and `risk` scores from 0 to 2, and nonempty `notes`. Import the complete set of assigned scores each time. Re-export after scoring. Unreviewed examples stay unscored.

## Local presentation

On the presentation laptop, prepare the same checkout and compiled frontend **before disconnecting**. Neither model weights nor the private training archive are needed here.

```bash
uv sync --all-packages --locked
npm ci
npm run build
.venv/bin/python -m uvicorn marketgpt_api.offline:app --host 127.0.0.1 --port 8000
```

On Windows use `.venv\Scripts\python.exe -m uvicorn marketgpt_api.offline:app --host 127.0.0.1 --port 8000`. Open **http://127.0.0.1:8000/#lab**, select **Import bundle**, and choose the transferred `defence.json`. Results persist in the local SQLite database. The offline server serves compiled assets and result endpoints only. No GPU service, Ollama, market API, internet connection or experiment worker participates.

To skip the manual copy, run `powershell -ExecutionPolicy Bypass -File scripts\sync-server.ps1` from the repository root while the local API is running: it exports every completed experiment on the GPU server, downloads the bundles and imports them, and scores the Guardian news on the server when `data\news\spy-news.json` is missing locally (`-News` forces it, `-SkipNews` skips it). The news build runs detached under a lock (`~/marketgpt/news-build.log`), so interrupting the script neither kills it nor starts a second one. `-SetupKey` installs an SSH key once so later runs need no password; with the key, `-Wait` polls the server every 5 minutes, syncs once no experiment is queued or running, and shows a Windows notification with the outcome.

Related helpers, all in `scripts\`:

| Script | Where | Purpose |
|---|---|---|
| `setup-laptop.ps1` | laptop | `pip-system-certs` for TLS inspection, CPU torch, SSH key |
| `server-status.ps1` | laptop | Read-only summary: experiments, logs, GPU use per user, tmux, jobs (`-Watch 5` refreshes) |
| `run-profile.sh <profile>` | server | Waits until the lab queue is empty and the GPU has enough free memory, then train → export → `lab run` (logs `train-<profile>.log`, `lab-<profile>.log`) |
| `update-server.sh` | server | Refuses while jobs run, `git pull --ff-only`, rebuilds archive/pilot only when their inputs changed and keeps the previous ones; never runs `uv sync` |
| `compare-runs.py` | laptop | Markdown table of synced bundles: training, portfolio and model-output metrics |
| `capture-lab.ps1` | laptop | Full-page screenshots of Market Intelligence and each Trading Lab tab, using Edge |

**Three-minute walkthrough**

| Time | Show | Explain |
|---|---|---|
| 0:00–0:45 | Overview, continuous window, costs and drawdown | How the adapted model compares with the original, its training teacher and passive SPY. |
| 0:45–1:25 | Model Intelligence, one shared input and both raw responses | Whether the model follows instructions and grounds its decision. Separate automatic checks from human scores. |
| 1:25–2:35 | Decision Replay, one session, then **Reveal market outcome** | What each strategy could know, what it requested, what the next open filled, and how the portfolios changed. |
| 2:35–3:00 | Experiments, source and limitations | Show the imported experiment ID, dataset, runtime, provenance and CSV. State whether fine-tuning helped, hurt or produced comparable results. |

For interactive GPU operation use the existing development application after installing npm dependencies. Start the API with the existing virtual environment to retain GPU extras.

```bash
.venv/bin/python -m uvicorn marketgpt_api.main:app --host 127.0.0.1 --port 8000
# In another terminal
npm run dev -w apps/web
```

The default study uses `MARKETGPT_ARCHIVE` and `MARKETGPT_TRAIN_CONFIG`. To register additional approved archive/dataset/model combinations, set `MARKETGPT_STUDY_PROFILES` to a JSON file mapping profile names to `archive` and `train_config` paths relative to that file. The form and CLI (`--profile NAME`) select among those registrations. The training configuration references its dataset and adapter. Each launch verifies their hashes and the pinned model revision.

## Acceptance evidence

Software fixtures and screenshots are separate from academic results. The browser test creates a temporary synthetic experiment through the production UI, checks its monitor and charts, changes replay dates, reveals the next market outcome and exports the experiment. It then stops that server, starts the dedicated offline viewer with an empty database and nonexistent archive/model paths, imports, reloads and repeats replay at 390 px. External browser requests are blocked. The result server rejects launches.

```bash
.venv/bin/ruff check .
.venv/bin/pytest
npm run build
# Optional browser dependency and locally installed Chromium
uv pip install --python .venv/bin/python playwright
.venv/bin/python scripts/tests/trading_lab_browser.py --screenshots /tmp/marketgpt-screens
# On an environment with PyTorch, Transformers 4.55.4 and PEFT 0.17.1
.venv/bin/python scripts/tests/adapter_isolation.py
```

| Evidence | Validation |
|---|---|
| Historical data | Rebuilt all three chronological splits and checked them with the actual pinned Qwen tokenizer. Verified 1,232 SPY bars and both deterministic accounts over 75 validation sessions. |
| Software-only performance | One 20-session synthetic run including creation took 0.165 s, with 80 scripted generation calls and about 95 MiB peak process RSS. These timings describe CPU orchestration with trivial scripted responses. |
| Adapter isolation | Tiny randomly initialized CPU Qwen3 with real PEFT. The original logits matched a standalone base, changed with the adapter active and returned exactly on disabling it again. |
| Full-size inference and training | Academic hardware and the team's trained adapter are required. No empirical Qwen3-8B performance or profitability is reported here. |

[Synthetic validation screenshots](screens/trading-lab/)
