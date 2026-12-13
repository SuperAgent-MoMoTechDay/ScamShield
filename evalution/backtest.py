"""Offline replay of the production historical VaR estimator, separate from HTTP."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from backend.stock.quant.risk import compute_historical_var_cvar

from .core import STOCK, stock_prices


def predict(daily, test_dates):
    rows = []
    baseline = None
    for date in test_dates:
        history = daily.loc[daily.index < date].dropna()
        if len(history) < 252:
            raise ValueError("Insufficient training observations")
        var, _ = compute_historical_var_cvar(history, confidence=.95)
        if baseline is None:
            baseline = var
        loss = -daily.loc[date] * 100
        rows.append((date, history.index[-1], len(history), loss, -var, -baseline))
    return pd.DataFrame(rows, columns=["date", "cutoff", "n", "loss_pct", "var_pct", "fixed_pct"])


def interval(daily_means):
    # Resample whole trading days in blocks, keeping cross-symbol dependence.
    generator = np.random.default_rng(42)
    n = len(daily_means)
    starts = generator.integers(0, n, (2000, (n + 9) // 10))
    indices = (starts[:, :, None] + np.arange(10)).reshape(2000, -1)[:, :n] % n
    means = daily_means.to_numpy()[indices].mean(axis=1)
    return np.quantile(means, [.025, .975]).tolist()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("evalution/runs"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    _, returns = stock_prices()
    dates = returns.index[-252:]
    if returns.loc[dates].isna().any().any():
        raise ValueError("Test window requires synchronous returns")
    panel = pd.concat([predict(returns[s], dates).assign(symbol=s) for s in returns.columns.drop("VNINDEX")])
    stats = {"sha256": hashlib.sha256(STOCK.read_bytes()).hexdigest(), "n": len(panel),
             "start": str(dates[0].date()), "end": str(dates[-1].date())}
    for key in ("fixed", "var"):
        gap = panel.loss_pct - panel[key + "_pct"]
        panel[key + "_breach"] = gap > 1e-10
        panel[key + "_pinball_bp"] = np.maximum(.95 * gap, -.05 * gap) * 100
        breaches = panel[key + "_breach"]
        stats[key] = {"breaches": int(breaches.sum()), "rate": float(breaches.mean()),
                      "rate_ci95": interval(breaches.groupby(panel.date).mean()),
                      "pinball_bp": float(panel[key + "_pinball_bp"].mean())}
    delta = panel.var_pinball_bp - panel.fixed_pinball_bp
    stats["delta_pinball_bp_ci95"] = interval(delta.groupby(panel.date).mean())
    stats["symbols_improved"] = int((delta.groupby(panel.symbol).mean() < 0).sum())
    panel.groupby("symbol").agg(
        observations=("date", "size"), breaches=("var_breach", "sum"), fixed_breaches=("fixed_breach", "sum"),
        pinball_bp=("var_pinball_bp", "mean"), fixed_pinball_bp=("fixed_pinball_bp", "mean")
    ).to_csv(args.out / "by_symbol.csv", float_format="%.6f")
    panel.to_csv(args.out / "forecasts.csv.gz", index=False, float_format="%.9f",
                 compression={"method": "gzip", "mtime": 0})
    (args.out / "backtest.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
