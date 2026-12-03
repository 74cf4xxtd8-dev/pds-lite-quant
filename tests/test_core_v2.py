"""PDS Core v2.0 (offline; run: python -m pytest tests -q).

v2.0 = integrated ADAA of seven strategies: HAA 3/20, BAA/ADM/FAA 7/60, LAA 1/4, TFAA 3/20, F2R 1/10.
Checks: the mix, v1_5 bit-identity, the TFAA page parser and target validation (fail closed), the
lock waiting for an author-published TFAA target, locked v1_5 months never recomputed, and the
validation measuring the current definition against the author's published Core.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness as H  # noqa: E402

NEW = H.NEW
NOV1 = datetime(2026, 11, 1, 0, 0, tzinfo=timezone.utc)
NOV3 = datetime(2026, 11, 3, 22, 40, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def market():
    daily, un = H.synthetic_market()
    return daily, un, sorted(set(daily.index.to_period("M")))


def _wb(daily, un, f2r, months, tfaa=H._DEFAULT, official=None):
    return H.author_workbook(H.default_adaptive_rows(official),
                             H.author_core_rows(daily, un, f2r, list(months), tfaa=tfaa))


def _page(state: dict) -> str:
    return "<html><script>const D=" + json.dumps(state) + ";function f(){}</script></html>"


# ── 1. the mix ──────────────────────────────────────────────────────────────
def test_v2_mix_is_the_identified_seven_strategy_allocation():
    assert NEW.CORE_DEFINITION == "v2_0" and NEW.CORE_DEFINITIONS == ("v2_0", "v1_5")
    assert NEW.V2_MIX == {"HAA": 0.15, "BAA": 7 / 60, "ADM": 7 / 60, "FAA": 7 / 60, "LAA": 0.25,
                          "TFAA": 0.15, "F2R": 0.10}
    assert abs(sum(NEW.V2_MIX.values()) - 1.0) < 1e-15
    assert set(NEW.V2_MIX) == set(NEW.SLEEVE_MIX) | {"TFAA", "F2R"}
    assert NEW.ENGINE_VERSION == "pds-lite-1.3.0"


def test_v15_definition_is_bit_identical_to_the_previous_formula(market):
    daily, un, _ = market
    m = NEW.month_end_frame(daily)
    for i in range(30, len(m)):
        try:
            adaa, sl, _ = NEW.adaa_weights(m, i, un)
        except RuntimeError:
            continue
        f2w = NEW.f2r_weights({}, m, i)[0]
        old = NEW.core_weights(adaa, f2w)
        assert NEW.core_from(sl, f2w, None, "v1_5").equals(old)


def test_v2_core_is_the_weighted_sum(market):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    tf = H.tfaa_for(f2r)
    m = NEW.month_end_frame(daily)
    book = NEW.tfaa_book(tf)[0]
    for sm in ("2019-06", "2022-03", "2026-10"):
        i = m.index.get_loc(pd.Period(sm, "M"))
        _, sl, _ = NEW.adaa_weights(m, i, un)
        f2w = NEW.f2r_weights(NEW.f2r_book(f2r), m, i)[0]
        tw, src = NEW.tfaa_weights(book, m, i)
        assert src == "TFAA_PUBLISHED"
        got = NEW.core_from(sl, f2w, tw, "v2_0")
        want = sum(NEW.V2_MIX[k] * sl[k] for k in NEW.SLEEVE_MIX) + 0.15 * tw + 0.10 * f2w
        assert np.allclose(got.values, want.values, atol=1e-15)
        assert abs(got.sum() - 1.0) < 1e-12 and (got >= -1e-12).all()
    with pytest.raises(RuntimeError):
        NEW.core_from(sl, f2w, tw, "v9")


# ── 2. TFAA input: parse and validate, fail closed ─────────────────────────
def test_tfaa_page_parser():
    st = H.tfaa_state(["2026-08", "2026-09"], official="2026-10")
    assert NEW.parse_tfaa_page(_page(st)) == st
    with pytest.raises(ValueError):
        NEW.parse_tfaa_page("<html>no data</html>")
    with pytest.raises(ValueError):
        NEW.parse_tfaa_page(_page(dict(st, schema="SOMETHING_ELSE")))
    with pytest.raises(ValueError):
        NEW.parse_tfaa_page("const D={broken")


@pytest.mark.parametrize("body", [b"<html>no data</html>", None])
def test_fetch_tfaa_state_returns_none_on_any_failure(monkeypatch, body):
    def get(url, *a, **k):
        assert url == NEW.TFAA_PAGE_URL
        if body is None:
            raise OSError("network down")
        return body
    monkeypatch.setattr(NEW, "_http_get", get)
    assert NEW.fetch_tfaa_state() is None


def test_tfaa_book_maps_holding_to_signal_month_and_rejects_bad_targets():
    st = H.tfaa_state(["2026-07", "2026-08", "2026-09"], official="2026-10", preview="2026-11")
    rows = st["policies"]["GMV"]["rows"]
    assert [r[0] for r in rows] == ["2026-08", "2026-09", "2026-10"]          # holding months
    rows[0][4] = {"SPY": 0.6, "QQQ": 0.3}                                       # sums to 0.9
    rows[1][4] = {"SPY": 1.2, "QQQ": -0.2}                                      # negative weight
    rows[2][4] = {"XYZ": 1.0}                                                    # not in the universe
    book, bad = NEW.tfaa_book(st)
    assert bad == ["history 2026-07", "history 2026-08", "history 2026-09"]
    assert set(book) == {"2026-10", "2026-11"}
    assert book["2026-10"]["src"] == "TFAA_PUBLISHED" and book["2026-11"]["src"] == "TFAA_PREVIEW"
    st2 = H.tfaa_state(["2026-09"], official="2026-10")
    st2["preview"] = {"signalClose": "2026-10-15", "target": {"BIL": 1.0}}        # same month as official
    book2, _ = NEW.tfaa_book(st2)
    assert book2["2026-10"]["src"] == "TFAA_PUBLISHED"                           # a preview never overrides
    assert book2["2026-10"]["w"] == H._tfaa_target("2026-10")
    st3 = H.tfaa_state(["2026-09"])
    st3["official"] = {"signalClose": "2026-10-30", "target": {"BIL": float("nan")}}
    assert NEW.tfaa_book(st3)[1] == ["official 2026-10-30: target or signal close invalid"]
    assert NEW.tfaa_book({"schema": NEW.TFAA_SCHEMA}) == ({}, ["policies.GMV.rows missing"])
    assert NEW.tfaa_book(None) == ({}, [])


def test_missing_tfaa_month_is_a_bil_placeholder_never_published(market):
    daily, _, _ = market
    m = NEW.month_end_frame(daily)
    w, src = NEW.tfaa_weights({}, m, len(m) - 1)
    assert src == "TFAA_UNAVAILABLE_BIL" and w["BIL"] == 1.0 and abs(w.sum() - 1) < 1e-15


# ── 3. locking: needs the author's TFAA official and the author's v2 Core ──
def test_v2_live_month_locks_with_published_f2r_tfaa_and_matching_author_core(market, tmp_path):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    ref = _wb(daily, un, f2r, ["2026-10"])
    p, h, _ = H.run(NEW, "reference_only", NOV3, tmp_path, daily, un, f2r, ref)
    last = h[-1]
    assert last["signal_month"] == "2026-10" and last["origin"] == "LIVE"
    assert last["sources"]["core_definition"] == "v2_0" and last["sources"]["tfaa"] == "TFAA_PUBLISHED"
    assert last["sources"]["tfaa_target"] == {a: round(v, 6) for a, v in H._tfaa_target("2026-10").items()}
    assert p["config"]["core_definition"] == "v2_0" and "TFAA 15" in p["config"]["core_definition_text"]
    assert p["action"]["code"] == "FOLLOW_OFFICIAL"


@pytest.mark.parametrize("case", ["no_official", "preview_only", "page_down", "rejected_target"])
def test_v2_live_month_waits_for_the_authors_tfaa(market, tmp_path, case):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    hist = [str(p) for p in months if str(p) < "2026-10"]
    tf = {"no_official": H.tfaa_state(hist),
          "preview_only": H.tfaa_state(hist, preview="2026-10"),
          "page_down": None,
          "rejected_target": H.tfaa_state(hist, official="2026-10")}[case]
    if case == "rejected_target":
        tf["official"]["target"] = {"SPY": 0.5}
    f2r_sep = H.f2r_state(months, official="2026-09")        # history locked through 2026-09 first
    H.run(NEW, "reference_only", datetime(2026, 10, 3, 22, 40, tzinfo=timezone.utc), tmp_path,
          daily.loc[:"2026-10-02"], un, f2r_sep, _wb(daily, un, f2r_sep, ["2026-09"]))
    lock0 = NEW.LOCK_JSON.read_bytes()
    ref = _wb(daily, un, f2r, ["2026-10"], tfaa=tf)          # even an author Core that agrees does not lock
    p, h, _ = H.run(NEW, "reference_only", NOV3, tmp_path, daily, un, f2r, ref, tfaa=tf)
    assert h[-1]["signal_month"] == "2026-09" and NEW.LOCK_JSON.read_bytes() == lock0
    assert p["action"]["code"] == "WAIT" and "TFAA official not published" in p["action"]["reason"]
    assert any(f.startswith("OFFICIAL_PENDING 2026-10: TFAA official not published") for f in p["flags"])
    if case == "page_down":
        assert "TFAA_UNAVAILABLE" in p["flags"]
    if case == "rejected_target":
        assert any(f.startswith("TFAA_REJECTED_ENTRIES") for f in p["flags"])


def test_v2_live_month_waits_when_the_author_core_differs(market, tmp_path):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    NEW.CORE_DEFINITION = "v1_5"
    ref = _wb(daily, un, f2r, ["2026-10"])                    # the author still on the old definition
    NEW.CORE_DEFINITION = "v2_0"
    p, _, _ = H.run(NEW, "reference_only", NOV3, tmp_path, daily, un, f2r, ref)
    assert p["action"]["code"] == "WAIT" and p["action"]["reason"].startswith("Core differs")


# ── 4. definition change keeps every lock and validates the current definition ──
def test_locked_v15_months_are_kept_byte_identical_and_v2_appends(market, tmp_path):
    daily, un, months = market
    f2r_sep = H.f2r_state(months, official="2026-09")
    NEW.CORE_DEFINITION = "v1_5"
    ref15 = _wb(daily, un, f2r_sep, ["2026-09"])
    _, h15, _ = H.run(NEW, "reference_only", datetime(2026, 10, 3, 22, 40, tzinfo=timezone.utc), tmp_path,
                      daily.loc[:"2026-10-02"], un, f2r_sep, ref15)
    assert h15[-1]["signal_month"] == "2026-09" and "core_definition" not in h15[-1]["sources"]
    lock15 = NEW.LOCK_JSON.read_bytes()
    NEW.CORE_DEFINITION = "v2_0"
    f2r = H.f2r_state(months, official="2026-10")
    ref = _wb(daily, un, f2r, ["2026-10"])
    p, h, _ = H.run(NEW, "reference_only", NOV3, tmp_path, daily, un, f2r, ref)
    assert NEW.LOCK_JSON.read_bytes().startswith(lock15[:-2])                    # old bytes untouched
    assert [d["signal_month"] for d in h] == [d["signal_month"] for d in h15] + ["2026-10"]
    assert all(json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True) for a, b in zip(h15, h))
    assert h[-1]["sources"]["core_definition"] == "v2_0"
    lv = p["validation"]["locked_vs_author"]
    assert lv["months_checked"] == 1 and lv["exact_matches"] == 1                # only 2026-10 is in the workbook


def test_validation_measures_the_current_definition(market, tmp_path):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    span = ["2025-11", "2026-01", "2026-04", "2026-07", "2026-10"]
    ref = _wb(daily, un, f2r, span)
    p, _, _ = H.run(NEW, "reference_only", NOV3, tmp_path / "a", daily, un, f2r, ref)
    v = p["validation"]
    assert v["definition"] == "v2_0" and v["months_checked"] == 5 and v["exact_matches"] == 5
    assert v["max_abs_diff"] < 1e-12
    bad = H.author_core_rows(daily, un, f2r, span)
    bad[("OFFICIAL", "2026-04")] = {"BIL": 1.0}
    ref2 = H.author_workbook(H.default_adaptive_rows(None), bad)
    p2, _, _ = H.run(NEW, "reference_only", NOV3, tmp_path / "b", daily, un, f2r, ref2)
    v2 = p2["validation"]
    assert v2["months_checked"] == 5 and v2["exact_matches"] == 4
    assert [x["signal_month"] for x in v2["mismatches"]] == ["2026-04"]


def test_dashboard_reads_the_definition_text():
    html = (H.ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert "D.config&&D.config.core_definition_text" in html
    assert "TFAA_UNAVAILABLE_BIL" in html and "TFAA_PREVIEW" in html


# ── 4. hardening after the independent review (2026-12-03) ─────────────────
def _st():
    return H.tfaa_state(["2026-07", "2026-08", "2026-09"], official="2026-10", preview="2026-11")


@pytest.mark.parametrize("mutate, expect_bad", [
    (lambda s: s["official"].pop("signalClose"), "official None: target or signal close invalid"),
    (lambda s: s["official"].update(signalClose=20261030), "official 20261030: target or signal close invalid"),
    (lambda s: s["official"].update(signalClose="2026/10/30"), "official 2026/10/30: target or signal close invalid"),
    (lambda s: s.update(official=["BIL"]), "official malformed"),
    (lambda s: s.update(preview="x"), "preview malformed"),
    (lambda s: s["policies"]["GMV"].update(rows=None), "policies.GMV.rows missing"),
    (lambda s: s.update(policies=[]), "policies.GMV.rows missing"),
    (lambda s: s["policies"]["GMV"]["rows"].__setitem__(0, {"hold": "2026-08"}), "row {'hold': '2026-08'}"),
    (lambda s: s["policies"]["GMV"]["rows"].__setitem__(0, ["2026-8", 1, 2, 3, {"BIL": 1.0}, 0, "FROZEN"]),
     "row " + str(["2026-8", 1, 2, 3, {"BIL": 1.0}, 0, "FROZEN"])[:40]),
])
def test_tfaa_book_never_raises_and_never_files_a_bad_entry(mutate, expect_bad):
    st = _st()
    mutate(st)
    book, bad = NEW.tfaa_book(st)                       # must not raise
    assert expect_bad in bad, bad
    assert "1970-01" not in book
    if "official" in expect_bad:
        assert book.get("2026-10", {}).get("src") != "TFAA_PUBLISHED"


def test_tfaa_book_wrapper_turns_any_exception_into_an_empty_book(monkeypatch):
    def boom(state):
        raise ZeroDivisionError("x")
    monkeypatch.setattr(NEW, "_tfaa_book", boom)
    assert NEW.tfaa_book(_st()) == ({}, ["TFAA state malformed (ZeroDivisionError: x)"])
    assert NEW.tfaa_book(["not", "a", "dict"]) == ({}, ["TFAA state malformed (ZeroDivisionError: x)"])
    monkeypatch.undo()
    assert NEW.tfaa_book(["not", "a", "dict"]) == ({}, ["TFAA state is not an object"])


def test_history_rows_need_a_published_status_and_a_closed_clock():
    st = _st()
    rows = st["policies"]["GMV"]["rows"]
    rows[0][6] = "PREVIEW"                                            # signal 2026-07
    st["historyClock"]["2026-09"]["state"] = "PENDING"                # signal 2026-08: not closed
    st["historyClock"]["2026-10"]["signalMonth"] = "2026-08"          # signal 2026-09: clock disagrees
    book, bad = NEW.tfaa_book(st)
    assert bad == ["history 2026-07 status PREVIEW", "history 2026-08 clock", "history 2026-09 clock"]
    assert set(book) == {"2026-10", "2026-11"} and book["2026-10"]["src"] == "TFAA_PUBLISHED"


@pytest.mark.parametrize("case", ["page_signal", "no_open_clock", "open_clock_other_month", "partial_differs",
                                  "partial_other_month", "history_conflict"])
def test_official_needs_a_consistent_page(case):
    st = _st()
    if case == "page_signal":
        st["signal"] = "2026-11-02"                                   # e.g. switched to the execution date
    elif case == "no_open_clock":
        st["historyClock"]["2026-11"]["state"] = "CLOSED"
    elif case == "open_clock_other_month":
        st["historyClock"]["2026-11"]["signalClose"] = "2026-09-28"
    elif case == "partial_differs":
        st["policies"]["GMV"]["partial"][4] = {"BIL": 1.0} if st["official"]["target"] != {"BIL": 1.0} \
            else {"SPY": 1.0}
    elif case == "partial_other_month":
        st["policies"]["GMV"]["partial"][0] = "2026-10"
    elif case == "history_conflict":                                   # the same month as a history row too
        rows = st["policies"]["GMV"]["rows"]
        rows.append(["2026-11", "2026-11-01", "2026-11-28", 0.0, {"BIL": 1.0} if st["official"]["target"] !=
                     {"BIL": 1.0} else {"SPY": 1.0}, 0.0, "FROZEN"])
        st["historyClock"]["2026-11"]["state"] = "CLOSED"             # the history row is closed ...
        st["historyClock"]["2026-12"] = {"holdingMonth": "2026-12", "signalMonth": "2026-10",
                                         "signalClose": "2026-10-28", "state": "OPEN"}   # ... and still open
    book, bad = NEW.tfaa_book(st)
    assert any(b.startswith("official 2026-10-28:") for b in bad), bad
    assert "2026-10" not in book                                       # neither the official nor a history row
    assert book["2026-11"]["src"] == "TFAA_PREVIEW"


def test_malformed_tfaa_page_holds_the_month_without_aborting_the_run(market, tmp_path):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    tf = H.tfaa_for(f2r)
    tf["official"].pop("signalClose")
    ref = _wb(daily, un, f2r, ["2026-10"])
    p, h, _ = H.run(NEW, "reference_only", NOV3, tmp_path, daily, un, f2r, ref, tfaa=tf)
    assert p["action"]["code"] == "WAIT" and h[-1]["signal_month"] != "2026-10"
    assert any(f.startswith("TFAA_REJECTED_ENTRIES") and "signal close invalid" in f for f in p["flags"])


def test_duplicate_author_rows_that_disagree_never_lock_and_count_as_mismatch(market, tmp_path):
    daily, un, months = market
    f2r = H.f2r_state(months, official="2026-10")
    ref = _wb(daily, un, f2r, ["2026-09", "2026-10"])
    core = ref["Core Portfolio"]
    dup = core[core["Signal Month"].astype(str) == "2026-10"].copy()
    dup["SPY"] = dup["SPY"] + 0.01
    dup["BIL"] = dup["BIL"] - 0.01
    ref["Core Portfolio"] = pd.concat([core, dup], ignore_index=True)
    p, h, _ = H.run(NEW, "reference_only", NOV3, tmp_path, daily, un, f2r, ref)
    assert h[-1]["signal_month"] != "2026-10" and p["action"]["code"] == "WAIT"
    assert "author's Core rows for this month disagree" in p["action"]["reason"]
    v = p["validation"]
    assert v["exact_matches"] < v["months_checked"]
    assert {"signal_month": "2026-10", "max_abs_diff": None, "reason": "author rows disagree"} in v["mismatches"]
