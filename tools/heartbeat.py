"""One Telegram line per scheduled update-portfolio run, success or failure (daily heartbeat).

    python tools/heartbeat.py [--status docs/data/run_status.json] [--now 2026-12-21T22:45:00Z]

Why: every other alert is sent by a run.  A run that never started (schedule dropped, workflow
disabled, Actions outage) sends nothing, and silence looks like "nothing changed".  With one line
from every scheduled run the owner can see a missing day.  GitHub starts the schedule late (3.0 to
23.1 hours over the 17 scheduled runs of 2026-11-28..12-19), so judge by the next morning, not by
the slot: no message by 08:00 KST on the day after the due day means the batch probably did not run
-> check Actions (operator manual 6.1; the day-10 deadline follows 3.3 instead).

* Not sent when this run already delivered another Telegram message (state alert or failure alert,
  told by the workflow through TG_OUTCOME / TGFAIL_OUTCOME): that message is the proof of life.
* Says when the next line is due (the update-portfolio schedule: 22:40 UTC on days 28-31, 1-10 and
  Fridays, i.e. 07:40 KST the next morning).  That is the scheduled slot, not an arrival time, and
  the text says so.
* Writes nothing (run_status.json is already committed); prints one JSON record.  Exit 0 sent /
  skipped, exit 3 not delivered (the workflow step is continue-on-error: a missing line is itself
  the signal).
* 🟡 when the run was fine but its state alert was not delivered (send_alert.py resends it next run).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import send_alert  # noqa: E402

KST = timezone(timedelta(hours=9))
RUN_UTC = (22, 40)                      # must match .github/workflows/update.yml (tested)
LATE_NOTE = "실제로는 몇 시간에서 하루 가까이 늦을 수 있음"
WEEKDAY_KO = "월화수목금토일"
ACTION_KO = {"FOLLOW_OFFICIAL": "공식 목표 유효", "WAIT": "잠금 대기", "HALTED": "자동 리밸런싱 중지",
             "NONE": "판단 없음"}


def scheduled_day(d) -> bool:
    """update.yml cron days (UTC date): 28-31, 1-10, and Fridays."""
    return d.day >= 28 or d.day <= 10 or d.weekday() == 4


def next_run_utc(now_utc: datetime) -> datetime:
    t = now_utc.replace(hour=RUN_UTC[0], minute=RUN_UTC[1], second=0, microsecond=0)
    if t <= now_utc:
        t += timedelta(days=1)
    while not scheduled_day(t):
        t += timedelta(days=1)
    return t


def _kst(t: datetime) -> str:
    k = t.astimezone(KST)
    return f"{k:%m-%d}({WEEKDAY_KO[k.weekday()]}) {k:%H:%M}"


def text(status: dict, run_ok: bool, commit_ok: bool, now_utc: datetime, state_alert_failed: bool = False) -> str:
    nxt = f"다음 신고 예정 {_kst(next_run_utc(now_utc))}({LATE_NOTE})"
    if not run_ok or not commit_ok:
        what = "파이프라인" if not run_ok else "결과 저장(커밋)"
        return (f"[PDS-Lite] 🔴 생존 신고 {_kst(now_utc)} · 실행은 됐지만 {what} 실패, 실패 알림도 전달 안 됨. "
                f"직전 Official 유지 · {nxt}")
    act = status.get("action") or {}
    code = act.get("code") or "NONE"
    if state_alert_failed:
        s = (f"[PDS-Lite] 🟡 생존 신고 {_kst(now_utc)} · 실행 정상, 그러나 상태 알림 전달 실패(다음 실행이 재전송) "
             f"· {ACTION_KO.get(code, code)}")
    else:
        s = f"[PDS-Lite] 🟢 생존 신고 {_kst(now_utc)} · 실행 정상 · {ACTION_KO.get(code, code)}"
    if act.get("in_force"):
        s += f" (유효 공식 {act['in_force']})"
    if status.get("operator_halt"):
        s += " · PDS_HALT 켜짐"
    return f"{s} · {nxt}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", default="docs/data/run_status.json")
    ap.add_argument("--now", default="")
    args = ap.parse_args(argv)
    now = (datetime.fromisoformat(args.now.replace("Z", "+00:00")) if args.now
           else datetime.now(timezone.utc))
    env = os.environ
    if "success" in (env.get("TG_OUTCOME", ""), env.get("TGFAIL_OUTCOME", "")):
        print(json.dumps({"kind": "heartbeat", "status": "skipped_other_alert_sent"}))
        return 0
    token, chat = env.get("TG_TOKEN", ""), env.get("TG_CHAT", "")
    if not token or not chat:
        print(json.dumps({"kind": "heartbeat", "status": "skipped_no_telegram_secret"}))
        return 0
    path = Path(args.status)
    try:
        status = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError:
        status = {}
    msg = text(status, env.get("RUN_OUTCOME") == "success", env.get("COMMIT_OUTCOME", "success") != "failure", now,
               state_alert_failed=env.get("TG_OUTCOME") == "failure")
    ok, err = send_alert.telegram(msg, token, chat)
    print(json.dumps({"kind": "heartbeat", "status": "sent" if ok else "failed", "error": err or None},
                     ensure_ascii=False))
    return 0 if ok else 3


if __name__ == "__main__":
    sys.exit(main())
