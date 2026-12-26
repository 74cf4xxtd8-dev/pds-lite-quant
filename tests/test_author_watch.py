"""Author publication watch (tools/author_watch.py): tells 'not yet' / 'stopped' / 'changed' apart and
stays isolated from the lock (reference only; no network in these tests)."""
from __future__ import annotations

import io
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness as H  # noqa: E402

sys.path.insert(0, str(H.ROOT / "tools"))
import author_watch as W  # noqa: E402

U = H.U


def at(day: int, hour: int = 22, month: int = 1, year: int = 2027) -> datetime:
    return datetime(year, month, day, hour, 40, tzinfo=timezone.utc)


def obs(latest="2026-12", commit=None, fetched=True, read_error=None, identity=None, digests=None):
    ok = fetched and not read_error
    return {"fetched": fetched, "read_error": read_error, "latest_month": latest if ok else None,
            "identity": (identity if identity is not None else {"Model identity": "ADAA_INTEGRATED_USD_V3_0"}) if ok else None,
            "month_digests": (digests if digests is not None else {"2026-11": "a", "2026-12": "b"}) if ok else None,
            "sha256": "0" * 64, "path_commit": {"sha": "x", "date": commit, "message": "m"} if commit else None}


def all3(**kw):
    return {"workbook": obs(**kw), "f2r": obs(**kw), "tfaa": obs(**kw)}


# ---------------------------------------------------------------- classification
def test_published_when_expected_month_is_out():
    assert W.classify(obs("2026-12"), "2026-12", at(4)) == "PUBLISHED"


def test_not_yet_before_the_deadline_even_without_commits():
    assert W.classify(obs("2026-11"), "2026-12", at(9)) == "NOT_YET"
    assert W.classify(obs("2026-11", commit="2026-11-03T01:00:00Z"), "2026-12", at(9)) == "NOT_YET"


def test_late_after_deadline_when_author_still_commits_to_the_file():
    o = obs("2026-11", commit="2027-01-05T03:00:00Z")
    assert W.classify(o, "2026-12", at(11)) == "LATE"


def test_late_after_deadline_when_commit_history_unknown():
    assert W.classify(obs("2026-11", commit=None), "2026-12", at(11)) == "LATE"


def test_stall_suspect_after_deadline_without_commit_since_month_end():
    o = obs("2026-11", commit="2026-12-03T03:00:00Z")      # last touched for the November release
    assert W.classify(o, "2026-12", at(11)) == "STALL_SUSPECT"


def test_stall_suspect_two_months_behind_regardless_of_day():
    assert W.classify(obs("2026-10", commit="2027-01-02T00:00:00Z"), "2026-12", at(3)) == "STALL_SUSPECT"


def test_unreachable_and_format_changed_are_separate():
    assert W.classify(obs(fetched=False), "2026-12", at(3)) == "UNREACHABLE"
    assert W.classify(obs(read_error="ValueError: x"), "2026-12", at(3)) == "FORMAT_CHANGED"


def test_expected_month_is_last_complete_calendar_month():
    assert W.expected_month(at(1)) == "2026-12"
    assert W.expected_month(datetime(2026, 12, 31, 23, tzinfo=timezone.utc)) == "2026-11"


# ---------------------------------------------------------------- record and events
def test_first_run_has_no_events_when_everything_is_published_and_records_baseline():
    r = W.update(None, all3(), {"a-policy.json": "1"}, at(4))
    assert r["events"] == []
    assert r["baseline_at_utc"] == r["first_seen"]["workbook"]["2026-12"]
    assert r["latest"]["policy_files"] == {"a-policy.json": "1"}


def test_status_transitions_are_recorded_once():
    r = W.update(None, all3(latest="2026-11"), None, at(5))
    first = [e for e in r["events"] if e["event"] == "STATUS_CHANGED"]
    assert {e["source"] for e in first} == {"workbook", "f2r", "tfaa"} and all(e["detail"]["to"] == "NOT_YET" for e in first)
    r2 = W.update(r, all3(latest="2026-11"), None, at(6))
    assert r2["events"] == r["events"]                     # same status, no new event
    r3 = W.update(r2, all3(latest="2026-11", commit="2026-12-02T00:00:00Z"), None, at(11))
    new = r3["events"][len(r2["events"]):]
    assert [(e["source"], e["detail"]["from"], e["detail"]["to"]) for e in new] == \
        [(s, "NOT_YET", "STALL_SUSPECT") for s in ("workbook", "f2r", "tfaa")]


def test_definition_change_is_recorded_with_the_difference():
    r = W.update(None, all3(), None, at(4))
    o = all3()
    o["workbook"] = obs(identity={"Model identity": "ADAA_INTEGRATED_USD_V3_1"})
    r2 = W.update(r, o, None, at(5))
    ev = [e for e in r2["events"] if e["event"] == "DEFINITION_CHANGED"]
    assert len(ev) == 1 and ev[0]["source"] == "workbook"
    assert ev[0]["detail"] == {"Model identity": {"from": "ADAA_INTEGRATED_USD_V3_0", "to": "ADAA_INTEGRATED_USD_V3_1"}}


def test_history_rewrite_is_recorded_but_a_new_month_is_not():
    r = W.update(None, all3(digests={"2026-11": "a"}, latest="2026-11"), None, at(4, month=12, year=2026))
    r2 = W.update(r, all3(digests={"2026-11": "a", "2026-12": "b"}), None, at(4))
    assert not [e for e in r2["events"] if e["event"] == "HISTORY_REWRITTEN"]
    r3 = W.update(r2, all3(digests={"2026-11": "CHANGED", "2026-12": "b"}), None, at(5))
    ev = [e for e in r3["events"] if e["event"] == "HISTORY_REWRITTEN"]
    assert len(ev) == 3 and ev[0]["detail"]["months_changed"] == 1 and ev[0]["detail"]["first"] == "2026-11"


def test_policy_file_changes_and_unknown_policy_list():
    r = W.update(None, all3(), {"adaa-pds-public-model-v3-policy.json": "1"}, at(4))
    r2 = W.update(r, all3(), None, at(5))                  # API failed: keep last known, no event
    assert r2["latest"]["policy_files"] == {"adaa-pds-public-model-v3-policy.json": "1"} and r2["events"] == []
    r3 = W.update(r2, all3(), {"adaa-pds-public-model-v3-policy.json": "2", "v4-policy.json": "9"}, at(6))
    ev = [e for e in r3["events"] if e["event"] == "POLICY_FILES_CHANGED"]
    assert ev[0]["detail"] == {"added": ["v4-policy.json"], "removed": [], "changed": ["adaa-pds-public-model-v3-policy.json"]}


def test_unreachable_since_persists_through_the_streak():
    r = W.update(None, all3(fetched=False), None, at(3))
    r2 = W.update(r, all3(fetched=False), None, at(4))
    assert r2["latest"]["sources"]["f2r"]["unreachable_since"] == r["latest"]["sources"]["f2r"]["unreachable_since"]


def test_events_and_first_seen_are_append_only():
    r = W.update(None, all3(latest="2026-11"), None, at(5))
    bad = json.loads(json.dumps(r))
    bad["events"] = []
    with pytest.raises(RuntimeError):
        W.check_append_only(r, bad)
    bad = json.loads(json.dumps(r))
    bad["first_seen"]["f2r"]["2026-11"] = "other"
    with pytest.raises(RuntimeError):
        W.check_append_only(r, bad)


def test_recent_is_bounded():
    r = None
    for k in range(W.RECENT_KEEP + 5):
        r = W.update(r, all3(), None, at(1 + k % 28))
    assert len(r["recent"]) == W.RECENT_KEEP


# ---------------------------------------------------------------- readers on author-shaped inputs
def _xlsx(sheets: dict) -> bytes:
    b = io.BytesIO()
    with pd.ExcelWriter(b) as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
    return b.getvalue()


def test_read_workbook_latest_published_month_identity_and_digests():
    w = {t: 1.0 / len(U) for t in U}
    wb = H.author_workbook([("OFFICIAL", "2026-11", "NORMAL", 1.0), ("PREVIEW", "2026-12", "NORMAL", 1.0)],
                           {("HISTORY", "2026-10"): w, ("OFFICIAL", "2026-11"): w, ("PREVIEW", "2026-12"): w})
    wb["Metadata"] = pd.DataFrame({"Field": ["Model identity", "Authority"], "Value": ["X_V9", "SHADOW_ONLY"]})
    latest, ident, dig = W.read_workbook(_xlsx(wb))
    assert latest == "2026-11"                              # PREVIEW is not a publication
    assert ident["Model identity"] == "X_V9" and ident["Authority"] == "SHADOW_ONLY"
    assert set(dig) == {"Core Portfolio|2026-10", "Core Portfolio|2026-11", "Adaptive Portfolio|2026-11"}


def test_read_f2r_and_tfaa_shapes():
    months = [str(p) for p in pd.period_range("2026-01", "2026-11", freq="M")]
    f2r = H.f2r_state(months, official="2026-10")
    latest, ident, dig = W.read_f2r(json.dumps(f2r).encode())
    assert latest == "2026-10" and "2026-09" in dig and ident["keys"] == sorted(f2r)
    page = "<script>const D=" + json.dumps(H.tfaa_state(months[:-1], official=months[-1])) + ";</script>"
    latest, ident, dig = W.read_tfaa(page.encode())
    assert latest == "2026-11" and ident["schema"] == H.NEW.TFAA_SCHEMA


def test_observe_marks_unreadable_and_unreachable(monkeypatch):
    monkeypatch.setattr(W, "api_get", lambda p: (_ for _ in ()).throw(RuntimeError("no api")))
    monkeypatch.setattr(W, "http_get", lambda u: b"<html>no data object</html>")
    o = W.observe("tfaa", W.RP.TFAA_PAGE_URL)
    assert o["fetched"] and o["read_error"] and o["path_commit"] is None
    monkeypatch.setattr(W, "http_get", lambda u: (_ for _ in ()).throw(OSError("404")))
    o = W.observe("f2r", W.RP.F2R_STATE_URL)
    assert not o["fetched"] and "404" in o["fetch_error"]


# ---------------------------------------------------------------- isolation from the lock
def test_main_never_fails_and_writes_only_its_own_file(tmp_path, monkeypatch):
    out = tmp_path / "author_watch.json"
    monkeypatch.setattr(W, "api_get", lambda p: (_ for _ in ()).throw(RuntimeError("no api")))
    monkeypatch.setattr(W, "http_get", lambda u: (_ for _ in ()).throw(OSError("offline")))
    monkeypatch.setattr(W.RP, "OPERATOR_HALT", False)
    assert W.main(["--out", str(out)]) == 0
    assert [p.name for p in tmp_path.iterdir()] == ["author_watch.json"]
    rec = json.loads(out.read_text(encoding="utf-8"))
    assert {v["status"] for v in rec["latest"]["sources"].values()} == {"UNREACHABLE"}
    out.write_text('{"schema": "something-else"}', encoding="utf-8")      # unreadable previous record
    assert W.main(["--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == '{"schema": "something-else"}'   # kept, not overwritten


def test_main_does_nothing_under_operator_halt(tmp_path, monkeypatch):
    monkeypatch.setattr(W.RP, "OPERATOR_HALT", True)
    monkeypatch.setattr(W, "http_get", lambda u: pytest.fail("no fetch under PDS_HALT"))
    assert W.main(["--out", str(tmp_path / "a.json")]) == 0
    assert not list(tmp_path.iterdir())


def test_pipeline_never_reads_the_watch_record():
    src = (H.ROOT / "run_pipeline.py").read_text(encoding="utf-8")
    assert "author_watch" not in src and "author-watch" not in src


def test_workflow_runs_the_watch_after_the_pipeline_and_never_fails_the_job():
    import yaml
    text = (H.ROOT / ".github" / "workflows" / "update.yml").read_text(encoding="utf-8")
    steps = yaml.safe_load(text)["jobs"]["run"]["steps"]
    names = [st.get("name", "") for st in steps]
    i_run = next(i for i, st in enumerate(steps) if "python run_pipeline.py" in str(st.get("run", "")))
    i_watch = next(i for i, st in enumerate(steps) if "tools/author_watch.py" in str(st.get("run", "")))
    assert i_run < i_watch < names.index("Commit if changed")
    st = steps[i_watch]
    assert st["continue-on-error"] is True and st["if"] == "steps.run.outcome == 'success'"
    assert st["timeout-minutes"] <= 3 and "id" not in st            # no output a later step could consume
    assert st["env"]["PDS_HALT"] == "${{ vars.PDS_HALT || '' }}"
    assert steps[i_run]["env"]["PDS_HALT"] == st["env"]["PDS_HALT"]   # same halt view as the pipeline
    assert "author_watch" not in str([x for i, x in enumerate(steps) if i != i_watch])


# ---------------------------------------------------------------- review fixes (no false events)
def test_routine_monthly_publication_cycle_records_no_events():
    r = W.update(None, all3(latest="2026-11", digests={"2026-11": "a"}), None, at(30, month=12, year=2026))
    r = W.update(r, all3(latest="2026-11", digests={"2026-11": "a"}), None, at(2))      # PUBLISHED -> NOT_YET
    r = W.update(r, all3(latest="2026-12", digests={"2026-11": "a", "2026-12": "b"}), None, at(4))
    assert r["events"] == []
    assert r["first_seen"]["f2r"]["2026-12"] == at(4).isoformat(timespec="seconds")


def test_adaptive_row_arriving_after_core_is_not_a_rewrite():
    w = {t: 1.0 / len(U) for t in U}
    core = {("HISTORY", "2026-10"): w, ("OFFICIAL", "2026-11"): w}
    a1 = H.author_workbook([("HISTORY", "2026-10", "NORMAL", 1.0)], core)
    a2 = H.author_workbook([("HISTORY", "2026-10", "NORMAL", 1.0), ("OFFICIAL", "2026-11", "DEFENSIVE", 0.55)], core)
    o1, o2 = all3(latest="2026-11"), all3(latest="2026-11")
    _, _, o1["workbook"]["month_digests"] = W.read_workbook(_xlsx(a1))
    _, _, o2["workbook"]["month_digests"] = W.read_workbook(_xlsx(a2))
    r = W.update(None, o1, None, at(4, month=12, year=2026))
    r = W.update(r, o2, None, at(6, month=12, year=2026))
    assert not [e for e in r["events"] if e["event"] == "HISTORY_REWRITTEN"]


def test_float_noise_below_1e6_is_not_a_rewrite_but_a_real_change_is():
    base = {"SPY": 0.25, "TLT": 0.75}
    d0 = W._digest({k: round(v, W.DIGEST_DECIMALS) + 0.0 for k, v in base.items()})
    d1 = W._digest({k: round(v + 3e-12, W.DIGEST_DECIMALS) + 0.0 for k, v in base.items()})
    d2 = W._digest({k: round(v + 0.025, W.DIGEST_DECIMALS) + 0.0 for k, v in base.items()})
    assert d0 == d1 != d2


def test_tfaa_month_dropping_out_of_the_book_is_not_a_rewrite():
    r = W.update(None, all3(digests={"2026-11": "a", "2026-12": "b"}), None, at(4))
    o = all3(digests={"2026-12": "b"})
    r2 = W.update(r, o, None, at(5))
    ev = [e for e in r2["events"] if e["event"] == "HISTORY_REWRITTEN"]
    assert {e["source"] for e in ev} == {"workbook", "f2r"}


def test_change_made_during_an_outage_is_reported_when_it_ends():
    r = W.update(None, all3(), None, at(4))
    r = W.update(r, all3(fetched=False), None, at(5))
    assert r["latest"]["sources"]["workbook"]["last_good"]["identity"] == {"Model identity": "ADAA_INTEGRATED_USD_V3_0"}
    r = W.update(r, all3(fetched=False), None, at(6))                    # still kept through the streak
    o = all3(identity={"Model identity": "V4"}, digests={"2026-11": "X", "2026-12": "b"})
    r = W.update(r, o, None, at(7))
    kinds = {(e["event"], e["source"]) for e in r["events"]}
    assert ("DEFINITION_CHANGED", "workbook") in kinds and ("HISTORY_REWRITTEN", "workbook") in kinds


def test_two_months_published_at_once_are_both_seen():
    r = W.update(None, all3(latest="2026-10", digests={"2026-10": "a"}), None, at(4, month=11, year=2026))
    r = W.update(r, all3(latest="2026-12", digests={"2026-10": "a", "2026-11": "b", "2026-12": "c"}), None, at(4))
    assert set(r["first_seen"]["f2r"]) == {"2026-10", "2026-11", "2026-12"}


def test_time_budget_marks_sources_unreachable_and_still_saves(tmp_path, monkeypatch):
    monkeypatch.setattr(W.RP, "OPERATOR_HALT", False)
    monkeypatch.setattr(W, "RUN_BUDGET", 0)
    monkeypatch.setattr(W.urllib.request, "urlopen", lambda *a, **k: pytest.fail("no call past the budget"))
    out = tmp_path / "w.json"
    assert W.main(["--out", str(out)]) == 0
    rec = json.loads(out.read_text(encoding="utf-8"))
    assert {v["status"] for v in rec["latest"]["sources"].values()} == {"UNREACHABLE"}
    assert all("budget" in v["fetch_error"] for v in rec["latest"]["sources"].values())
