"""Frozen fixed-input assessment and paired Trading Lab replay with recoverable phase barriers."""
import argparse
import csv
import json
import os
import time
from pathlib import Path

from marketgpt_eval import lab
from marketgpt_eval.tape import digest, tape

from .data import read, save, verified
from .runtime import VARIANTS, assess, configuration, frozen_manifest, identity, infer


def evaluate(output,baseline=False):
    cfg=configuration()
    manifest=read(cfg.dataset/"manifest.json") if baseline else frozen_manifest(cfg)
    split="validation" if baseline else "test"
    rows=verified(cfg.dataset,split)
    feed=tape("archive")
    if digest(feed.model_dump(mode="json"))!=manifest["archive_sha"]:
        raise ValueError("Evaluation archive differs from frozen dataset")
    variants=("original",) if baseline else VARIANTS
    frozen=dict(models=[identity(v) for v in variants],dataset=digest(manifest),split=split,
                code=lab.subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip())
    output.mkdir(parents=True,exist_ok=True)
    path=output/"protocol.json"
    if path.exists() and read(path)!=frozen:
        raise ValueError("Protocol changed; use a new experiment directory")
    save(path,frozen)
    fixed=output/"fixed"
    fixed.mkdir(exist_ok=True)
    bars={str(b.session):feed.bars[i+1] for i,b in enumerate(feed.bars[:-1])}
    records=[]
    for row in rows:
        day=row["session"]
        actual=bars[day]
        for v in variants:
            path=fixed/f"{day}-{v}.json"
            if not path.exists():
                started=time.monotonic()
                r=dict(day=day,variant=v,context=row["context"],snapshot=row["snapshot_id"],
                       observed="up" if actual.close>actual.open else "down" if actual.close<actual.open else "flat")
                try:
                    r["raw"]=infer(row["context"],v)
                    r.update(assess(r["raw"],row["context"]))
                except (OSError,ValueError,RuntimeError) as exc:
                    r["error"]=str(exc)
                r["latency_s"]=time.monotonic()-started
                save(path,r)
            records.append(read(path))
    summary={}
    for v in variants:
        group=[r for r in records if r["variant"]==v]
        scores={k:sum(bool(r.get(k)) for r in group)/len(group)
                for k in ("json","schema","coherent","grounded_ids","risk_present","error")}
        predicted=[r for r in group if "direction" in r]
        scores["directional_accuracy"]=sum(r["direction"]==r["observed"] for r in predicted)/len(predicted) if predicted else None
        scores["count"]=len(group)
        summary[v]=scores
    save(output/"fixed-summary.json",summary)
    with (output/"fixed.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=["day","variant","observed","direction","schema","latency_s","error"],extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)
    if baseline:
        return
    os.environ["MARKETGPT_LAB_DB"]=str(output.resolve()/"paired.sqlite3")
    os.environ["MARKETGPT_APPROVED_MODELS"]=" ".join(manifest["protocol"].get("approved_models",[]))
    path=output/"pair.json"
    ids=read(path) if path.exists() else {}
    for v in variants:
        if v not in ids:
            ids[v]=lab.create(lab.Config(kind="archive",variant=v,start=rows[0]["session"],end=actual.session))
            save(path,ids)
    while True:
        reports={v:lab.inspect(ids[v]) for v in variants}
        save(output/"portfolio.json",reports)
        if any(r["status"]=="failed" for r in reports.values()):
            raise ValueError("Paired replay stopped; inspect portfolio.json for the failed decision")
        if all(r["status"]=="completed" for r in reports.values()):
            break
        counts={v:sum(len(e) for e in r["journal"].values()) for v,r in reports.items()}
        for v in variants:
            if counts[v]==min(counts.values()):
                lab.advance(ids[v])


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--baseline",action="store_true")
    args=p.parse_args()
    evaluate(args.output,args.baseline)
