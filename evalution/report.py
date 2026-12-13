"""Render one explicitly selected run per suite. Never merge retries."""
import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median


def classification(pairs):
    tp = fp = fn = tn = 0
    for expected, actual in pairs:
        tp += len(expected & actual)
        fp += len(actual - expected)
        fn += len(expected - actual)
        tn += int(not expected and not actual)
    return dict(tp=tp, fp=fp, fn=fn, empty_match=tn,
                precision=tp / (tp + fp) if tp + fp else None,
                recall=tp / (tp + fn) if tp + fn else None,
                f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None)


def quantile_stats(rows, key):
    errors = [r["target"]["loss"] - r[key] for r in rows]
    return {"n": len(rows), "breaches": sum(e > 1e-12 for e in errors),
            "pinball_bp": mean(max(.95 * e, -.05 * e) for e in errors) * 10000}


def summarize(runs):
    grouped = defaultdict(list)
    if len({r["suite"] for r in runs}) != len(runs):
        raise ValueError("Select only one file per suite")
    if len({(r["revision"], r["host"]) for r in runs}) != 1:
        raise ValueError("Different API hosts or client revisions")
    for run in runs:
        rows = run["rows"]
        if len({(r["group"], r["case"]) for r in rows}) != len(rows) or len(rows) != run["planned"]:
            raise ValueError("Duplicate or incomplete run")
        for row in rows:
            grouped[row["group"]].append(row)
    stats = {"groups": {}, "failures": [], "requests": sum(map(len, grouped.values()))}
    for group, rows in grouped.items():
        times = sorted(r["ms"] for r in rows if "ms" in r)
        stats["groups"][group] = {
            "n": len(rows), "passed": sum(r["passed"] for r in rows),
            "http": dict(Counter(str(r["status"]) for r in rows)),
            "p50": median(times) if times else None,
            "p95": times[math.ceil(.95 * len(times)) - 1] if times else None}
        for r in rows:
            if not r["passed"]:
                failed = [k for k, ok in r.get("checks", {}).items() if not ok]
                stats["failures"].append([group, r["case"], r.get("error", ", ".join(failed))])
        valid = [r for r in rows if "checks" in r]
        if group == "rules":
            stats["rules"] = classification((set(r["target"]["rules"]), set(r["rules"])) for r in valid)
        if group == "stock":
            stats["stock"] = {"correct": sum(r["checks"][k] for r in valid for k in r["target"]["metrics"]),
                              "total": sum(len(r["target"]["metrics"]) for r in rows)}
        if group == "gold":
            stats["gold"] = {}
            for code in ("sjc", "pnj-ring"):
                series = [r for r in rows if r["target"]["product"] == code]
                if not series or not all(r["passed"] and r.get("sim_var") is not None for r in series):
                    continue
                first = series[0]["var"]
                forecasts = [dict(r, baseline=first) for r in series]
                stats["gold"][code] = {key: quantile_stats(forecasts, key) for key in ("baseline", "var", "sim_var")}
                stats["gold"][code]["period"] = [series[0]["target"]["next_date"], series[-1]["target"]["next_date"]]
        if group == "market":
            stats["market"] = {r["case"]: [r["source"], r["as_of"]] for r in valid}
        if group == "text":
            stats["text"] = {
                "models": dict(Counter(r["model"] for r in valid)),
                "fields": sum(sum(r["fields_correct"].values()) for r in valid),
                "total": sum(len(r["target"]["fields"]) for r in rows),
                "alerts": classification(({1} if r["target"]["alert"] else set(),
                                           {1} if r["alert"] else set()) for r in valid),
                "missed_fields": [[r["case"], k] for r in valid for k, v in r["fields_correct"].items() if not v]}
        if group == "venture":
            stats["venture"] = {r["case"]: [r["label"], r["blocked"], r["source"]] for r in valid}
    return stats


def fmt(value):
    return "—" if value is None else f"{value:.3f}"


def render(stats, paths):
    lines = ["# ScamShield · Kết quả HTTP", "",
             f'{stats["requests"]} yêu cầu, {len(stats["failures"])} ca không đạt tiêu chí. '
             'Nhóm invalid yêu cầu API từ chối đầu vào.', "",
             "| Nhóm | Đạt / tổng | HTTP × số lần | p50 ms | p95 ms |",
             "|---|---:|---|---:|---:|"]
    for group, g in stats["groups"].items():
        codes = ", ".join(f"{s} × {n}" for s, n in g["http"].items())
        lines.append(f'| {group} | {g["passed"]}/{g["n"]} | {codes} | {fmt(g["p50"])} | {fmt(g["p95"])} |')
    if "stock" in stats:
        stock = stats["stock"]
        lines += ["", "## Cổ phiếu", "", f'{stock["correct"]}/{stock["total"]} giá trị khớp phép tính độc lập từ OHLCV.']
    if "market" in stats:
        lines += [""] + [f"- {k} · {src} · {day}" for k, (src, day) in stats["market"].items()]
    if "backtest" in stats:
        b = stats["backtest"]
        fixed, var = b["fixed"], b["var"]
        change = 1 - var["pinball_bp"] / fixed["pinball_bp"]
        low, high = b["delta_pinball_bp_ci95"]
        lines += ["", "## VaR cổ phiếu · chạy trực tiếp hàm Python, tách khỏi HTTP", "",
                  f'{b["n"]:,} dự báo một phiên từ {b["start"]} đến {b["end"]}. '
                  f'Pinball loss giảm {change:.2%} so với ngưỡng cố định. '
                  f'{b["symbols_improved"]}/50 mã có mức lỗi thấp hơn.', "",
                  "| VaR 95% | Vượt ngưỡng | Tỷ lệ | Khoảng bootstrap 95% | Pinball loss (bp) |",
                  "|---|---:|---:|---:|---:|"]
        for name, item in [("Cố định", fixed), ("Mở rộng", var)]:
            a, z = item["rate_ci95"]
            lines.append(f'| {name} | {item["breaches"]} | {item["rate"]:.2%} | {a:.2%} – {z:.2%} | {item["pinball_bp"]:.3f} |')
        lines += ["", f"Khoảng bootstrap 95% của chênh lệch lỗi mở rộng trừ cố định là [{low:.3f}, {high:.3f}] bp.",
                  "", "[Theo mã](by_symbol.csv) · [Dự báo từng phiên](forecasts.csv.gz) · [Tổng hợp](backtest.json)"]
    if "gold" in stats:
        lines += ["", "## Kiểm định ngoài mẫu theo thời gian · VaR 95% sau spread", "",
                  "| Sản phẩm | Kỳ kiểm định | Phương pháp | Vượt VaR | Tỷ lệ | Pinball loss (bp) |",
                  "|---|---|---|---:|---:|---:|"]
        for code, result in stats["gold"].items():
            for key, label in [("baseline", "Cố định"), ("var", "Lịch sử mở rộng"), ("sim_var", "Monte Carlo")]:
                g = result[key]
                lines.append(f'| {code} | {" → ".join(result["period"])} | {label} | {g["breaches"]}/{g["n"]} | '
                             f'{g["breaches"]/g["n"]:.2%} | {fmt(g["pinball_bp"])} |')
        lines += ["", "Mục tiêu danh nghĩa là 5% vượt ngưỡng. Pinball loss thấp hơn tốt hơn. "
                  "Chỉ hiển thị chuỗi đủ dự báo và qua kiểm tra số học."]
    if "rules" in stats or "text" in stats:
        lines += ["", "## Cảnh báo trên dữ liệu giả lập", "",
                  "| Phạm vi | TP | FP | FN | Precision | Recall | F1 |", "|---|---:|---:|---:|---:|---:|---:|"]
        for name, g in [("Tập mã luật", stats.get("rules")), ("Cảnh báo mục tiêu", stats.get("text", {}).get("alerts"))]:
            if g:
                lines.append(f'| {name} | {g["tp"]} | {g["fp"]} | {g["fn"]} | {fmt(g["precision"])} | '
                             f'{fmt(g["recall"])} | {fmt(g["f1"])} |')
        lines += ["", "F1 tính trên phản hồi chấm được. Bảng HTTP tính cả lỗi và timeout."]
    if "text" in stats:
        t = stats["text"]
        lines += ["", f'Trích xuất đúng {t["fields"]}/{t["total"]} trường. Model do API báo {t["models"]}.']
        lines += [f"- {case} sai trường {field}" for case, field in t["missed_fields"]]
    if "venture" in stats:
        lines += ["", "## Venture Advisor", "", "| Nhãn kỳ vọng | Dự đoán | Chặn | Nguồn |", "|---|---|---|---|"]
        lines += [f"| {case} | {label} | {blocked} | {source} |"
                  for case, (label, blocked, source) in stats["venture"].items()]
    if stats["failures"]:
        lines += ["", "## Ca cần xem lại", ""] + ["- " + " · ".join(f) for f in stats["failures"]]
    lines += ["", "## Bằng chứng", ""] + [f"- [{p.name}]({p.name})" for p in paths]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args()
    runs = [json.loads(p.read_text()) for p in args.files]
    stats = summarize(runs)
    folder = args.files[0].parent
    if any(p.parent != folder for p in args.files):
        parser.error("Keep selected files together")
    backtest = folder / "backtest.json"
    if backtest.exists() and "stock" in stats:
        data = json.loads(backtest.read_text())
        core = next(r for r in runs if r["suite"] == "core")
        if core["sha256"]["backend/stock/data/vn50_ohlcv.parquet"] != data["sha256"]:
            parser.error("Backtest and API reference snapshots differ")
        stats["backtest"] = data
    (folder / "summary.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n")
    (folder / "REPORT.md").write_text(render(stats, args.files))


if __name__ == "__main__":
    main()
