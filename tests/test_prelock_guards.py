"""Pre-lock sanity (weights in saved form, turnover vs the previous official) and the daily heartbeat."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness as H  # noqa: E402
from test_reference_only import _core_wb, _run_at, _utc, wb  # noqa: E402

NEW = H.NEW
sys.path.insert(0, str(H.ROOT / "tools"))
import heartbeat as HB  # noqa: E402
import notify_message as NOTIFY  # noqa: E402

COMMITTED_LOCK = H.ROOT / "docs" / "data" / "official_history.json"


def _rec(core=None, rb=1.0, sm="2026-11"):
    core = core or {"SPY": 0.6, "AGG": 0.4}
    full = {a: float(core.get(a, 0)) for a in NEW.UNIVERSE}
    ad = {a: full[a] * rb for a in NEW.UNIVERSE}
    ad["BIL"] += 1 - rb
    return {"signal_month": sm, "risk_budget": rb, "core": full, "adaptive": ad}


# ───────────────────────────────────────────── lock_sanity (unit)
def test_sane_record_has_no_problems():
    assert NEW.lock_sanity(_rec(), None) == ([], [])
    assert NEW.lock_sanity(_rec(rb=0.7), _rec(sm="2026-10")) == ([], [])


@pytest.mark.parametrize("mutate, needle", [
    (lambda d: d["core"].update(SPY=0.61), "core weights sum"),
    (lambda d: d["adaptive"].update(SPY=-0.01, AGG=0.41), "negative weight"),
    (lambda d: d["core"].update(XYZ=0.0), "malformed"),
    (lambda d: d["adaptive"].update(SPY=float("nan")), "malformed"),
    (lambda d: d.update(adaptive={}), "malformed"),
    (lambda d: d["adaptive"].update(SPY=0.5, BIL=0.1), "adaptive != core x RB"),
])
def test_malformed_weights_are_hard_problems(mutate, needle):
    d = _rec()
    mutate(d)
    hard, soft = NEW.lock_sanity(d, _rec(sm="2026-10"))
    assert any(needle in h for h in hard), hard
    assert soft == []                                   # turnover is not judged on a broken record


def test_turnover_limit_is_soft_and_one_way():
    prev = _rec({"SPY": 1.0}, sm="2026-10")
    assert NEW.target_turnover(_rec({"AGG": 1.0})["adaptive"], prev["adaptive"]) == pytest.approx(1.0)
    assert NEW.target_turnover(_rec()["adaptive"], None) is None
    hard, soft = NEW.lock_sanity(_rec({"AGG": 1.0}), prev)                  # 100% one-way
    assert hard == [] and len(soft) == 1 and "turnover 100.0% vs 2026-10" in soft[0]
    near = _rec({"SPY": 1 - NEW.MAX_LOCK_TURNOVER + 0.01, "AGG": NEW.MAX_LOCK_TURNOVER - 0.01})
    assert NEW.lock_sanity(near, prev) == ([], [])                          # just under the limit passes
    assert NEW.MAX_LOCK_TURNOVER == 0.85 and NEW.LOCK_WEIGHT_TOL == 1e-8


def test_limit_sits_above_every_committed_official_month(capsys):
    """Evidence on our own lock (CI reads it; nothing is printed but the statistic)."""
    if not COMMITTED_LOCK.exists():
        pytest.skip("no committed lock in this checkout")
    hist = json.loads(COMMITTED_LOCK.read_text(encoding="utf-8"))
    t = [(b["signal_month"], NEW.target_turnover(b["adaptive"], a["adaptive"])) for a, b in zip(hist, hist[1:])]
    accepted = {d["signal_month"] for d in hist if (d.get("manual_release") or {}).get("sanity_override")}
    worst = max(t, key=lambda x: x[1]) if t else (None, 0.0)
    judged = [x for m, x in t if m not in accepted]       # a month a reviewed release accepted stays in the
    if accepted:                                          # notice, but never fails CI (the lock is append-only)
        print(f"months locked over the limit by reviewed release: {sorted(accepted)}")
    with capsys.disabled():
        print(f"\n::notice::committed lock {len(hist)} months: max one-way turnover {worst[1]:.3f} ({worst[0]}), "
              f"months above 0.5: {sum(x > 0.5 for _, x in t)}, limit {NEW.MAX_LOCK_TURNOVER}, "
              f"top 5: {[(m, round(x, 3)) for m, x in sorted(t, key=lambda y: -y[1])[:5]]}")
    assert max(judged, default=0.0) <= NEW.MAX_LOCK_TURNOVER


# ───────────────────────────────────────────── engine: hold, alert, block, reviewed release
@pytest.fixture(scope="module")
def dl():
    daily, un = H.synthetic_market(end="2026-12-02")
    months = sorted(set(daily.index.to_period("M")))
    return {"daily": daily, "un": un,
            "sep": H.f2r_state(months, official="2026-09", preview="2026-10"),
            "oct": H.f2r_state(months, official="2026-10", preview="2026-11")}


def _events():
    return json.loads(NEW.EVENTS_JSON.read_text(encoding="utf-8"))


def test_turnover_hold_alerts_blocks_and_only_a_reviewed_release_locks(dl, tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_ACTOR", "owner")
    p, h, _ = _run_at(dl, tmp_path, _utc(11, 1), dl["sep"], wb(official=None))
    assert h[-1]["signal_month"] == "2026-09"
    lock0 = NEW.LOCK_JSON.read_bytes()
    ref = _core_wb(dl, dl["oct"], ["2026-10"], official=("DEFENSIVE", 0.7122398))
    monkeypatch.setattr(NEW, "MAX_LOCK_TURNOVER", 0.0)          # any change counts as a spike here
    p, h, _ = _run_at(dl, tmp_path, _utc(11, 3), dl["oct"], ref)   # complete data, would lock today
    assert NEW.LOCK_JSON.read_bytes() == lock0 and p["action"]["code"] == "WAIT"
    assert "pre-lock sanity: turnover" in p["action"]["reason"]
    assert [e["event"] for e in p["notify"]] == ["SANITY_HOLD"]       # PENDING went out on 11-01
    assert "잠금 보류" in NOTIFY.message(p)
    p, _, _ = _run_at(dl, tmp_path, _utc(11, 4), dl["oct"], ref)      # no repeated alert
    assert p["notify"] == [] and NEW.LOCK_JSON.read_bytes() == lock0
    p, _, _ = _run_at(dl, tmp_path, _utc(11, 10), dl["oct"], ref)     # day-10 final check
    assert p["action"]["code"] == "HALTED" and NEW.LOCK_JSON.read_bytes() == lock0
    p, h, _ = _run_at(dl, tmp_path, _utc(11, 11, 3, 0), dl["oct"], ref, release="2026-10")
    assert h[-1]["signal_month"] == "2026-10" and h[-1]["origin"] == "MANUAL_RELEASE"
    rel = json.loads(NEW.RELEASES_JSON.read_text(encoding="utf-8"))[-1]
    assert rel["outcome"] == "LOCKED" and rel["checks"]["sanity_override"][0].startswith("turnover")
    assert h[-1]["manual_release"]["sanity_override"] == rel["checks"]["sanity_override"]
    assert "sanity hold accepted: turnover" in [e for e in _events() if e["event"] == "MANUAL_RELEASE"][-1]["detail"]
    rels = json.loads(NEW.RELEASES_JSON.read_text(encoding="utf-8"))
    assert all("sanity_override" not in r["checks"] for r in rels if r["outcome"] != "LOCKED")


def test_normal_turnover_locks_as_before(dl, tmp_path):
    _run_at(dl, tmp_path, _utc(11, 1), dl["sep"], wb(official=None))
    ref = _core_wb(dl, dl["oct"], ["2026-10"], official=("DEFENSIVE", 0.7122398))
    p, h, _ = _run_at(dl, tmp_path, _utc(11, 3), dl["oct"], ref)
    assert h[-1]["signal_month"] == "2026-10" and h[-1]["origin"] == "LIVE"
    assert "SANITY_HOLD" not in [e["event"] for e in _events()]


def test_broken_weights_are_never_released(dl, tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_ACTOR", "owner")
    _run_at(dl, tmp_path, _utc(11, 1), dl["sep"], wb(official=None))
    lock0 = NEW.LOCK_JSON.read_bytes()
    real = NEW.lock_sanity
    monkeypatch.setattr(NEW, "lock_sanity", lambda d, prev: (["core weights sum to 1.0100000000, not 100%"], [])
                        if d["signal_month"] == "2026-10" else real(d, prev))
    ref = _core_wb(dl, dl["oct"], ["2026-10"], official=("DEFENSIVE", 0.7122398))
    _run_at(dl, tmp_path, _utc(11, 10), dl["oct"], ref)
    p, _, _ = _run_at(dl, tmp_path, _utc(11, 11, 3, 0), dl["oct"], ref, release="2026-10")
    assert NEW.LOCK_JSON.read_bytes() == lock0
    assert any(f.startswith("MANUAL_RELEASE_REJECTED 2026-10") and "not 100%" in f for f in p["flags"])


# ───────────────────────────────────────────── heartbeat
def test_heartbeat_schedule_matches_the_workflow():
    wf = yaml.safe_load((H.ROOT / ".github" / "workflows" / "update.yml").read_text(encoding="utf-8"))
    crons = [c["cron"].split() for c in wf[True]["schedule"]]
    assert {(int(c[1]), int(c[0])) for c in crons} == {HB.RUN_UTC}
    assert sorted((c[2], c[4]) for c in crons) == sorted([("28-31", "*"), ("1-10", "*"), ("*", "5")])
    for day in range(1, 32):
        d = datetime(2027, 1, day, tzinfo=timezone.utc)
        assert HB.scheduled_day(d) == (day >= 28 or day <= 10 or d.weekday() == 4), day


@pytest.mark.parametrize("now, nxt", [
    ("2026-12-20T22:47:00", "2026-12-25T22:40:00"),   # Sun -> Fri (outside the lock window)
    ("2026-12-25T22:50:00", "2026-12-28T22:40:00"),   # Fri -> 28th
    ("2027-01-10T22:45:00", "2027-01-15T22:40:00"),   # day 10 -> next Friday
    ("2027-01-31T22:41:00", "2027-02-01T22:40:00"),   # month rollover
    ("2027-01-05T22:30:00", "2027-01-05T22:40:00"),   # before today's slot
])
def test_next_run(now, nxt):
    assert HB.next_run_utc(datetime.fromisoformat(now).replace(tzinfo=timezone.utc)) == \
        datetime.fromisoformat(nxt).replace(tzinfo=timezone.utc)


def test_heartbeat_text():
    now = datetime(2027, 1, 4, 22, 46, tzinfo=timezone.utc)
    st = {"action": {"code": "WAIT", "in_force": "2026-11"}, "operator_halt": False}
    s = HB.text(st, True, True, now)
    assert s.startswith("[PDS-Lite] 🟢 생존 신고 01-05(화) 07:46") and "잠금 대기 (유효 공식 2026-11)" in s
    due = "다음 신고 예정 01-06(수) 07:40(실제로는 몇 시간에서 하루 가까이 늦을 수 있음)"
    assert s.endswith(due) and "\n" not in s
    for ok, commit, lost in [(False, True, False), (True, False, False), (True, True, True)]:   # 🔴 🔴 🟡
        assert HB.text(st, ok, commit, now, state_alert_failed=lost).endswith(due)
    assert "🔴" in HB.text(st, False, True, now) and "파이프라인 실패" in HB.text(st, False, True, now)
    assert "결과 저장(커밋) 실패" in HB.text(st, True, False, now)
    assert "PDS_HALT 켜짐" in HB.text(dict(st, operator_halt=True), True, True, now)
    assert "판단 없음" in HB.text({}, True, True, now)
    y = HB.text(st, True, True, now, state_alert_failed=True)
    assert y.startswith("[PDS-Lite] 🟡") and "상태 알림 전달 실패" in y


@pytest.mark.parametrize("env, sends", [
    ({"RUN_OUTCOME": "success", "TG_OUTCOME": "", "TGFAIL_OUTCOME": ""}, True),
    ({"RUN_OUTCOME": "success", "TG_OUTCOME": "skipped", "TGFAIL_OUTCOME": "skipped"}, True),
    ({"RUN_OUTCOME": "failure", "TG_OUTCOME": "skipped", "TGFAIL_OUTCOME": "failure"}, True),
    ({"RUN_OUTCOME": "success", "TG_OUTCOME": "success"}, False),        # state alert already went out
    ({"RUN_OUTCOME": "failure", "TGFAIL_OUTCOME": "success"}, False),    # failure alert already went out
    ({"RUN_OUTCOME": "success", "TG_OUTCOME": "failure"}, True),         # state alert lost -> 🟡 line
])
def test_heartbeat_sends_only_when_nothing_else_arrived(tmp_path, monkeypatch, env, sends):
    sent = []
    monkeypatch.setattr(HB.send_alert, "telegram", lambda text, token, chat: (sent.append(text) or True, ""))
    for k in ("TG_OUTCOME", "TGFAIL_OUTCOME", "COMMIT_OUTCOME"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("TG_TOKEN", "x" * 20)
    monkeypatch.setenv("TG_CHAT", "1")
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    st = tmp_path / "run_status.json"
    st.write_text(json.dumps({"action": {"code": "FOLLOW_OFFICIAL", "in_force": "2026-11"}}), encoding="utf-8")
    assert HB.main(["--status", str(st), "--now", "2026-12-25T22:45:00Z"]) == 0
    assert bool(sent) == sends
    if sends and env["RUN_OUTCOME"] == "failure":
        assert "🔴" in sent[0]
    if sends and env.get("TG_OUTCOME") == "failure":
        assert "🟡" in sent[0]


def test_heartbeat_undelivered_and_no_secret(tmp_path, monkeypatch):
    monkeypatch.setattr(HB.send_alert, "telegram", lambda *a: (False, "HTTP 502"))
    for k in ("TG_OUTCOME", "TGFAIL_OUTCOME"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("RUN_OUTCOME", "success")
    monkeypatch.setenv("TG_TOKEN", "x" * 20)
    monkeypatch.setenv("TG_CHAT", "1")
    assert HB.main(["--status", str(tmp_path / "none.json")]) == 3
    monkeypatch.setenv("TG_TOKEN", "")
    assert HB.main(["--status", str(tmp_path / "none.json")]) == 0


def test_heartbeat_step_in_the_workflow():
    wf = yaml.safe_load((H.ROOT / ".github" / "workflows" / "update.yml").read_text(encoding="utf-8"))
    steps = wf["jobs"]["run"]["steps"]
    names = [s.get("name") or s.get("uses") for s in steps]
    hb = steps[names.index("Heartbeat (one Telegram line per scheduled run)")]
    assert "always()" in hb["if"] and "github.event_name == 'schedule'" in hb["if"]
    assert hb["continue-on-error"] is True and hb["run"] == "python tools/heartbeat.py"
    assert hb["env"]["TG_OUTCOME"] == "${{ steps.tg.outcome }}"
    assert hb["env"]["TGFAIL_OUTCOME"] == "${{ steps.tgfail.outcome }}"
    assert names.index("Record alert delivery failure") < names.index(hb["name"]) < len(names) - 1
    assert names[-1] == "actions/upload-artifact@v6"
