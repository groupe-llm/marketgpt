"""Markdown comparison of exported Trading Lab runs (e.g. the low vs high training profiles).

Without arguments, reads data/training/sync/bundles (written by scripts/sync-server.ps1):
    .venv\\Scripts\\python.exe scripts\\compare-runs.py
    .venv\\Scripts\\python.exe scripts\\compare-runs.py a.json b.json --output results.md
"""

import argparse
import json
from pathlib import Path

STRATEGIES = ("specialized", "original", "teacher", "passive")


def load(path):
    bundle = json.loads(Path(path).read_text(encoding="utf-8"))
    return json.loads(bundle["payload"]) if "payload" in bundle else bundle


def pct(v):
    return "–" if v is None else f"{v * 100:+.2f} %"


def num(v, fmt="{:.3f}"):
    return "–" if v is None else fmt.format(v)


def table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(map(str, r)) + " |" for r in rows])


def label(run):
    cfg = ((run["manifest"].get("training") or {}).get("config")) or {}
    return f"{Path(cfg.get('output', '?')).name} · {run['id'][:8]}"


def report(runs):
    out = ["# Trading Lab comparison", ""]
    rows = []
    for r in runs:
        m, t = r["manifest"], r["manifest"].get("training") or {}
        cfg = t.get("config") or {}
        rows.append(
            [
                label(r),
                f"{m['dates'][0]} → {m['dates'][-1]}",
                len(r["days"]),
                cfg.get("rank", "–"),
                cfg.get("nf4", "–"),
                cfg.get("max_length", "–"),
                num(t.get("training_loss")),
                num((t.get("validation") or {}).get("eval_loss")),
                num(t.get("elapsed_s") and t["elapsed_s"] / 60, "{:.0f} min"),
                num(t.get("peak_bytes") and t["peak_bytes"] / 2**30, "{:.1f} GiB"),
            ]
        )
    out += [
        "## Runs and training",
        "",
        table(
            [
                "Run",
                "Test window",
                "Sessions",
                "LoRA rank",
                "NF4",
                "Max len",
                "Train loss",
                "Eval loss",
                "Training",
                "Peak GPU",
            ],
            rows,
        ),
        "",
        "## Portfolio",
        "",
    ]
    rows = []
    for r in runs:
        for s in STRATEGIES:
            x = r["metrics"].get(s)
            if x:
                rows.append(
                    [
                        label(r),
                        s,
                        pct(x["total_return"]),
                        pct(x["excess"]),
                        pct(x["max_drawdown"]),
                        num(x["sharpe"], "{:.2f}"),
                        x.get("transactions", "–"),
                        num(x["total_costs"], "{:.2f}"),
                        num(x.get("average_exposure"), "{:.0%}"),
                    ]
                )
    out += [
        table(
            [
                "Run",
                "Strategy",
                "Return",
                "vs SPY",
                "Max drawdown",
                "Sharpe",
                "Trades",
                "Costs ($)",
                "Avg exposure",
            ],
            rows,
        ),
        "",
        "## Model outputs",
        "",
    ]
    rows = []
    for r in runs:
        for v, x in r["intelligence"].items():
            rows.append(
                [
                    label(r),
                    v,
                    num(x.get("adherence"), "{:.0%}"),
                    num(x.get("fallback_rate"), "{:.0%}"),
                    num(x.get("accuracy"), "{:.0%}"),
                    num(x.get("coverage"), "{:.0%}"),
                    num(x.get("latency"), "{:.1f} s"),
                ]
            )
    out += [
        table(
            [
                "Run",
                "Model",
                "Valid output",
                "Fallback (HOLD)",
                "Direction accuracy",
                "Coverage",
                "Latency",
            ],
            rows,
        ),
        "",
        "`original` is the same base model in every run: its numbers should match across runs and "
        "act as a control. Returns are USD with cash dividends, after fees and slippage.",
    ]
    return "\n".join(out) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("bundles", nargs="*", type=Path)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    files = args.bundles or sorted(Path("data/training/sync/bundles").glob("*.json"))
    if not files:
        raise SystemExit("No bundles: run scripts\\sync-server.ps1 first or pass bundle files")
    runs = sorted((load(f) for f in files), key=lambda r: r.get("created", ""))
    text = report(runs)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
        print(f"Wrote {args.output}")
    else:
        print(text)


if __name__ == "__main__":
    main()
