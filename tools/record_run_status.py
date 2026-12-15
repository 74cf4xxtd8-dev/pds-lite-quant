"""Write docs/data/run_status.json after every workflow run, success or failure.

* Keeps the last RECENT_KEEP runs in "recent" (the daily check log; Telegram only gets state changes).
  Every run commits this file, so git history keeps the full record.
* Reads this run's outcome from run_result.json (written by run_pipeline.main, outside docs/data);
  a failed run has none, so it can never re-announce an older run's events.
* Operator halt: the halt notice goes out once (not again while the previous successful run was
  already halted), and the report lists other update-portfolio runs still queued or running.
* Alerts an earlier run could not deliver (notify_pending, set by send_alert.py) are resent with
  the next successful run and kept through failed runs.
* "lock_manifest": the lock's months, range, SHA-256 and git blob on every run (also halted and
  failed runs), and whether this run saved a new lock - the monthly backup check works without
  Telegram (backup needed <=> the external manifest's last SHA-256 differs).
* TFAA_UNAVAILABLE persistence: each successful run records whether the author's TFAA page was
  unavailable.  When the unbroken streak of such runs spans TFAA_ALERT_HOURS the notify list gets one
  TFAA_UNAVAILABLE_PERSISTENT event (once per streak; resent like any alert if undelivered), and one
  TFAA_RECOVERED event when the page comes back after an alert.  Failed runs neither extend nor
  break a streak.  Alert only: nothing here changes a lock or a target.
* Step outputs: action=<FOLLOW_OFFICIAL|WAIT|HALTED|NONE>, notify=<true|false>, halt=<true|false>,
  backup_due=<true|false>.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lock_manifest  # noqa: E402

RECENT_KEEP = 60
DATA = Path("docs/data")
TFAA_ALERT_HOURS = 45          # "two days or more", with slack for late scheduled runs
ACTIVE = ("in_progress", "queued", "waiting", "pending", "requested")


def this_runs_result(path: Path, started_utc: datetime | None) -> dict | None:
    if not path.exists():
        return None
    try:
        r = json.loads(path.read_text(encoding="utf-8"))
        gen = datetime.fromisoformat(r["generated_at_utc"])
    except (ValueError, KeyError, TypeError):
        return None
    if started_utc is not None and gen < started_utc:
        return None
    return r


def other_active_runs(runs: list[dict], own_run_id: str | None) -> list[dict]:
    return [{"id": r.get("id"), "status": r.get("status"), "event": r.get("event"),
             "created_at": r.get("created_at"), "url": r.get("html_url")}
            for r in runs if str(r.get("id")) != str(own_run_id) and r.get("status") in ACTIVE]


def fetch_active_runs() -> list[dict] | None:
    """Other update-portfolio runs still queued/running (GITHUB_TOKEN with actions: read)."""
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GH_TOKEN")
    if not repo or not token:
        return None
    runs = []
    try:
        for st in ACTIVE:
            req = urllib.request.Request(
                f"https://api.github.com/repos/{repo}/actions/workflows/update.yml/runs?status={st}&per_page=20",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                runs += json.loads(r.read().decode()).get("workflow_runs", [])
    except Exception:  # noqa: BLE001
        return None
    return other_active_runs(runs, os.environ.get("GITHUB_RUN_ID"))


def _last_ok(prev: dict | None) -> dict | None:
    return next((r for r in reversed((prev or {}).get("recent") or []) if r.get("ok")), None)


def tfaa_streak_start(prev: dict | None) -> str | None:
    """at_utc of the oldest run in the unbroken streak of successful runs that saw TFAA_UNAVAILABLE."""
    start = None
    for r in reversed((prev or {}).get("recent") or []):
        if not r.get("ok"):
            continue                                            # a failed run says nothing either way
        if "tfaa_unavailable" not in r:
            break                                               # run from before this feature
        if r["tfaa_unavailable"] is None:
            continue                                            # TFAA not checked (reference mode, no result)
        if r["tfaa_unavailable"] is not True:
            break
        start = r.get("at_utc")
    return start


def tfaa_persistence(prev: dict | None, unavailable: bool, now_utc: datetime, month: str) -> tuple[dict, list[dict]]:
    """(state for run_status.json, new notify events) - see the module docstring."""
    old = (prev or {}).get("tfaa_unavailable") or {}
    events: list[dict] = []
    if not unavailable:
        if old.get("alerted"):
            events.append({"event": "TFAA_RECOVERED", "signal_month": month,
                           "detail": f"TFAA 페이지를 다시 읽었습니다(장애 시작 {old.get('since')})."})
        return {"since": None, "alerted": False}, events
    start = tfaa_streak_start(prev)
    # "recent" is capped, so the streak start it shows can move forward; the stored since is kept
    since = (old.get("since") if start and old.get("since") else None) or start or now_utc.isoformat(timespec="seconds")
    alerted = bool(old.get("alerted")) and old.get("since") == since
    if not alerted:
        try:
            hours = (now_utc - datetime.fromisoformat(since)).total_seconds() / 3600
        except ValueError:
            hours = 0
        if hours >= TFAA_ALERT_HOURS:
            events.append({"event": "TFAA_UNAVAILABLE_PERSISTENT", "signal_month": month,
                           "detail": f"{since} 이후 실행마다 TFAA를 받지 못했습니다({hours / 24:.1f}일)."})
            alerted = True
    return {"since": since, "alerted": alerted}, events


def build(prev: dict | None, ok: bool, result: dict | None, log: list[str], event: str | None,
          run_url: str | None, now_utc: datetime, active_runs: list[dict] | None = None) -> dict:
    result = result if ok else None
    action = (result or {}).get("action")
    halt = bool((result or {}).get("operator_halt"))
    notify = list((result or {}).get("notify") or [])
    last = _last_ok(prev)
    if halt and last and last.get("operator_halt"):             # halt already announced
        notify = [e for e in notify if e.get("event") != "OPERATOR_HALT"]
    tfaa_state = None
    checked = bool(result is not None and result.get("tfaa_checked", True))
    if ok and checked:
        unavailable = "TFAA_UNAVAILABLE" in (result.get("flags") or [])
        month = (result.get("official") or {}).get("signal_month") or "-"
        tfaa_state, tfaa_events = tfaa_persistence(prev, unavailable, now_utc, month)
        notify += tfaa_events
    # alerts an earlier run could not deliver: resend with the next successful run, keep otherwise
    pending = [dict(e, resend=True) for e in (prev or {}).get("notify_pending") or []]
    if ok:
        notify, keep = pending + notify, []
    else:
        notify, keep = [], pending
    entry = {"at_utc": now_utc.isoformat(timespec="seconds"), "ok": ok, "event": event,
             "action": (action or {}).get("code"), "month": (action or {}).get("month"),
             "reason": (action or {}).get("reason"), "operator_halt": halt if ok else None,
             "tfaa_unavailable": ("TFAA_UNAVAILABLE" in (result.get("flags") or [])) if checked else None,
             "new_locks": (result or {}).get("new_locks"),
             "notified": [f"{e['event']} {e['signal_month']}" for e in notify], "run_url": run_url}
    rel = (result or {}).get("manual_release")
    if rel:
        entry["manual_release"] = {k: rel.get(k) for k in ("signal_month", "actor", "outcome", "problems")}
    recent = ((prev or {}).get("recent") or [])[-(RECENT_KEEP - 1):] + [entry]
    out = {"ok": ok, "action": action, "operator_halt": halt, "notify": notify, "notify_pending": keep,
           "finished_utc": now_utc.isoformat(timespec="seconds").replace("+00:00", "Z"),
           "event": event, "run_url": run_url,
           "log_tail": [line for line in log if not line.startswith("[lock]")][-40:],
           "recent": recent,
           "tfaa_unavailable": tfaa_state if tfaa_state is not None else
           ((prev or {}).get("tfaa_unavailable") or {"since": None, "alerted": False})}
    if halt:
        out["halt_report"] = dict((result or {}).get("halt_report") or {}, other_active_runs=active_runs)
    return out


def main() -> None:
    ok = os.environ.get("RUN_OUTCOME") == "success"
    started = os.environ.get("RUN_STARTED_UTC")
    started_utc = datetime.fromtimestamp(int(started), timezone.utc) if started else None
    log = Path("run.log").read_text(encoding="utf-8", errors="replace").splitlines() \
        if Path("run.log").exists() else []
    status = DATA / "run_status.json"
    try:
        prev = json.loads(status.read_text(encoding="utf-8")) if status.exists() else None
    except ValueError:
        prev = None
    result = this_runs_result(Path(os.environ.get("RUN_RESULT_PATH", "run_result.json")), started_utc) if ok else None
    active = fetch_active_runs() if (result or {}).get("operator_halt") else None
    out = build(prev, ok, result, log, os.environ.get("GITHUB_EVENT_NAME"), os.environ.get("RUN_URL"),
                datetime.now(timezone.utc), active)
    out["lock_manifest"] = lock_manifest.status_record(DATA / "official_history.json", out["notify"],
                                                       lock_manifest.head_commit())
    status.parent.mkdir(parents=True, exist_ok=True)
    status.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"action={(out['action'] or {}).get('code', 'NONE')}\n")
            f.write(f"notify={'true' if out['notify'] else 'false'}\n")
            f.write(f"halt={'true' if out['operator_halt'] else 'false'}\n")
            f.write(f"backup_due={'true' if out['lock_manifest'].get('backup_due') else 'false'}\n")


if __name__ == "__main__":
    main()
