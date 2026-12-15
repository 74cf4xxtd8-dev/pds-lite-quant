"""V3 shadow Core (research only): our engine's V2 sleeves + the reproduced DF sleeve, compared
end-to-end with the author's published V3 Core for every non-preview month.

Unlike run_pipeline.v3_bridge (which only checks that the residual *is* some valid DF allocation),
this computes the DF allocation from prices (df_reproduce: mean of 1/3/6/12-month returns,
40/30/20/10, BIL same-score hurdle -> SPY) and requires the whole V3 row to match.

It imports run_pipeline read-only and never writes docs/data, locks or any engine state.

    python research/df/v3_shadow.py --out research-out
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
from datetime import datetime, timezone

import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
sys.path.insert(0, str(HERE))
import run_pipeline as R          # noqa: E402
import df_reproduce as D          # noqa: E402

DF_LABEL = {"TLT": "TLT", "GLD": "GLD", "PDBC": "DBC", "USDU": "USDU"}   # author PDBC = engine DBC


def df_sleeve(score_row: pd.Series) -> pd.Series:
    w = D.allocate(score_row, score_row["BIL"], ["TLT", "GLD", "PDBC", "USDU"])
    if not w:
        return pd.Series(dtype=float)
    s = pd.Series({DF_LABEL[k]: v for k, v in w.items() if k in DF_LABEL})
    s["SPY"] = w["SPY"]
    return s


def v3_core(core: pd.Series, laa: pd.Series, f2r: pd.Series, df: pd.Series) -> pd.Series:
    idx = R.UNIVERSE + R.AUTHOR_V3_EXTRA
    anchor = R.V3_ANCHORS["LAA"] * laa.reindex(R.UNIVERSE).fillna(0.0) \
        + R.V3_ANCHORS["F2R"] * f2r.reindex(R.UNIVERSE).fillna(0.0)
    base = (R.V3_SCALE * (core.reindex(R.UNIVERSE).astype(float) - anchor) + anchor).reindex(idx).fillna(0.0)
    return base + R.V3_DF_WEIGHT * df.reindex(idx).fillna(0.0)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="research-out")
    ap.add_argument("--backfill-from", default="2017-05")
    a = ap.parse_args(argv)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    daily = R.fetch_prices()
    unrate, _ = R.fetch_unrate()
    f2r = R.f2r_book(R.fetch_f2r_state())
    tfaa, _ = R.tfaa_book(R.fetch_tfaa_state())
    ref = R.fetch_reference_workbook()
    if not ref or not R.author_is_v3(ref):
        print("::warning::author workbook is not V3 form; nothing to compare")
        return 1
    m = R.month_end_frame(daily)
    last_off, _ = R.split_clock(daily, datetime.now(timezone.utc))
    dm = D.month_end(D.fetch_daily())
    score = D.score_monthly(dm, "avg1361")

    df = ref["Core Portfolio"]
    df = df[df["Status"] != "PREVIEW"].copy()
    df["Signal Month"] = df["Signal Month"].astype(str)
    rows, worst = [], 0.0
    for sm in sorted(set(df["Signal Month"])):
        p = pd.Period(sm, "M")
        if sm < a.backfill_from or p > last_off or p not in m.index:
            continue
        i = m.index.get_loc(p)
        author = R._author_core(ref, sm)
        _, sl, _ = R.adaa_weights(m, i, unrate)
        f2w, _ = R.f2r_weights(f2r, m, i)
        tfw, tfsrc = R.tfaa_weights(tfaa, m, i)
        core = R.core_from(sl, f2w, tfw)
        dfs = df_sleeve(score.loc[sm]) if sm in score.index else pd.Series(dtype=float)
        if author is None or dfs.empty:
            rows.append({"signal_month": sm, "max_abs_diff": None, "note": "missing input"})
            continue
        pred = v3_core(core, sl["LAA"], f2w, dfs)
        diff = float((pred - author.reindex(pred.index).astype(float)).abs().max())
        worst = max(worst, diff if math.isfinite(diff) else float("inf"))
        rows.append({"signal_month": sm, "max_abs_diff": diff, "tfaa": tfsrc,
                     "df": {k: v for k, v in dfs.items() if v > 0},
                     "v2_v3_oneway": float((pred - core.reindex(pred.index).fillna(0.0)).abs().sum() / 2)})
    res = pd.DataFrame(rows)
    res.to_csv(out / "v3_shadow.csv", index=False)
    ok = res["max_abs_diff"].dropna()
    last = rows[-1] if rows else {}
    summary = {"months": len(res), "compared": int(ok.size), "exact_1e-6": int((ok <= 1e-6).sum()),
               "max_abs_diff": float(ok.max()) if ok.size else None,
               "mismatches": res[(res["max_abs_diff"].isna()) | (res["max_abs_diff"] > 1e-6)]
               ["signal_month"].tolist()[:20],
               "latest": last}
    (out / "v3_shadow_summary.json").write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")
    print(json.dumps(summary, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
