"""IRP substitutes for the author's V3 Defense First (DF) sleeve (research only, not for merge).

Question: in the Korean IRP accounts the DF assets PDBC and USDU cannot be bought, so the
candidates are PDBC -> 411060 (ACE KRX금현물) and USDU -> 329750 (TIGER 미국달러단기채권액티브).
How far do the substitutes drift from the originals, measured in KRW (the IRP's currency)?

This script never touches run_pipeline.py, docs/data or any lock.  It reads public prices only.

Parts
  A. pair comparison, monthly returns in KRW over the months both exist:
       PDBC*USDKRW vs 411060, USDU*USDKRW vs 329750, and the stand-ins used to extend the
       substitutes back before they listed (GLD*USDKRW for 411060, BIL*USDKRW for 329750).
  B. DF sleeve, held month by month with the author's recovered weights
     (pm/reports/2026-12_원작자V3_DF역산.csv, signal month t -> held in month t+1):
       orig_usd   : TLT/GLD/PDBC/USDU/SPY in USD
       orig_krw   : the same in KRW (US ETF * USDKRW)
       irp_proxy  : PDBC leg -> 411060, USDU leg -> 329750 (stand-ins before listing); the other
                    legs stay as orig_krw so only the two substitutions are measured.
     The V3 portfolio holds DF at 15%, so the V3-level gap is 0.15 x the sleeve gap.
  C. sanity: the DF rule recomputed from prices still matches the CSV (count of equal months).

Usage
  CI (network):    python research/df_irp/irp_proxy_compare.py --fetch --out research-out
  local (offline): python research/df_irp/irp_proxy_compare.py --monthly research-out/monthly_px.csv --out /tmp/x
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
TARGET_CSV = ROOT / "pm" / "reports" / "2026-12_원작자V3_DF역산.csv"
US = ["TLT", "GLD", "PDBC", "USDU", "SPY", "BIL"]
KR = ["411060.KS", "329750.KS"]
FX = "KRW=X"
START = "2015-01-01"
DF_ASSETS = ["TLT", "GLD", "PDBC", "USDU"]
LISTED = {"411060": "2021-12", "329750": "2019-07"}     # listing month (first full month after)


# ── data ────────────────────────────────────────────────────────────────────
def fetch_monthly() -> pd.DataFrame:
    import yfinance as yf
    cols = {}
    for adj in (True, False):
        raw = yf.download(US + KR + [FX], start=START, auto_adjust=adj, progress=False,
                          threads=False, group_by="column")
        px = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw
        px.index = pd.to_datetime(px.index).tz_localize(None)
        if adj:
            for t in US + KR + [FX]:
                cols[t] = px[t]
        else:                      # unadjusted KR closes: shows whether Yahoo adjusts distributions
            for t in KR:
                cols[t + "_raw"] = px[t]
    daily = pd.DataFrame(cols).sort_index()
    m = daily.groupby(daily.index.to_period("M")).last()      # last valid value in each month
    m = m[m.index < pd.Timestamp.today().to_period("M")]        # drop the unfinished month
    m.index = m.index.astype(str)
    m = m.rename(columns={"411060.KS": "411060", "329750.KS": "329750", "KRW=X": "USDKRW",
                          "411060.KS_raw": "411060_raw", "329750.KS_raw": "329750_raw"})
    return m


# ── helpers ─────────────────────────────────────────────────────────────────
def stats(a: pd.Series, b: pd.Series) -> dict:
    """a = original (KRW), b = substitute; monthly simple returns on common months."""
    d = pd.concat([a, b], axis=1).dropna()
    if len(d) < 3:
        return {"months": int(len(d))}
    x, y = d.iloc[:, 0], d.iloc[:, 1]
    diff = y - x
    return {
        "months": int(len(d)), "from": d.index[0], "to": d.index[-1],
        "corr": round(float(x.corr(y)), 3),
        "te_ann_pct": round(float(diff.std() * np.sqrt(12) * 100), 2),
        "mean_gap_ann_pct": round(float(diff.mean() * 12 * 100), 2),
        "same_sign_pct": round(float(((x > 0) == (y > 0)).mean() * 100), 1),
        "worst_month_gap_pct": round(float(diff.abs().max() * 100), 2),
        "worst_month": str(diff.abs().idxmax()),
        "cum_orig_pct": round(float(((1 + x).prod() - 1) * 100), 1),
        "cum_sub_pct": round(float(((1 + y).prod() - 1) * 100), 1),
        "vol_orig_ann_pct": round(float(x.std() * np.sqrt(12) * 100), 1),
        "vol_sub_ann_pct": round(float(y.std() * np.sqrt(12) * 100), 1),
    }


def by_year(a: pd.Series, b: pd.Series, name: str) -> pd.DataFrame:
    d = pd.concat([a, b], axis=1).dropna()
    d.columns = ["orig", "sub"]
    yr = d.index.str[:4]
    g = d.groupby(yr).apply(lambda z: pd.Series({
        "months": len(z), "orig_pct": ((1 + z["orig"]).prod() - 1) * 100,
        "sub_pct": ((1 + z["sub"]).prod() - 1) * 100}))
    g["gap_pctp"] = g["sub_pct"] - g["orig_pct"]
    g.insert(0, "pair", name)
    return g.round(2)


def perf(r: pd.Series) -> dict:
    r = r.dropna()
    nav = (1 + r).cumprod()
    yrs = len(r) / 12
    return {"months": int(len(r)), "cagr_pct": round(float((nav.iloc[-1] ** (1 / yrs) - 1) * 100), 2),
            "vol_ann_pct": round(float(r.std() * np.sqrt(12) * 100), 2),
            "mdd_pct": round(float((nav / nav.cummax() - 1).min() * 100), 2)}


def df_rule(m: pd.DataFrame) -> pd.DataFrame:
    r = {k: m / m.shift(k) - 1 for k in (1, 3, 6, 12)}
    s = (r[1] + r[3] + r[6] + r[12]) / 4
    out = {}
    for mth, row in s.iterrows():
        if row[DF_ASSETS + ["BIL"]].isna().any():
            continue
        w = dict.fromkeys(DF_ASSETS + ["SPY_fallback"], 0.0)
        for rank, a in enumerate(row[DF_ASSETS].sort_values(ascending=False).index):
            wt = [0.4, 0.3, 0.2, 0.1][rank]
            w[a if row[a] > row["BIL"] else "SPY_fallback"] += wt
        out[mth] = w
    return pd.DataFrame(out).T


# ── main analysis ───────────────────────────────────────────────────────────
def run(m: pd.DataFrame, out: pathlib.Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    ret = m.pct_change(fill_method=None)
    fx = ret["USDKRW"]
    krw = {t: (1 + ret[t]) * (1 + fx) - 1 for t in US}           # US ETF return in KRW
    res: dict = {"note": "monthly simple returns, KRW unless *_usd; te = tracking error"}

    # A. pairs
    pairs = {
        "PDBC_krw_vs_411060": (krw["PDBC"], ret["411060"]),
        "GLD_krw_vs_411060": (krw["GLD"], ret["411060"]),
        "PDBC_krw_vs_GLD_krw(standin, long)": (krw["PDBC"], krw["GLD"]),
        "USDU_krw_vs_329750": (krw["USDU"], ret["329750"]),
        "BIL_krw_vs_329750": (krw["BIL"], ret["329750"]),
        "USDU_krw_vs_BIL_krw(standin, long)": (krw["USDU"], krw["BIL"]),
        "USDU_usd_vs_USDKRW": (ret["USDU"], fx),
    }
    res["pairs"] = {k: stats(*v) for k, v in pairs.items()}
    yearly = pd.concat([by_year(*pairs[k], k) for k in
                        ("PDBC_krw_vs_411060", "USDU_krw_vs_329750",
                         "PDBC_krw_vs_GLD_krw(standin, long)", "USDU_krw_vs_BIL_krw(standin, long)")])
    yearly.to_csv(out / "pairs_by_year.csv")

    # distributions: does Yahoo's adjusted series differ from the raw one?
    for c in ("411060", "329750"):
        a, r_ = m[c].dropna(), m.get(c + "_raw", pd.Series(dtype=float)).dropna()
        if len(a) and len(r_):
            ga = a.iloc[-1] / a.iloc[0] - 1
            gr = r_.loc[a.index].iloc[-1] / r_.loc[a.index].iloc[0] - 1
            res[f"{c}_adjusted_vs_raw_cum_pct"] = [round(float(ga * 100), 2), round(float(gr * 100), 2)]

    # B. DF sleeve
    tgt = pd.read_csv(TARGET_CSV, dtype={"signal_month": str}).set_index("signal_month")
    months = list(ret.index)
    nxt = {months[i]: months[i + 1] for i in range(len(months) - 1)}
    sub_pdbc = ret["411060"].where(ret.index >= "2022-01", krw["GLD"])        # stand-in before listing
    sub_usdu = ret["329750"].where(ret.index >= "2019-08", krw["BIL"])
    legs = {
        "orig_usd": {"TLT": ret["TLT"], "GLD": ret["GLD"], "PDBC": ret["PDBC"], "USDU": ret["USDU"], "SPY_fallback": ret["SPY"]},
        "orig_krw": {"TLT": krw["TLT"], "GLD": krw["GLD"], "PDBC": krw["PDBC"], "USDU": krw["USDU"], "SPY_fallback": krw["SPY"]},
    }
    legs["irp_proxy"] = {**legs["orig_krw"], "PDBC": sub_pdbc, "USDU": sub_usdu}
    legs["irp_pdbc_only"] = {**legs["orig_krw"], "PDBC": sub_pdbc}
    legs["irp_usdu_only"] = {**legs["orig_krw"], "USDU": sub_usdu}
    legs["irp_proxy_standin_only"] = {**legs["orig_krw"], "PDBC": krw["GLD"], "USDU": krw["BIL"]}
    sleeve = {}
    for name, L in legs.items():
        vals = {}
        for sm, w in tgt.iterrows():
            hm = nxt.get(sm)
            if hm is None:
                continue
            v = sum(w[a] * L[a].get(hm, np.nan) for a in w.index if w[a] != 0)
            vals[hm] = v
        sleeve[name] = pd.Series(vals, dtype=float)
    S = pd.DataFrame(sleeve).dropna()
    S.round(6).to_csv(out / "df_sleeve_monthly.csv")
    res["sleeve_perf"] = {k: perf(S[k]) for k in S.columns}
    res["sleeve_vs_orig_krw"] = {k: stats(S["orig_krw"], S[k]) for k in S.columns if k != "orig_krw"}
    res["sleeve_vs_orig_krw_post_listing(2022-01~)"] = {
        k: stats(S.loc[S.index >= "2022-01", "orig_krw"], S.loc[S.index >= "2022-01", k])
        for k in ("irp_proxy", "irp_pdbc_only", "irp_usdu_only")}
    te = res["sleeve_vs_orig_krw"]["irp_proxy"].get("te_ann_pct")
    res["v3_level_te_ann_pct(=0.15*sleeve)"] = None if te is None else round(0.15 * te, 2)
    held = (tgt > 0).sum()
    res["months_held_of_115"] = {k: int(v) for k, v in held.items()}
    res["avg_weight_in_sleeve_pct"] = {k: round(float(v * 100), 1) for k, v in tgt.mean().items()}

    # C. rule sanity
    rule = df_rule(m[DF_ASSETS + ["BIL"]])
    common = tgt.index.intersection(rule.index)
    eq = (abs(rule.loc[common, tgt.columns] - tgt.loc[common]) < 1e-9).all(axis=1)
    res["rule_matches_csv"] = f"{int(eq.sum())}/{len(common)}"
    if len(rule):
        res["latest_signal"] = {rule.index[-1]: {k: round(float(v), 2) for k, v in rule.iloc[-1].items()}}
    (out / "summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--monthly")
    ap.add_argument("--out", default="research-out")
    a = ap.parse_args(argv)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if a.fetch:
        m = fetch_monthly()
        m.to_csv(out / "monthly_px.csv")
    else:
        m = pd.read_csv(a.monthly, dtype={0: str}, index_col=0)
    print(json.dumps(run(m, out), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
