"""Author V3 bridge (offline; run: python -m pytest tests -q).

2026-12-15 the author republished the workbook as ADAA_INTEGRATED_USD_V3_0: eight strategies (adds
DF = Defense First), DBC -> PDBC, USDU added.  The relation to V2 was identified exactly:
    V3 = 1/4*LAA + 1/10*F2R + 3/20*DF + 10/13*(V2 Core - 1/4*LAA - 1/10*F2R)
The engine keeps trading V2; the bridge only lets the V3 publication verify our V2 Core again.
Checks: workbook forms (V2 kept, V3 normalised, anything else refused), the bridge accepts exactly a
V2 Core plus one valid DF allocation and rejects every other row, and the engine locks / waits on it.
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


@pytest.fixture(scope="module")
def market():
    daily, un = H.synthetic_market()
    return daily, un, sorted(set(daily.index.to_period("M")))


def _parts(daily, un, f2r, sm):
    """Our V2 Core, LAA sleeve and F2R target for signal month sm (what the engine computes)."""
    m = NEW.month_end_frame(daily)
    i = m.index.get_loc(pd.Period(sm, "M"))
    core = pd.Series(H.engine_core(daily, un, f2r, sm))
    return core, NEW.sleeve_laa(m, i, un)[0], NEW.f2r_weights(NEW.f2r_book(f2r), m, i)[0]


def _df_vec(df: dict) -> pd.Series:
    s = pd.Series(0.0, index=NEW.UNIVERSE + ["USDU"])
    for a, w in df.items():
        s["DBC" if a == "PDBC" else a] += w
    return s


def _v3_row(core, laa, f2r, df: dict) -> pd.Series:
    """The author's V3 Core row (engine labels: DBC = PDBC) from our V2 parts and a DF allocation."""
    anchor = 0.25 * laa + 0.10 * f2r
    v3 = (10 / 13 * (core - anchor) + anchor).reindex(NEW.UNIVERSE + ["USDU"]).fillna(0.0)
    return v3 + 0.15 * _df_vec(df)


def _raw_v3_workbook(rows: dict, identity="ADAA_INTEGRATED_USD_V3_0", adaptive_rows=None) -> dict:
    """A workbook in the author's V3 form: PDBC/USDU columns and a Metadata sheet."""
    core = pd.DataFrame([{"Status": s, "Signal Month": sm, "Holding Month": str(pd.Period(sm, "M") + 1),
                          **{("PDBC" if a == "DBC" else a): float(w.get(a, 0.0)) for a in NEW.UNIVERSE + ["USDU"]}}
                         for (s, sm), w in rows.items()],
                        columns=["Status", "Signal Month", "Holding Month"] + V3_COLS)
    a = H.author_workbook(adaptive_rows or H.default_adaptive_rows(None))["Adaptive Portfolio"]
    for c in V3_COLS:
        a[c] = 0.0
    md = pd.DataFrame({"Field": ["Universe order", "Model identity"],
                       "Value": [", ".join(V3_COLS), identity]})
    return {"Core Portfolio": core, "Adaptive Portfolio": a, "Metadata": md}


DF_OK = [{"TLT": 0.4, "GLD": 0.3, "PDBC": 0.2, "USDU": 0.1},
         {"PDBC": 0.3, "USDU": 0.4, "SPY": 0.3},
         {"TLT": 0.4, "SPY": 0.6},
         {"SPY": 1.0}]


# ── 1. constants ────────────────────────────────────────────────────────────
def test_identified_v3_relation_constants():
    assert NEW.V3_ANCHORS == {"LAA": 0.25, "F2R": 0.10} and NEW.V3_DF_WEIGHT == 0.15
    assert abs(NEW.V3_SCALE - 10 / 13) < 1e-15
    assert NEW.DF_ASSETS == ("TLT", "GLD", "DBC", "USDU") and NEW.DF_FALLBACK == "SPY"
    assert NEW.DF_RANK_WEIGHTS == (0.4, 0.3, 0.2, 0.1)
    assert NEW.UNIVERSE[NEW.UNIVERSE.index("DBC")] == "DBC" and len(NEW.UNIVERSE) == 18   # engine still V2
    assert NEW.CORE_DEFINITION == "v2_0"


# ── 2. workbook forms ───────────────────────────────────────────────────────
def test_v2_form_is_returned_unchanged(market):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    ref = H.author_workbook(H.default_adaptive_rows(None), H.author_core_rows(daily, un, f2r, ["2026-10"]))
    out = NEW.normalize_reference_workbook(ref)
    assert out is ref and not NEW.author_is_v3(out)


def test_v3_form_is_normalised_pdbc_read_as_dbc():
    out = NEW.normalize_reference_workbook(_raw_v3_workbook({("OFFICIAL", "2026-10"): {"BIL": 1.0}}))
    assert out is not None and NEW.author_is_v3(out)
    for sheet in ("Core Portfolio", "Adaptive Portfolio"):
        cols = list(out[sheet].columns)
        assert "DBC" in cols and "PDBC" not in cols and "USDU" in cols
    rows = NEW._author_core_rows(out, "2026-10")
    assert list(rows.columns) == NEW.UNIVERSE + ["USDU"]


@pytest.mark.parametrize("case", ["other_identity", "no_metadata", "mixed_sheets", "both_dbc_and_pdbc",
                                  "missing_usdu"])
def test_unknown_forms_are_unavailable(case, capsys):
    wb = _raw_v3_workbook({("OFFICIAL", "2026-10"): {"BIL": 1.0}},
                          identity="ADAA_INTEGRATED_USD_V3_1" if case == "other_identity" else
                          "ADAA_INTEGRATED_USD_V3_0")
    if case == "no_metadata":
        del wb["Metadata"]
    if case == "mixed_sheets":
        a = H.author_workbook(H.default_adaptive_rows(None))["Adaptive Portfolio"]
        for c in NEW.UNIVERSE:                                 # V2 columns next to a V3 Core sheet
            a[c] = 0.0
        wb["Adaptive Portfolio"] = a
    if case == "both_dbc_and_pdbc":
        wb["Core Portfolio"]["DBC"] = 0.0
    if case == "missing_usdu":
        for s in ("Core Portfolio", "Adaptive Portfolio"):
            wb[s] = wb[s].drop(columns=["USDU"])
    assert NEW.normalize_reference_workbook(wb) is None
    assert "reference workbook unavailable" in capsys.readouterr().out


def test_fetch_reads_the_v3_form(monkeypatch):
    import io
    wb = _raw_v3_workbook({("OFFICIAL", "2026-10"): {"BIL": 1.0}})
    buf = io.BytesIO()
    with pd.ExcelWriter(buf) as w:
        for name, df in wb.items():
            df.to_excel(w, sheet_name=name, index=False)
    monkeypatch.setattr(NEW, "_http_get", lambda url, *a, **k: buf.getvalue())
    ref = NEW.fetch_reference_workbook()
    assert ref is not None and NEW.author_is_v3(ref)


# ── 3. the bridge ───────────────────────────────────────────────────────────
@pytest.mark.parametrize("df", DF_OK)
def test_bridge_accepts_v2_core_plus_one_valid_df(market, df):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    core, laa, f2w = _parts(daily, un, f2r, "2026-10")
    dev, implied = NEW.v3_bridge(core, laa, f2w, _v3_row(core, laa, f2w, df))
    assert dev < 1e-12
    assert implied == {("DBC" if a == "PDBC" else a): w for a, w in df.items()}


@pytest.mark.parametrize("df", [{"TLT": 0.4, "GLD": 0.4, "SPY": 0.2},        # two assets with one rank
                                {"TLT": 0.5, "SPY": 0.5},                    # not a rank weight
                                {"TLT": 0.4, "GLD": 0.3, "PDBC": 0.2},       # sums to 0.9
                                {"TLT": 0.4, "GLD": 0.3, "PDBC": 0.2, "USDU": 0.1, "SPY": 0.1},  # 1.1
                                {"TLT": 0.4, "GLD": 0.3, "IEF": 0.3}])       # outside the DF universe
def test_bridge_rejects_anything_that_is_not_one_df_allocation(market, df):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    core, laa, f2w = _parts(daily, un, f2r, "2026-10")
    dev, implied = NEW.v3_bridge(core, laa, f2w, _v3_row(core, laa, f2w, df))
    assert dev > 1e-6
    if "IEF" not in df:                                       # an off-grid / invalid DF pattern
        assert dev == float("inf") and implied is None


def test_bridge_detects_a_wrong_v2_core(market):
    """A one-sleeve selection error of our V2 Core shows up even when it falls on a DF asset: every
    sleeve slot (HAA 3/26 x 1/6, BAA 7/78 x 1/3, ADM/FAA 7/78 x 1/6, F2R 1/10 x 1/4) is off the
    1.5% DF grid."""
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    core, laa, f2w = _parts(daily, un, f2r, "2026-10")
    author = _v3_row(core, laa, f2w, DF_OK[0])
    for src, dst, amount in [("BIL", "TLT", 0.15 / 6), ("BIL", "GLD", 7 / 60 / 3), ("BIL", "SPY", 7 / 60 / 6),
                             ("BIL", "DBC", 0.10 / 4), ("BIL", "QQQ", 0.001)]:
        wrong = core.copy()
        wrong[src] -= amount
        wrong[dst] += amount
        assert NEW.v3_bridge(wrong, laa, f2w, author)[0] > 1e-6, (src, dst)
    assert NEW.v3_bridge(core, laa, f2w, author)[0] < 1e-12


def test_bridge_fails_closed_on_missing_inputs_and_nan(market):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    core, laa, f2w = _parts(daily, un, f2r, "2026-10")
    author = _v3_row(core, laa, f2w, DF_OK[0])
    assert NEW.v3_bridge(core, None, f2w, author)[0] == float("inf")
    assert NEW.v3_bridge(core, laa, None, author)[0] == float("inf")
    a2 = author.copy()
    a2["QQQ"] = np.nan
    assert NEW.v3_bridge(core, laa, f2w, a2)[0] == float("inf")
    assert NEW.core_vs_author(core, a2, laa, f2w) == float("inf")
    c2 = core.copy()
    c2["TLT"] = np.nan                                        # a NaN of ours never reads as 0
    assert NEW.v3_bridge(c2, laa, f2w, author)[0] == float("inf")
    l2 = laa.copy()
    l2["GLD"] = np.nan
    assert NEW.v3_bridge(core, l2, f2w, author)[0] == float("inf")
    v2row = core.copy()
    v2row["QQQ"] = np.nan                                    # V2 form: NaN no longer reads as a match
    assert NEW.core_vs_author(core, v2row) == float("inf")


# ── 4. the engine on a V3 workbook ──────────────────────────────────────────
def _v3_ref(daily, un, f2r, months, df_by_month=None, override=None):
    rows = {}
    for sm in months:
        core, laa, f2w = _parts(daily, un, f2r, sm)
        rows[("OFFICIAL", sm)] = _v3_row(core, laa, f2w, (df_by_month or {}).get(sm, DF_OK[1])).to_dict()
    rows.update(override or {})
    return NEW.normalize_reference_workbook(_raw_v3_workbook(rows))


def test_engine_locks_v2_when_the_v3_publication_reconciles(market, tmp_path):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    span = ["2026-04", "2026-07", "2026-10"]
    ref = _v3_ref(daily, un, f2r, span, {"2026-07": DF_OK[0], "2026-04": DF_OK[3]})
    p, h, _ = H.run(NEW, "reference_only", NOV3, tmp_path, daily, un, f2r, ref)
    last = h[-1]
    assert last["signal_month"] == "2026-10" and last["origin"] == "LIVE"
    assert last["sources"]["core_definition"] == "v2_0"                     # we still trade V2
    assert set(last["core"]) == set(NEW.UNIVERSE)                            # no USDU, DBC slot kept
    assert abs(sum(last["core"].values()) - 1) < 1e-9
    ours = H.engine_core(daily, un, f2r, "2026-10")
    assert max(abs(last["core"][a] - ours[a]) for a in NEW.UNIVERSE) < 1e-9          # lock rounds to 1e-10
    assert p["action"]["code"] == "FOLLOW_OFFICIAL"
    v = p["validation"]
    assert v["author_model"] == "ADAA_INTEGRATED_USD_V3_0" and "V3 bridge" in v["basis"]
    assert v["months_checked"] == 3 and v["exact_matches"] == 3
    assert v["locked_vs_author"]["months_checked"] == 3 and v["locked_vs_author"]["exact_matches"] == 3


def test_engine_waits_when_the_v3_publication_does_not_reconcile(market, tmp_path):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    core, laa, f2w = _parts(daily, un, f2r, "2026-10")
    bad = _v3_row(core, laa, f2w, {"TLT": 0.4, "GLD": 0.4, "SPY": 0.2}).to_dict()   # not one DF allocation
    ref = _v3_ref(daily, un, f2r, ["2026-10"], override={("OFFICIAL", "2026-10"): bad})
    p, h, _ = H.run(NEW, "reference_only", NOV3, tmp_path, daily, un, f2r, ref)
    assert not h or h[-1]["signal_month"] != "2026-10"
    assert p["action"]["code"] == "WAIT"
    assert p["action"]["reason"].startswith("Core differs") and "V3" in p["action"]["reason"]
    assert p["validation"]["exact_matches"] == 0


def test_engine_waits_when_a_v2_sleeve_differs_under_v3(market, tmp_path):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    core, laa, f2w = _parts(daily, un, f2r, "2026-10")
    row = _v3_row(core, laa, f2w, DF_OK[1])
    row["QQQ"] += 0.01
    row["BIL"] -= 0.01
    ref = _v3_ref(daily, un, f2r, ["2026-10"], override={("OFFICIAL", "2026-10"): row.to_dict()})
    p, _, _ = H.run(NEW, "reference_only", NOV3, tmp_path, daily, un, f2r, ref)
    assert p["action"]["code"] == "WAIT" and "0.0100" in p["action"]["reason"]


def test_reference_mode_refuses_a_v3_workbook():
    ref = NEW.normalize_reference_workbook(_raw_v3_workbook({("OFFICIAL", "2026-10"): {"BIL": 1.0}}))
    with pytest.raises(RuntimeError, match="V2-form"):
        NEW.run_reference(ref)


# ── 5. Adaptive under a V3 workbook (owner decision D-V3RB 2026-12-15: applied) ─────
def _adaptive_v3_ref(daily, un, f2r, state="DEFENSIVE", rb=0.55):
    ref = _v3_ref(daily, un, f2r, ["2026-10"])
    a = ref["Adaptive Portfolio"]
    extra = pd.DataFrame([{"Status": "OFFICIAL", "Signal Month": "2026-10", "Holding Month": "2026-11",
                           "State": state, "Risk Budget": rb, **{c: 0.0 for c in a.columns
                                                                 if c not in ("Status", "Signal Month",
                                                                              "Holding Month", "State",
                                                                              "Risk Budget")}}])
    ref["Adaptive Portfolio"] = pd.concat([a, extra], ignore_index=True)
    return ref


def test_v3_adaptive_rb_not_applied_policy(market, tmp_path, monkeypatch):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    monkeypatch.setattr(NEW, "AUTHOR_V3_ADAPTIVE", "not_applied")
    p, h, _ = H.run(NEW, "reference_only", NOV3, tmp_path, daily, un, f2r, _adaptive_v3_ref(daily, un, f2r))
    last = h[-1]
    assert last["signal_month"] == "2026-10" and last["state"] == "NORMAL" and last["risk_budget"] == 1.0
    assert last["sources"]["adaptive"] == "CORE_DEFAULT_AUTHOR_V3_RB_NOT_APPLIED"
    assert last["sources"]["reference_seen"]["rb"] == 0.55                     # the author's value is recorded
    assert any("AUTHOR_REFERENCE DEFENSIVE" in f for f in p["flags"])           # and shown


def test_v3_adaptive_rb_is_applied_by_owner_decision(market, tmp_path):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    assert NEW.AUTHOR_V3_ADAPTIVE == "applied"                                  # D-V3RB
    p, h, _ = H.run(NEW, "reference_only", NOV3, tmp_path, daily, un, f2r, _adaptive_v3_ref(daily, un, f2r))
    last = h[-1]
    assert last["state"] == "DEFENSIVE" and last["risk_budget"] == 0.55
    assert last["sources"]["adaptive"] == "REFERENCE_OFFICIAL_AT_LOCK_V3"


def test_v3_adaptive_unknown_policy_fails_closed(market, tmp_path, monkeypatch):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    monkeypatch.setattr(NEW, "AUTHOR_V3_ADAPTIVE", "aplied")
    with pytest.raises(RuntimeError, match="AUTHOR_V3_ADAPTIVE"):
        H.run(NEW, "reference_only", NOV3, tmp_path, daily, un, f2r, _adaptive_v3_ref(daily, un, f2r))


def test_v2_adaptive_rows_are_untouched_by_the_v3_policy(market, tmp_path):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    ref = H.author_workbook(H.default_adaptive_rows(("DEFENSIVE", 0.55)),
                            H.author_core_rows(daily, un, f2r, ["2026-10"]))
    _, h, _ = H.run(NEW, "reference_only", NOV3, tmp_path, daily, un, f2r, ref)
    assert h[-1]["risk_budget"] == 0.55 and h[-1]["sources"]["adaptive"] == "REFERENCE_OFFICIAL_AT_LOCK"


def test_print_and_dashboard_survive_a_missing_max_diff():
    html = (H.ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert 'v.max_abs_diff==null?"–"' in html
    src = (H.ROOT / "run_pipeline.py").read_text(encoding="utf-8")
    assert "'n/a' if v.get('max_abs_diff') is None" in src
