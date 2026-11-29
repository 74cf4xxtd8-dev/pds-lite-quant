"""Per-account IRP maps (Samsung / NH): coverage, fail-safe on unverified codes, the cap on every locked
month, a pinned 2026-10 target, the legacy "irp" payload key, and that no locked data changed."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness as H  # noqa: E402

rp = H.NEW
ACCOUNTS = ("samsung", "nh")
HISTORY = H.ROOT / "docs" / "data" / "official_history.json"


def _history():
    return sorted(json.loads(HISTORY.read_text(encoding="utf-8")), key=lambda d: d["signal_month"])


def test_maps_cover_universe():
    assert set(rp.IRP_MAPS) == set(ACCOUNTS) == set(rp.IRP_ACCOUNT_NAMES) == set(rp.IRP_VERIFIED)
    for a in ACCOUNTS:
        missing = set(rp.UNIVERSE) - set(rp.IRP_MAPS[a])
        assert not missing, (a, missing)
        for t, (code, name, cls, note) in rp.IRP_MAPS[a].items():
            assert cls in ("RISK", "SAFE") and code and name, (a, t)


def test_codes_verified_and_fail_safe(monkeypatch):
    for a in ACCOUNTS:
        bad = {v[0] for v in rp.IRP_MAPS[a].values()} - set(rp.IRP_VERIFIED[a])
        assert not bad, (a, bad)
        rp.check_irp_map(a)
    w = pd.Series(0.0, index=rp.UNIVERSE)
    w["SPY"] = 1.0
    for a in ACCOUNTS:
        m = dict(rp.IRP_MAPS[a])
        m["SPY"] = ("999999", "미확인 ETF", "RISK", "")
        monkeypatch.setitem(rp.IRP_MAPS, a, m)
        with pytest.raises(RuntimeError, match="not in IRP_VERIFIED"):
            rp.to_irp(w, a)
        monkeypatch.undo()
    with pytest.raises(RuntimeError, match="unknown"):
        rp.to_irp(w, "kb")


def test_all_locked_months_both_accounts():
    hist = _history()
    assert len(hist) >= 116
    cap = rp.IRP_RISK_CAP - rp.IRP_CAP_BUFFER
    passed = {a: 0 for a in ACCOUNTS}
    capped = {a: 0 for a in ACCOUNTS}
    for d in hist:
        for basis in ("core", "adaptive"):
            w = rp.series_from(d[basis])
            for a in ACCOUNTS:
                out = rp.to_irp(w, a)
                ws = [r["weight"] for r in out["rows"]]
                assert abs(sum(ws) - 1) <= 1e-9, (d["signal_month"], basis, a)
                assert min(ws) >= 0, (d["signal_month"], basis, a)
                assert out["risk_after_cap"] <= cap + 1e-12, (d["signal_month"], basis, a)
                passed[a] += 1
                capped[a] += out["moved_to_safe"] > 0
    n = 2 * len(hist)
    assert passed == {a: n for a in ACCOUNTS}
    print(f"\nIRP lock check: {len(hist)} months x core/adaptive -> "
          + ", ".join(f"{a} {passed[a]}/{n} pass, capped {capped[a]}" for a in ACCOUNTS))


SAMSUNG_2026_10 = {"411060": 0.2112, "360750": 0.1874, "329750": 0.1850, "0091C0": 0.0825,
                   "379810": 0.0794, "069500": 0.0665, "182480": 0.0623, "251350": 0.0366,
                   "458250": 0.0262, "458260": 0.0262, "195930": 0.0256, "195980": 0.0110}
NH_SWAP = {"182480": "352560", "458250": "453850", "458260": "468630", "195930": "379790"}
EXPECTED = {"samsung": SAMSUNG_2026_10,
            "nh": {NH_SWAP.get(c, c): v for c, v in SAMSUNG_2026_10.items()}}


@pytest.mark.parametrize("account", ACCOUNTS)
def test_pinned_2026_10_adaptive(account):
    d = next(d for d in _history() if d["signal_month"] == "2026-10")
    assert d["holding_month"] == "2026-11"
    out = rp.to_irp(rp.series_from(d["adaptive"]), account)
    got = {r["code"]: round(r["weight"], 4) for r in out["rows"]}
    assert got == EXPECTED[account]
    assert round(out["risk_after_cap"], 3) == 0.680


def test_payload_irp_accounts_and_legacy_key():
    hist = _history()
    b = rp._block(hist[-1], hist[-2]["adaptive"])
    assert set(b["irp_accounts"]) == set(ACCOUNTS)
    for a in ACCOUNTS:
        assert set(b["irp_accounts"][a]) == {"core", "adaptive"}
        assert b["irp_accounts"][a]["adaptive"]["account"] == a
    assert b["irp"] == b["irp_accounts"]["samsung"]
    json.dumps(b, ensure_ascii=False)          # payload stays serialisable


def test_locked_data_unchanged_vs_main():
    def git(*args):
        return subprocess.run(["git", *args], cwd=H.ROOT, capture_output=True, text=True)
    base = git("merge-base", "HEAD", "origin/main")
    if base.returncode != 0:
        pytest.skip("origin/main not available: " + base.stderr.strip())
    diff = git("diff", "--stat", base.stdout.strip(), "HEAD", "--", "docs/data")
    assert diff.returncode == 0, diff.stderr
    assert diff.stdout.strip() == "", diff.stdout
