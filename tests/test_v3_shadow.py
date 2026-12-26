"""V3 shadow (offline; run: python -m pytest tests -q).

The engine keeps trading V2.  It now also recomputes the author's V3 Core (our V2 sleeves + the
Defense First sleeve from PDBC/USDU prices) as information only: validation.v3_shadow.
Checks: the DF rule (mean of 1/3/6/12-month returns, 40/30/20/10, <= BIL's score -> SPY), the V3
assembly agrees with the identified V3 relation (v3_bridge), the comparison with a V3 workbook finds
exact and broken months, and the shadow can never change a lock, a target or stop the engine.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness as H  # noqa: E402

NEW = H.NEW
NOV3 = datetime(2026, 11, 3, 22, 40, tzinfo=timezone.utc)
V3_COLS = [("PDBC" if a == "DBC" else a) for a in NEW.UNIVERSE] + ["USDU"]
SPAN = ["2026-04", "2026-07", "2026-10"]


@pytest.fixture(scope="module")
def market():
    daily, un = H.synthetic_market()
    rng = np.random.default_rng(11)
    vol = np.array([0.012, 0.004])
    px = 100 * np.exp(np.cumsum(rng.normal(0.0001, 1, (len(daily), 2)) * vol, axis=0))
    extra = pd.DataFrame(px, index=daily.index, columns=["PDBC", "USDU"])
    return daily, un, sorted(set(daily.index.to_period("M"))), extra


def _frame(closes: dict[str, list[float]]) -> pd.DataFrame:
    """Month-end frame with 13 rows; row 12 is 'now'. closes[a] = (r1, r3, r6, r12) targets."""
    idx = pd.period_range("2025-10", periods=13, freq="M")
    out = {}
    for a, (r1, r3, r6, r12) in closes.items():
        s = pd.Series(np.nan, index=idx)
        s.iloc[12] = 100.0
        s.iloc[11], s.iloc[9], s.iloc[6], s.iloc[0] = (100 / (1 + r) for r in (r1, r3, r6, r12))
        out[a] = s.interpolate().bfill()
    return pd.DataFrame(out)


# ── 1. DF rule ──────────────────────────────────────────────────────────────
def test_df_rule_ranks_and_cash_filter():
    dm = _frame({"TLT": (0.01, 0.02, 0.03, 0.04), "GLD": (0.05, 0.06, 0.07, 0.08),
                 "DBC": (-0.01, -0.02, 0.0, 0.01), "USDU": (0.0, 0.01, 0.02, 0.02),
                 "BIL": (0.003, 0.01, 0.02, 0.04), "SPY": (0.0, 0.0, 0.0, 0.0)})
    w = NEW.sleeve_df(dm, 12)
    # scores: GLD .065 > TLT .025 > BIL .01825 > USDU .0125 > DBC -.005
    assert w.to_dict() == pytest.approx({"TLT": 0.3, "GLD": 0.4, "DBC": 0.0, "USDU": 0.0, "SPY": 0.3})
    assert abs(w.sum() - 1) < 1e-12


def test_df_rule_all_below_cash_is_all_spy_and_equal_is_not_enough():
    flat = (0.01, 0.01, 0.01, 0.01)
    dm = _frame({"TLT": flat, "GLD": flat, "DBC": (0, 0, 0, 0), "USDU": (-0.1, 0, 0, 0),
                 "BIL": flat, "SPY": (0, 0, 0, 0)})
    w = NEW.sleeve_df(dm, 12)
    assert w["SPY"] == pytest.approx(1.0) and w.drop("SPY").abs().max() == 0      # equal to cash fails


def test_df_rule_missing_data_is_none():
    dm = _frame({a: (0.01, 0.02, 0.03, 0.04) for a in ("TLT", "GLD", "DBC", "USDU", "BIL", "SPY")})
    assert NEW.sleeve_df(dm, 11) is None                      # not 12 months of history
    dm.loc[dm.index[6], "USDU"] = np.nan
    assert NEW.sleeve_df(dm, 12) is None


# ── 2. V3 assembly agrees with the identified relation ──────────────────────
def test_v3_core_passes_the_bridge(market):
    daily, un, months, extra = market
    f2r = H.f2r_state(months, official="2026-10")
    m = NEW.month_end_frame(daily)
    dm = NEW.df_frame(m, extra)
    for sm in SPAN:
        i = m.index.get_loc(pd.Period(sm, "M"))
        _, sl, _ = NEW.adaa_weights(m, i, un)
        f2w, _ = NEW.f2r_weights(NEW.f2r_book(f2r), m, i)
        core = pd.Series(H.engine_core(daily, un, f2r, sm))
        dfw = NEW.sleeve_df(dm, i)
        v3 = NEW.v3_core_from(core, sl["LAA"], f2w, dfw)
        assert abs(v3.sum() - 1) < 1e-12 and (v3 >= -1e-15).all()
        dev, implied = NEW.v3_bridge(core, sl["LAA"], f2w, v3)
        assert dev < 1e-12
        assert implied == {k: round(v, 1) for k, v in dfw.items() if v > 0}


# ── 3. comparison with a V3 workbook ────────────────────────────────────────
def _v3_workbook(daily, un, f2r, extra, months, break_month=None):
    m = NEW.month_end_frame(daily)
    dm = NEW.df_frame(m, extra)
    rows = []
    for sm in months:
        i = m.index.get_loc(pd.Period(sm, "M"))
        _, sl, _ = NEW.adaa_weights(m, i, un)
        f2w, _ = NEW.f2r_weights(NEW.f2r_book(f2r), m, i)
        core = pd.Series(H.engine_core(daily, un, f2r, sm))
        v3 = NEW.v3_core_from(core, sl["LAA"], f2w, NEW.sleeve_df(dm, i))
        if sm == break_month:                                  # swap two DF ranks
            v3["TLT"], v3["GLD"] = v3["GLD"] + 0.015, v3["TLT"] - 0.015
        rows.append({"Status": "OFFICIAL", "Signal Month": sm, "Holding Month": str(pd.Period(sm, "M") + 1),
                     **{("PDBC" if a == "DBC" else a): float(v3[a]) for a in NEW.UNIVERSE + ["USDU"]}})
    core = pd.DataFrame(rows, columns=["Status", "Signal Month", "Holding Month"] + V3_COLS)
    a = H.author_workbook(H.default_adaptive_rows(None))["Adaptive Portfolio"]
    for c in V3_COLS:
        a[c] = 0.0
    md = pd.DataFrame({"Field": ["Universe order", "Model identity"],
                       "Value": [", ".join(V3_COLS), "ADAA_INTEGRATED_USD_V3_0"]})
    return NEW.normalize_reference_workbook({"Core Portfolio": core, "Adaptive Portfolio": a, "Metadata": md})


def _shadow(daily, un, f2r, ref, extra):
    m = NEW.month_end_frame(daily)
    tfaa, _ = NEW.tfaa_book(H.tfaa_for(f2r))
    return NEW.v3_shadow(m, un, NEW.f2r_book(f2r), tfaa, ref, "2026-01", pd.Period("2026-10", "M"), extra)


def test_shadow_matches_a_consistent_v3_workbook(market):
    daily, un, months, extra = market
    f2r = H.f2r_state(months, official="2026-10")
    v = _shadow(daily, un, f2r, _v3_workbook(daily, un, f2r, extra, SPAN), extra)
    assert v["available"] and v["author_model"] == "ADAA_INTEGRATED_USD_V3_0"
    assert v["months_checked"] == 3 and v["exact_matches"] == 3 and v["max_abs_diff"] < 1e-12
    assert v["latest"]["signal_month"] == "2026-10"
    assert abs(sum(v["latest"]["core_v3"].values()) - 1) < 1e-9
    assert abs(sum(v["latest"]["df"].values()) - 1) < 1e-9 and 0 <= v["latest"]["one_way_vs_v2"] <= 0.3


def test_shadow_reports_a_broken_month(market):
    daily, un, months, extra = market
    f2r = H.f2r_state(months, official="2026-10")
    ref = _v3_workbook(daily, un, f2r, extra, SPAN, break_month="2026-07")
    v = _shadow(daily, un, f2r, ref, extra)
    assert v["months_checked"] == 3 and v["exact_matches"] == 2
    assert [x["signal_month"] for x in v["mismatches"]] == ["2026-07"]


def test_shadow_without_prices_or_with_bad_input_never_raises(market):
    daily, un, months, extra = market
    f2r = H.f2r_state(months, official="2026-10")
    assert _shadow(daily, un, f2r, None, None) == {"available": False, "reason": "PDBC/USDU prices unavailable"}
    v = _shadow(daily, un, f2r, None, extra.rename(columns={"USDU": "XXX"}))
    assert v["available"] is False and v["reason"].startswith("error:")
    v = _shadow(daily, un, f2r, None, extra)                   # no workbook: shown, nothing compared
    assert v["available"] and v["author_model"] == "v2_form" and v["months_checked"] == 0


def test_shadow_switch_off_skips_the_download(monkeypatch):
    monkeypatch.setattr(NEW, "V3_SHADOW", "off")
    assert NEW.fetch_v3_extra_prices() is None


# ── 4. the shadow never changes what the engine locks ───────────────────────
def test_engine_lock_and_targets_identical_with_and_without_shadow(market, tmp_path):
    daily, un, months, extra = market
    f2r = H.f2r_state(months, official="2026-10")
    ref = _v3_workbook(daily, un, f2r, extra, SPAN)
    p0, h0, _ = H.run(NEW, "reference_only", NOV3, tmp_path / "a", daily, un, f2r, ref)

    def with_prices(mod):
        mod.fetch_v3_extra_prices = lambda: extra.copy()
    p1, h1, _ = H.run(NEW, "reference_only", NOV3, tmp_path / "b", daily, un, f2r, ref, after_feed=with_prices)
    assert h0 == h1                                            # identical lock history
    assert p0["official"] == p1["official"] and p0["action"] == p1["action"] and p0["flags"] == p1["flags"]
    assert p0["validation"]["v3_shadow"]["available"] is False
    s = p1["validation"]["v3_shadow"]
    assert s["available"] and s["exact_matches"] == s["months_checked"] == 3

    def broken(mod):
        mod.fetch_v3_extra_prices = lambda: extra.iloc[:0]      # empty frame -> shadow error, not a crash
    p2, h2, _ = H.run(NEW, "reference_only", NOV3, tmp_path / "c", daily, un, f2r, ref, after_feed=broken)
    assert h2 == h0 and p2["official"] == p0["official"]
    assert p2["validation"]["v3_shadow"]["available"] is False
