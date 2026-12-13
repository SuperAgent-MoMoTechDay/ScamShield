import argparse
import hashlib
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from .ai import ai_cases, score_ai

ROOT = Path(__file__).resolve().parents[1]


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def evaluate(client, case, scorer):
    group, name, path, body, target = case
    row = dict(group=group, case=name, path=path, input_sha256=digest(body), target=target,
               status=None, passed=False)
    start = time.perf_counter()
    try:
        response = client.get(path, params=body) if group == "market" else client.post(path, json=body)
        row["status"] = response.status_code
        row["ms"] = round((time.perf_counter() - start) * 1000, 2)
        if response.status_code != target.get("status", 200):
            row["error"] = "unexpected_status"
            return row
        row.update(scorer(group, response.json(), target))
        row["passed"] = bool(row["checks"]) and all(row["checks"].values())
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
        row["error"] = type(exc).__name__
    return row


def score_market(group, data, target):
    series = data["chart_series"]
    dates = [r["date"] for r in series]
    checks = {
        "market": data["source"] == "market", "symbol": data["symbol"] == target["symbol"],
        "coverage": len(dates) == 30 and dates == sorted(set(dates)) and dates[-1] == data["as_of_date"],
        "prices": all(0 < r["low"] <= min(r["open"], r["close"]) <= max(r["open"], r["close"]) <= r["high"]
                      and r["volume"] >= 0 for r in series),
    }
    return {"source": data["source"], "as_of": data["as_of_date"], "series_sha256": digest(series), "checks": checks}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", choices=["ai", "core", "market"])
    parser.add_argument("--url", default="http://127.0.0.1:18764")
    parser.add_argument("--out", type=Path, default=ROOT / "evalution" / "runs")
    args = parser.parse_args()
    if args.suite == "ai":
        cases, scorer = list(ai_cases()), score_ai
    elif args.suite == "market":
        cases = [("market", s, f"/api/stock/{s}/chart", {"days": 30}, {"symbol": s})
                 for s in ["FPT", "VCB", "HPG", "VNM", "MWG"]]
        scorer = score_market
    else:
        from .core import core_cases, score_core
        cases, scorer = list(core_cases()), score_core
    started = datetime.now(timezone.utc)
    args.out.mkdir(parents=True, exist_ok=True)
    dest = args.out / f"{args.suite}-{started:%Y%m%dT%H%M%SZ}.json"
    result = {"suite": args.suite, "utc": started.isoformat(), "host": httpx.URL(args.url).host,
              "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
              "planned": len(cases), "rows": []}
    if args.suite == "core":
        from .core import GOLD, STOCK
        sources = [GOLD, STOCK, STOCK.with_name("vn50_quant.json"), ROOT / "tests/test_fraud_rules.py"]
        result["sha256"] = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                            for path in sources}
    print(dest, flush=True)
    with httpx.Client(base_url=args.url, timeout=135, trust_env=False) as client:
        for case in cases:
            row = evaluate(client, case, scorer)
            result["rows"].append(row)
            print(row["case"], row["status"], row["passed"], row.get("ms"), flush=True)
            dest.write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    return int(not all(r["passed"] for r in result["rows"]))


if __name__ == "__main__":
    raise SystemExit(main())
