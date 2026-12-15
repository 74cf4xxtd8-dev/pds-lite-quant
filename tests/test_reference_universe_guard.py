"""An author workbook whose universe no longer matches the engine's is treated as unavailable
(fail-safe hold), not a crash (2026-12-15: DBC -> PDBC, USDU added)."""
from __future__ import annotations

import io
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness as H  # noqa: E402

NEW = H.NEW


def _xlsx(universe):
    cols = ["Status", "Signal Month", "Holding Month"] + list(universe)
    row = ["OFFICIAL", "2026-11", "2026-12"] + [0.0] * len(universe)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf) as w:
        pd.DataFrame([row], columns=cols).to_excel(w, sheet_name="Core Portfolio", index=False)
        pd.DataFrame([row[:3] + ["x", 0.5] + row[3:]], columns=cols[:3] + ["State", "Risk Budget"] + cols[3:]) \
            .to_excel(w, sheet_name="Adaptive Portfolio", index=False)
    return buf.getvalue()


def test_matching_universe_is_returned(monkeypatch):
    monkeypatch.setattr(NEW, "_http_get", lambda url, *a, **k: _xlsx(NEW.UNIVERSE))
    ref = NEW.fetch_reference_workbook()
    assert ref is not None and set(ref) == {"Core Portfolio", "Adaptive Portfolio"}


def test_changed_universe_is_unavailable_not_a_crash(monkeypatch, capsys):
    changed = [a for a in NEW.UNIVERSE if a != "DBC"] + ["PDBC", "USDU"]
    monkeypatch.setattr(NEW, "_http_get", lambda url, *a, **k: _xlsx(changed))
    assert NEW.fetch_reference_workbook() is None
    assert "DBC" in capsys.readouterr().out


def test_engine_holds_when_author_workbook_is_unavailable(tmp_path):
    """With the workbook unavailable (ref None) the engine must not crash and must not release."""
    from datetime import datetime, timezone
    daily, un = H.synthetic_market()
    months = sorted(set(daily.index.to_period("M")))
    f2r = H.f2r_state(months, official="2026-10")
    now = datetime(2026, 11, 1, 0, 0, tzinfo=timezone.utc)
    p, h, files = H.run(NEW, "reference_only", now, tmp_path, daily, un, f2r, None)
    assert "REFERENCE_UNAVAILABLE" in p["flags"]                     # reported, not silent
    assert p["official"]["signal_month"] == "2026-09"                # previous official stays in force
