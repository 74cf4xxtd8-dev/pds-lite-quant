"""Author V3.0 check, offline, on a frozen copy of the real publication (run: python -m pytest tests -q).

The live check (tests/test_reference_only.py test_live_*) compares our V2 Core with the author's
ADAA_INTEGRATED_USD_V3_0 Core through the V3 bridge on 115 months, but it needs the author's live
workbook and Yahoo / FRED.  If the author changes or removes the publication, or a feed is down, that
check cannot run.  tests/fixtures/author_v3/ freezes everything it needs (built by
research/author_v3_fixture/build_fixture.py, sources pinned in MANIFEST.json):
  - the author's V3.0 workbook (slackquant-research fee6af3, 2026-12-15) and last V2.0 workbook (57caa8b)
  - the published F2R / TFAA targets per signal month (parsed by the engine's own f2r_book / tfaa_book)
  - month-end adjusted closes and UNRATE through 2026-11 (engine fetch_prices / fetch_unrate)
With these, the engine's own validate_definition() must reproduce the author's V3.0 Core on all 115
months (2017-05..2026-11) and the V2.0 Core on every month it published, with no network.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pandas as pd
import pytest

import run_pipeline as NEW

FIX = Path(__file__).resolve().parent / "fixtures" / "author_v3"
V3_MONTHS = [str(p) for p in pd.period_range("2017-05", "2026-11", freq="M")]
V3_COLS = [("PDBC" if a == "DBC" else a) for a in NEW.UNIVERSE] + ["USDU"]
TOL = 1e-6                                                  # the engine's exact-match tolerance


def _manifest() -> dict:
    return json.loads((FIX / "MANIFEST.json").read_text(encoding="utf-8"))


def _csv(name: str) -> pd.DataFrame:
    return pd.read_csv(FIX / name, dtype={"Signal Month": str, "Holding Month": str})


def _v3_workbook_raw() -> dict:
    return {"Core Portfolio": _csv("author_v3_core.csv"), "Adaptive Portfolio": _csv("author_v3_adaptive.csv"),
            "Metadata": _csv("author_v3_metadata.csv")}


@pytest.fixture(scope="module")
def inputs():
    m = pd.read_csv(FIX / "month_end_prices.csv", index_col=0)
    m.index = pd.PeriodIndex(m.index, freq="M")
    m.index.name = "signal_month"
    u = pd.read_csv(FIX / "unrate.csv", index_col=0)["UNRATE"]
    u.index = pd.PeriodIndex(u.index, freq="M")
    f2r = json.loads((FIX / "f2r_book.json").read_text(encoding="utf-8"))
    tfaa = json.loads((FIX / "tfaa_book.json").read_text(encoding="utf-8"))
    return m[NEW.UNIVERSE], u, f2r, tfaa


def _parts(inputs, sm: str):
    """Our V2 Core, LAA sleeve and F2R target for signal month sm (the engine's own functions)."""
    m, u, f2r, tfaa = inputs
    i = m.index.get_loc(pd.Period(sm, "M"))
    _, sl, _ = NEW.adaa_weights(m, i, u)
    f2w, _ = NEW.f2r_weights(f2r, m, i)
    tfw, _ = NEW.tfaa_weights(tfaa, m, i)
    return NEW.core_from(sl, f2w, tfw, "v2_0"), sl["LAA"], f2w


# ── 1. the fixture is what the manifest says ─────────────────────────────────
def test_fixture_files_match_the_manifest():
    man = _manifest()
    files = {p.name for p in FIX.iterdir() if p.is_file() and p.name != "MANIFEST.json"}
    assert files == set(man["files"]) == {"author_v3_core.csv", "author_v3_adaptive.csv", "author_v3_metadata.csv",
                                          "author_v2_core.csv", "f2r_book.json", "tfaa_book.json",
                                          "month_end_prices.csv", "unrate.csv"}
    for name, h in man["files"].items():
        assert hashlib.sha256((FIX / name).read_bytes()).hexdigest() == h, name
    src = man["sources"]
    assert "fee6af3f58206d5d52ce5338cc70139705a112d9" in src["author_v3"]["url"]
    assert src["author_v3"]["sha256"] == "70fe92290cad1b58d84e5335cfb7cd376703d808061c9007fdc7dbabc580dc01"
    assert src["author_v2"]["sha256"] == "bd648b514a02afe4cd0f97cb6ac78f19c552ef551489a90259f03ba61883fdba"
    assert man["model_identity"] == NEW.AUTHOR_V3_IDENTITY
    assert man["market"]["market_through"] == "2026-11"


def test_fixture_is_the_author_v3_0_publication():
    raw = _v3_workbook_raw()
    meta = dict(zip(raw["Metadata"]["Field"], raw["Metadata"]["Value"]))
    assert meta["Model identity"] == "ADAA_INTEGRATED_USD_V3_0" and meta["Authority"] == "SHADOW_ONLY"
    order = [c.strip() for c in meta["Universe order"].split(",")]
    assert sorted(order) == sorted(V3_COLS) and order[-2:] == ["PDBC", "USDU"]
    core = raw["Core Portfolio"]
    pub = core[core["Status"] != "PREVIEW"]
    assert sorted(pub["Signal Month"]) == V3_MONTHS and pub["Signal Month"].is_unique      # 115 months
    w = pub[V3_COLS].astype(float)
    assert (w >= -1e-12).all().all() and ((w.sum(axis=1) - 1).abs() < 1e-9).all()
    ref = NEW.normalize_reference_workbook(raw)                  # the engine reads it as the V3 form
    assert ref is not None and NEW.author_is_v3(ref)


def test_market_inputs_cover_every_v3_month(inputs):
    m, u, f2r, tfaa = inputs
    assert m.index[-1] == pd.Period("2026-11", "M") and m.index[0] <= pd.Period("2016-05", "M")
    assert m.loc[pd.Period("2016-05", "M"):].notna().all().all()
    assert u.index[-1] == pd.Period("2026-11", "M")
    assert [str(p) for p in u[u.isna()].index] == ["2025-10"]     # never published; the engine carries it
    for sm in V3_MONTHS:
        assert f2r[sm]["src"] == "F2R_PUBLISHED" and tfaa[sm]["src"] == "TFAA_PUBLISHED", sm


# ── 2. the 115-month checks, offline ─────────────────────────────────────────
def test_engine_reproduces_the_author_v3_0_core_on_115_months_offline(inputs, monkeypatch):
    """The engine's own live check (validate_definition through the V3 bridge) on the frozen inputs."""
    monkeypatch.setattr(NEW, "CORE_DEFINITION", "v2_0")
    m, u, f2r, tfaa = inputs
    ref = NEW.normalize_reference_workbook(_v3_workbook_raw())
    v = NEW.validate_definition(m, u, f2r, tfaa, ref, "2017-03", pd.Period("2026-11", "M"))
    assert v["author_model"] == "ADAA_INTEGRATED_USD_V3_0" and "V3 bridge" in v["basis"]
    assert v["skipped"] == [] and v["mismatches"] == []
    assert v["months_checked"] == v["exact_matches"] == 115, v
    assert v["max_abs_diff"] < 1e-12


def test_every_month_leaves_exactly_one_df_allocation(inputs):
    """Month by month: non-DF assets match and the remainder is one Defense First allocation
    (15% x 40/30/20/10 on TLT/GLD/PDBC/USDU by rank, failures to SPY)."""
    ref = NEW.normalize_reference_workbook(_v3_workbook_raw())
    seen = set()
    for sm in V3_MONTHS:
        core, laa, f2w = _parts(inputs, sm)
        dev, df = NEW.v3_bridge(core, laa, f2w, NEW._author_core(ref, sm))
        assert dev < 1e-12 and df is not None, (sm, dev)
        assert math.isclose(sum(df.values()), 1.0) and set(df) <= set(NEW.DF_ASSETS) | {NEW.DF_FALLBACK}
        seen.add(tuple(sorted(df.items())))
    assert len(seen) > 10                                     # DF really rotates; not one constant row


def test_engine_reproduces_the_author_v2_0_core_offline(inputs, monkeypatch):
    """The same frozen inputs also reproduce the author's last V2.0 workbook (57caa8b) on every month
    it published: the V3 result above is not an artefact of the inputs."""
    monkeypatch.setattr(NEW, "CORE_DEFINITION", "v2_0")
    m, u, f2r, tfaa = inputs
    ref = {"Core Portfolio": _csv("author_v2_core.csv")}
    assert not NEW.author_is_v3(ref)
    n = int((ref["Core Portfolio"]["Status"] != "PREVIEW").sum())
    v = NEW.validate_definition(m, u, f2r, tfaa, ref, "2017-03", pd.Period("2026-11", "M"))
    assert v["author_model"] == "v2_form" and v["skipped"] == []
    assert v["months_checked"] == v["exact_matches"] == n >= 115, v


# ── 3. the offline check is not vacuous ──────────────────────────────────────
@pytest.mark.parametrize("src,dst,amount", [("BIL", "QQQ", 0.01),            # a plain change
                                            ("BIL", "TLT", 0.15 / 6),         # one HAA slot onto a DF asset
                                            ("BIL", "SPY", 7 / 60 / 6)])      # one ADM/FAA slot
def test_a_changed_author_row_is_caught(inputs, monkeypatch, src, dst, amount):
    monkeypatch.setattr(NEW, "CORE_DEFINITION", "v2_0")
    m, u, f2r, tfaa = inputs
    raw = _v3_workbook_raw()
    core = raw["Core Portfolio"]
    k = core.index[(core["Status"] != "PREVIEW") & (core["Signal Month"] == "2026-11")][0]
    if core.at[k, src] < amount:                             # move weight the row actually holds
        src = max(V3_COLS, key=lambda a: core.at[k, a])
    core.at[k, src] -= amount
    core.at[k, dst] += amount
    v = NEW.validate_definition(m, u, f2r, tfaa, NEW.normalize_reference_workbook(raw), "2017-03",
                                pd.Period("2026-11", "M"))
    assert v["exact_matches"] == 114 and [x["signal_month"] for x in v["mismatches"]] == ["2026-11"]


def test_a_changed_market_input_is_caught(inputs, monkeypatch):
    """A wrong price shows up: the fixture really drives the comparison."""
    monkeypatch.setattr(NEW, "CORE_DEFINITION", "v2_0")
    m, u, f2r, tfaa = inputs
    bad = m.copy()
    bad.loc[pd.Period("2026-10", "M"):, "SPY"] *= 0.5            # SPY halves in the last two months
    ref = NEW.normalize_reference_workbook(_v3_workbook_raw())
    v = NEW.validate_definition(bad, u, f2r, tfaa, ref, "2017-03", pd.Period("2026-11", "M"))
    assert v["exact_matches"] < 115
