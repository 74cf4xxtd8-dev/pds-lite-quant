"""TFAA_UNAVAILABLE that lasts about two days raises one alert (alert only; no lock/target effect)."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness as H  # noqa: E402

sys.path.insert(0, str(H.ROOT / "tools"))
import notify_message as NOTIFY  # noqa: E402
import record_run_status as RS  # noqa: E402

T0 = datetime(2026, 12, 20, 22, 45, tzinfo=timezone.utc)


def run(prev, hours, unavailable=True, ok=True):
    res = {"generated_at_utc": "x", "notify": [], "action": None, "official": {"signal_month": "2026-11"},
           "flags": ["TFAA_UNAVAILABLE"] if unavailable else []}
    return RS.build(prev, ok, res if ok else None, [], "schedule", "u", T0 + timedelta(hours=hours))


def events(out):
    return [e["event"] for e in out["notify"]]


def chain(hours, **kw):
    prev = None
    outs = []
    for h in hours:
        prev = run(prev, h, **kw)
        outs.append(prev)
    return outs


def test_alert_comes_once_after_two_days():
    outs = chain([0, 24, 48, 72, 96])
    assert [events(o) for o in outs] == [[], [], ["TFAA_UNAVAILABLE_PERSISTENT"], [], []]
    assert outs[-1]["tfaa_unavailable"]["alerted"] is True


def test_one_day_is_not_enough():
    assert all(not events(o) for o in chain([0, 24]))


def test_a_good_run_resets_the_streak_and_recovery_is_announced_once():
    outs = chain([0, 24, 48])
    ok = run(outs[-1], 72, unavailable=False)
    assert events(ok) == ["TFAA_RECOVERED"] and ok["tfaa_unavailable"] == {"since": None, "alerted": False}
    again = run(ok, 96, unavailable=False)
    assert events(again) == []
    restart = run(again, 120)                                 # a new streak starts from scratch
    assert events(restart) == [] and restart["tfaa_unavailable"]["since"] != outs[-1]["tfaa_unavailable"]["since"]


def test_no_recovery_notice_without_an_earlier_alert():
    outs = chain([0, 24])
    assert events(run(outs[-1], 48, unavailable=False)) == []


def test_failed_runs_neither_break_nor_extend_the_streak():
    a, b = chain([0, 24])
    failed = run(b, 36, ok=False)
    assert failed["tfaa_unavailable"] == b["tfaa_unavailable"] and failed["notify"] == []
    assert events(run(failed, 48)) == ["TFAA_UNAVAILABLE_PERSISTENT"]


def test_undelivered_alert_is_resent_with_the_next_run():
    outs = chain([0, 24, 48])
    lost = dict(outs[-1], notify_pending=outs[-1]["notify"])
    nxt = run(lost, 72)
    assert [e.get("resend") for e in nxt["notify"]] == [True] and events(nxt) == ["TFAA_UNAVAILABLE_PERSISTENT"]


def test_runs_from_before_this_change_do_not_count():
    old = {"recent": [{"ok": True, "at_utc": T0.isoformat()}, {"ok": True, "at_utc": (T0 + timedelta(hours=24)).isoformat()}]}
    assert events(run(old, 48)) == []


def test_message_text():
    out = chain([0, 24, 48])[-1]
    text = NOTIFY.message({"notify": out["notify"], "action": {}}, "")
    assert "TFAA" in text and "이틀" in text
    rec = NOTIFY.message({"notify": [{"event": "TFAA_RECOVERED", "signal_month": "2026-11", "detail": "d"}]})
    assert "다시 읽었습니다" in rec


def test_run_pipeline_exposes_the_flag_in_run_result():
    src = (H.ROOT / "run_pipeline.py").read_text(encoding="utf-8")
    assert '"flags": [f for f in payload.get("flags") or [] if f == "TFAA_UNAVAILABLE"]' in src
    assert '"tfaa_checked"' in src


def test_long_outage_alerts_only_once_even_past_the_recent_cap():
    outs = chain([24 * d for d in range(RS.RECENT_KEEP + 15)])
    assert sum(events(o).count("TFAA_UNAVAILABLE_PERSISTENT") for o in outs) == 1


def test_unchecked_runs_neither_recover_nor_break_the_streak():
    a, b, c = chain([0, 24, 48])                              # alerted at 48h
    res = {"generated_at_utc": "x", "notify": [], "action": None, "flags": [], "tfaa_checked": False}
    ref = RS.build(c, True, res, [], "workflow_dispatch", "u", T0 + timedelta(hours=60))
    assert events(ref) == [] and ref["tfaa_unavailable"] == c["tfaa_unavailable"]
    assert events(run(ref, 72, unavailable=False)) == ["TFAA_RECOVERED"]
    gap = RS.build(b, True, None, [], "schedule", "u", T0 + timedelta(hours=36))   # ok but no result file
    assert events(run(gap, 48)) == ["TFAA_UNAVAILABLE_PERSISTENT"]


def test_threshold_boundary():
    prev = run(None, 0)
    assert events(run(prev, 44.9)) == [] and events(run(prev, 45)) == ["TFAA_UNAVAILABLE_PERSISTENT"]


def test_event_goes_through_send_alert(tmp_path, monkeypatch):
    import json
    import send_alert as SA
    out = chain([0, 24, 48])[-1]
    st = tmp_path / "run_status.json"
    st.write_text(json.dumps(out), encoding="utf-8")
    monkeypatch.delenv("TG_TOKEN", raising=False)
    assert SA.main(["state", "--status", str(st)]) == 0
