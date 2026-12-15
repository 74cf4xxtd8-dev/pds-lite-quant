"""Defense First (DF) rule reproduction against the author's V3 DF sleeve (research only).

Goal: find which concrete rule reproduces the 115 monthly DF sleeves recovered from the
author's public V3 history (pm/reports/2026-12_원작자V3_DF역산.csv).  This script never
touches run_pipeline.py, docs/data or any lock; it only reads public prices and writes a report.

Published rule (Carlson, "Defense First", SSRN 5334772, summary by CXO Advisory):
  assets TLT, GLD, DBC, UUP; score = equal-weight mean of 1, 3, 6, 12-month momentum;
  rank -> 40/30/20/10 %; an asset whose momentum is below the 90-day T-bill is replaced by SPY;
  monthly rebalance.  The author's variant "DF_USDU" is assumed to use PDBC and USDU.

The unknowns tested as a grid:
  * tickers   : PDBC/USDU (author universe) vs DBC/UUP (paper)
  * score     : mean(r1,r3,r6,r12) on month-end closes | 13612W | trading-day windows 21/63/126/252
  * hurdle    : BIL same score | BIL 3-month return | DTB3 yield variants | zero
  * compare   : score > hurdle vs score >= hurdle (ties are unlikely; reported anyway)

Usage
  CI (network):   python research/df/df_reproduce.py --fetch --out research-out
  local (offline): python research/df/df_reproduce.py --monthly research-out/monthly_closes.csv \
                     --dtb3 research-out/dtb3_monthly.csv --out /tmp/df
"""
from __future__ import annotations

import argparse
import io
import itertools
import json
import pathlib
import sys
import urllib.request

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
TARGET_CSV = ROOT / "pm" / "reports" / "2026-12_원작자V3_DF역산.csv"
TICKERS = ["TLT", "GLD", "PDBC", "DBC", "USDU", "UUP", "SPY", "BIL", "SHY"]
START = "2015-01-01"
WEIGHTS = [0.4, 0.3, 0.2, 0.1]
DTB3_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTB3"


# ── data ────────────────────────────────────────────────────────────────────
def fetch_daily() -> pd.DataFrame:
    import yfinance as yf
    raw = yf.download(TICKERS, start=START, auto_adjust=True, progress=False, threads=False,
                      group_by="column")
    px = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw
    px = px[TICKERS].sort_index()
    px.index = pd.to_datetime(px.index).tz_localize(None)
    return px.dropna(how="all")


def fetch_dtb3() -> pd.Series:
    req = urllib.request.Request(DTB3_URL, headers={"User-Agent": "pds-lite-research/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = pd.read_csv(io.BytesIO(r.read()))
    d.columns = ["date", "DTB3"]
    d["date"] = pd.to_datetime(d["date"])
    s = pd.to_numeric(d["DTB3"], errors="coerce").dropna()
    s.index = d.loc[s.index, "date"]
    return s / 100.0                      # annual yield, decimal


def month_end(px: pd.DataFrame) -> pd.DataFrame:
    """Last available close in each calendar month (index = 'YYYY-MM')."""
    m = px.groupby(px.index.to_period("M")).last()
    m.index = m.index.astype(str)
    return m


# ── scores ──────────────────────────────────────────────────────────────────
def score_monthly(m: pd.DataFrame, kind: str) -> pd.DataFrame:
    r = {k: m / m.shift(k) - 1 for k in (1, 3, 6, 12)}
    if kind == "avg1361":
        return (r[1] + r[3] + r[6] + r[12]) / 4
    if kind == "13612W":
        return (12 * r[1] + 4 * r[3] + 2 * r[6] + r[12]) / 4
    if kind == "avg361":            # sanity alternatives
        return (r[3] + r[6] + r[12]) / 3
    if kind == "r12":
        return r[12]
    raise ValueError(kind)


def score_daily(px: pd.DataFrame, months: list[str]) -> pd.DataFrame:
    """Mean of 21/63/126/252 trading-day returns, measured at each month's last session."""
    out = {}
    g = px.groupby(px.index.to_period("M"))
    last_idx = {str(p): idx.max() for p, idx in g.groups.items()}
    pos = {d: i for i, d in enumerate(px.index)}
    for mth in months:
        if mth not in last_idx:
            continue
        i = pos[last_idx[mth]]
        if i < 252:
            continue
        rows = [px.iloc[i] / px.iloc[i - n] - 1 for n in (21, 63, 126, 252)]
        out[mth] = sum(rows) / 4
    return pd.DataFrame(out).T


def hurdle_series(kind: str, score: pd.DataFrame, m: pd.DataFrame, dtb3m: pd.DataFrame | None
                  ) -> pd.Series:
    if kind == "BIL_same":
        return score["BIL"]
    if kind == "BIL_r3":
        return m["BIL"] / m["BIL"].shift(3) - 1
    if kind == "SHY_same":
        return score["SHY"]
    if kind == "zero":
        return pd.Series(0.0, index=score.index)
    if dtb3m is None:
        return pd.Series(np.nan, index=score.index)
    y_last, y_avg3 = dtb3m["last"], dtb3m["avg3"]
    if kind == "DTB3_q":            # 90-day return implied by the month-end yield
        return y_last / 4
    if kind == "DTB3_m":            # one-month return implied by the yield
        return y_last / 12
    if kind == "DTB3_avgH":         # same horizons as the score: mean(1,3,6,12)/12 years
        return y_last * (1 + 3 + 6 + 12) / 4 / 12
    if kind == "DTB3_q_avg3":       # trailing 3-month average yield, quarterly
        return y_avg3 / 4
    if kind == "DTB3_annual":       # raw annual yield (compare to score as if annual)
        return y_last
    raise ValueError(kind)


HURDLES = ["BIL_same", "BIL_r3", "SHY_same", "zero", "DTB3_q", "DTB3_m", "DTB3_avgH",
           "DTB3_q_avg3", "DTB3_annual"]


def allocate(score_row: pd.Series, hurdle: float, assets: list[str], strict: bool = True
             ) -> dict[str, float]:
    s = score_row[assets].astype(float)
    if s.isna().any() or pd.isna(hurdle):
        return {}
    order = s.sort_values(ascending=False).index.tolist()
    w = {a: 0.0 for a in assets}
    spy = 0.0
    for a, wt in zip(order, WEIGHTS):
        ok = s[a] > hurdle if strict else s[a] >= hurdle
        if ok:
            w[a] = wt
        else:
            spy += wt
    w["SPY"] = spy
    return w


def compare(target: pd.DataFrame, score: pd.DataFrame, hurdle: pd.Series, assets: list[str],
            strict: bool = True) -> tuple[int, int, list[str]]:
    """(matched months, compared months, mismatched months)."""
    names = ["TLT", "GLD", "PDBC", "USDU"]           # target columns (author naming)
    hit, n, miss = 0, 0, []
    for mth, row in target.iterrows():
        if mth not in score.index or mth not in hurdle.index:
            miss.append(f"{mth}(no data)")
            continue
        w = allocate(score.loc[mth], hurdle.loc[mth], assets, strict)
        if not w:
            miss.append(f"{mth}(nan)")
            continue
        n += 1
        got = [w[a] for a in assets] + [w["SPY"]]
        want = [row[c] for c in names] + [row["SPY_fallback"]]
        if np.allclose(got, want, atol=1e-9):
            hit += 1
        else:
            miss.append(mth)
    return hit, n, miss


def margins(target: pd.DataFrame, score: pd.DataFrame, hurdle: pd.Series, assets: list[str]
            ) -> pd.DataFrame:
    """Per month: the closest gap between adjacent ranks and between any score and the hurdle.
    Small gaps explain mismatches caused by data-source differences rather than the rule."""
    rows = []
    for mth in target.index:
        if mth not in score.index:
            continue
        s = score.loc[mth, assets].astype(float).sort_values(ascending=False)
        h = hurdle.get(mth, np.nan)
        rows.append({"month": mth,
                     "min_rank_gap": float(np.min(-np.diff(s.values))),
                     "min_hurdle_gap": float(np.min(np.abs(s.values - h))) if pd.notna(h) else np.nan,
                     **{f"s_{a}": float(s[a]) for a in assets}, "hurdle": h})
    return pd.DataFrame(rows).set_index("month")


# ── main ────────────────────────────────────────────────────────────────────
def run(px: pd.DataFrame | None, m: pd.DataFrame, dtb3m: pd.DataFrame | None, out: pathlib.Path
        ) -> dict:
    target = pd.read_csv(TARGET_CSV, dtype={"signal_month": str}).set_index("signal_month")
    months = list(m.index)
    scores = {k: score_monthly(m, k) for k in ("avg1361", "13612W", "avg361", "r12")}
    if px is not None:
        scores["daily_21_63_126_252"] = score_daily(px, months)
    sets = {"PDBC_USDU": ["TLT", "GLD", "PDBC", "USDU"], "DBC_UUP": ["TLT", "GLD", "DBC", "UUP"]}
    results = []
    for (sk, sc), hk, (tk, assets), strict in itertools.product(
            scores.items(), HURDLES, sets.items(), (True, False)):
        h = hurdle_series(hk, sc, m.loc[sc.index] if sk.startswith("daily") else m, dtb3m)
        if h.isna().all():
            continue
        h = h.reindex(sc.index)
        hit, n, miss = compare(target, sc, h, assets, strict)
        results.append({"score": sk, "hurdle": hk, "tickers": tk, "strict": strict,
                        "match": hit, "compared": n, "first_misses": miss[:12]})
    res = pd.DataFrame(results).sort_values(["match", "strict"], ascending=False)
    out.mkdir(parents=True, exist_ok=True)
    res.to_csv(out / "grid.csv", index=False)
    best = res.iloc[0]
    sc = scores[best["score"]]
    assets = sets[best["tickers"]]
    h = hurdle_series(best["hurdle"], sc, m.loc[sc.index] if best["score"].startswith("daily") else m,
                      dtb3m).reindex(sc.index)
    mg = margins(target, sc, h, assets)
    mg.to_csv(out / "best_margins.csv")
    summary = {"best": {k: (v if not isinstance(v, (np.integer, np.bool_)) else v.item())
                        for k, v in best.to_dict().items()},
               "top10": res.head(10)[["score", "hurdle", "tickers", "strict", "match", "compared"]]
               .to_dict(orient="records"),
               "target_months": len(target),
               "price_last": str(m.index[-1])}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")
    return summary


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--monthly")
    ap.add_argument("--dtb3")
    ap.add_argument("--out", default="research-out")
    a = ap.parse_args(argv)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    px = None
    if a.fetch:
        px = fetch_daily()
        m = month_end(px)
        try:
            y = fetch_dtb3()
            ym = y.groupby(y.index.to_period("M"))
            dtb3m = pd.DataFrame({"last": ym.last(), "mean": ym.mean()})
            dtb3m.index = dtb3m.index.astype(str)
            dtb3m["avg3"] = dtb3m["mean"].rolling(3).mean()
        except Exception as e:  # noqa: BLE001
            print(f"::warning::DTB3 fetch failed: {e}")
            dtb3m = None
        m.round(6).to_csv(out / "monthly_closes.csv")
        if dtb3m is not None:
            dtb3m.round(6).to_csv(out / "dtb3_monthly.csv")
    else:
        m = pd.read_csv(a.monthly, dtype={0: str}, index_col=0)
        dtb3m = pd.read_csv(a.dtb3, dtype={0: str}, index_col=0) if a.dtb3 else None
    s = run(px, m, dtb3m, out)
    print(json.dumps(s, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
