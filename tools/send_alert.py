"""Send a Telegram alert and record whether it was delivered (docs/data/run_status.json "delivery").

    python tools/send_alert.py state   [--pages URL]                 # state changes of this run
    python tools/send_alert.py failure --what pipeline|commit [--run-url URL]
    python tools/send_alert.py backup                                # send the backup files now (manual)

* The Telegram reply is checked ({"ok": true}); one retry.  curl -s used to hide failures.
* Not delivered -> run_status.json gets delivery.status = "failed", and for state alerts the
  undelivered events go to notify_pending, so the next successful run sends them again.  The
  workflow then commits run_status.json and marks the run failed (GitHub's own failure notice).
* A new lock (LOCKED / MANUAL_RELEASE) also sends the backup files as Telegram documents (handbook
  manual 12.2): official_history.json and the three audit records, named <file>_<last month>_<commit>.json,
  each with its SHA-256 in the caption.  The reply is checked (ok and the stored size = the bytes sent).
  The chat history is then the external copy.  If a document is not delivered the alert counts as not
  delivered, so the next successful run sends it again.
* exit 0 sent / nothing to send / no token configured, exit 3 not delivered.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lock_manifest  # noqa: E402
import notify_message  # noqa: E402

STATUS = Path("docs/data/run_status.json")


def _redact(err: str, token: str) -> str:
    """Error text goes into run_status.json (committed, public repo): never with the bot token in it."""
    err = re.sub(r"/bot.*?/send", "/bot***/send", err)          # also where an exception shows the URL escaped
    return err.replace(token, "***") if len(token) >= 8 else err      # (a real bot token is far longer)


def telegram(text: str, token: str, chat: str) -> tuple[bool, str]:
    base = os.environ.get("TELEGRAM_API", "https://api.telegram.org")
    data = urllib.parse.urlencode({"chat_id": chat, "text": text[:4000]}).encode()
    err = ""
    for attempt in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{base}/bot{token}/sendMessage", data=data),
                                        timeout=20) as r:
                body = json.loads(r.read().decode() or "{}")
            if body.get("ok") is True:
                return True, ""
            err = f"telegram ok=false: {body.get('description', '')}"[:200]
        except urllib.error.HTTPError as e:
            try:
                desc = json.loads(e.read().decode()).get("description", "")
            except Exception:  # noqa: BLE001
                desc = ""
            err = f"HTTP {e.code} {desc}"[:200]
        except Exception as e:  # noqa: BLE001
            err = f"{type(e).__name__}: {e}"[:200]
        if attempt == 0:
            time.sleep(float(os.environ.get("ALERT_RETRY_SECONDS", "5")))
    return False, _redact(err, token)


def _multipart(fields: dict, filename: str, content: bytes) -> tuple[bytes, str]:
    boundary = "pdsbackup" + uuid.uuid4().hex
    assert boundary.encode() not in content
    out = b""
    for k, v in fields.items():
        out += (f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n').encode()
    out += (f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{filename}"\r\n'
            "Content-Type: application/json\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode()
    return out, f"multipart/form-data; boundary={boundary}"


def telegram_document(content: bytes, filename: str, caption: str, token: str, chat: str) -> tuple[bool, str]:
    """sendDocument; ok only if Telegram says ok AND the stored size equals the bytes sent."""
    base = os.environ.get("TELEGRAM_API", "https://api.telegram.org")
    body, ctype = _multipart({"chat_id": chat, "caption": caption[:1000]}, filename, content)
    err = ""
    for attempt in range(2):
        try:
            req = urllib.request.Request(f"{base}/bot{token}/sendDocument", data=body, headers={"Content-Type": ctype})
            with urllib.request.urlopen(req, timeout=25) as r:
                reply = json.loads(r.read().decode() or "{}")
            size = ((reply.get("result") or {}).get("document") or {}).get("file_size")
            if reply.get("ok") is True and size == len(content):
                return True, ""
            err = (f"telegram ok=false: {reply.get('description', '')}" if reply.get("ok") is not True
                   else f"stored size {size} != sent {len(content)}")[:200]
        except urllib.error.HTTPError as e:
            try:
                desc = json.loads(e.read().decode()).get("description", "")
            except Exception:  # noqa: BLE001
                desc = ""
            err = f"HTTP {e.code} {desc}"[:200]
        except Exception as e:  # noqa: BLE001
            err = f"{type(e).__name__}: {e}"[:200]
        if attempt == 0:
            time.sleep(float(os.environ.get("ALERT_RETRY_SECONDS", "5")))
    return False, _redact(err, token)


def send_backup_documents(lock: Path, token: str, chat: str, commit: str | None) -> dict:
    """Send the backup files (lock_manifest.BACKUP_FILES) that exist.  A damaged lock is not sent
    (the checklist already says: do not back it up)."""
    m = lock_manifest.manifest(lock)
    if not m.get("readable"):
        return {"status": "skipped_unreadable_lock", "files": 0, "errors": []}
    sent, errors = 0, []
    short = (commit or "nocommit")[:7]
    for rel, _ in lock_manifest.BACKUP_FILES:
        src = lock.parent / Path(rel).name
        if not src.exists():
            continue
        b = src.read_bytes()
        name = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{src.stem}_{m['last']}_{short}{src.suffix}")
        cap = (f"📦 {src.name} · 잠금 {m['months']}개월 {m['first']}~{m['last']} · 데이터 커밋 {short}\n"
               f"SHA-256 {hashlib.sha256(b).hexdigest()}")
        ok, err = telegram_document(b, name, cap, token, chat)
        if ok:
            sent += 1
        else:
            errors.append(f"{src.name}: {err}")
    return {"status": "sent" if not errors else "failed", "files": sent, "errors": errors}


def failure_text(status: dict, what: str, run_url: str) -> str:
    act = status.get("action") or {}
    tail = "\n".join((status.get("log_tail") or [])[-3:])[:600]
    if what == "commit":
        head = ("[PDS-Lite] ⚠️ 커밋 실패: 이번 실행 결과(잠금 포함)가 저장되지 않았습니다. 직전 Official이 그대로 "
                "유효합니다. 다음 실행이 다시 판단합니다(10일 마감이 지났으면 BLOCKED).")
        if act:
            head += f"\n이번 실행의 판단(저장 안 됨): {act.get('code')} {act.get('month')}"
    else:
        head = "[PDS-Lite] 실행 실패: 새 목표 비중 없음, 직전 Official 유지 (fail-closed)"
    return f"{head}\n{tail}\n{run_url}\n실행 기록: Actions 아티팩트 pds-lite-run-*".strip()


def manual_backup(lock: Path) -> int:
    """Send the current backup files now (first backup, or after a restore).  Records nothing."""
    token, chat = os.environ.get("TG_TOKEN", ""), os.environ.get("TG_CHAT", "")
    if not token or not chat:
        print(json.dumps({"kind": "backup", "status": "skipped_no_telegram_secret"}))
        return 0
    m = lock_manifest.manifest(lock)
    commit = lock_manifest.head_commit()
    ok, err = telegram("[PDS-Lite] 📦 잠금 백업 파일을 지금 보냅니다(수동 실행)\n" + lock_manifest.line(m)
                       + f"\n데이터 커밋 {commit or '확인 불가'}", token, chat)
    docs = send_backup_documents(lock, token, chat, commit) if ok else {"status": "failed", "files": 0, "errors": [err]}
    print(json.dumps({"kind": "backup", "status": docs["status"], **{k: docs[k] for k in ("files", "errors")}},
                     ensure_ascii=False))
    return 0 if docs["status"] == "sent" else 3


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["state", "failure", "backup"])
    ap.add_argument("--status", default=str(STATUS))
    ap.add_argument("--pages", default="")
    ap.add_argument("--run-url", default=os.environ.get("RUN_URL", ""))
    ap.add_argument("--what", choices=["pipeline", "commit"], default="pipeline")
    ap.add_argument("--lock", default=str(lock_manifest.LOCK))
    args = ap.parse_args(argv)
    if args.kind == "backup":
        return manual_backup(Path(args.lock))
    path = Path(args.status)
    status = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if args.kind == "state":
        payload = notify_message.payload_from_status(status)
        backup = ""
        if any(e.get("event") in lock_manifest.NEW_LOCK_EVENTS for e in payload.get("notify") or []):
            # a new lock was saved (this run, or an earlier run whose alert is resent): the checklist
            # names the commit that holds it - after the commit step HEAD is that data commit
            backup = lock_manifest.checklist(lock_manifest.manifest(Path(args.lock)),
                                             os.environ.get("GITHUB_REPOSITORY"), lock_manifest.head_commit())
        text = notify_message.message(payload, args.pages, backup)
    else:
        text = failure_text(status, args.what, args.run_url)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    token, chat = os.environ.get("TG_TOKEN", ""), os.environ.get("TG_CHAT", "")
    if not text:
        rec = {"kind": args.kind, "status": "nothing_to_send", "at_utc": now}
    elif not token or not chat:
        rec = {"kind": args.kind, "status": "skipped_no_telegram_secret", "at_utc": now}
    else:
        ok, err = telegram(text, token, chat)
        rec = {"kind": args.kind, "status": "sent" if ok else "failed", "error": err or None, "at_utc": now}
        if ok and args.kind == "state" and backup:
            try:
                docs = send_backup_documents(Path(args.lock), token, chat, lock_manifest.head_commit())
            except Exception as e:  # noqa: BLE001  - never lose the "resend" record to an unexpected error
                docs = {"status": "failed", "files": 0, "errors": [_redact(f"{type(e).__name__}: {e}", token)[:150]]}
            rec["backup_documents"] = docs
            if docs["status"] == "failed":
                ok, rec["status"], rec["error"] = False, "failed", ("backup documents: " + "; ".join(docs["errors"]))[:300]
                # the alert text did arrive: only the new-lock events are sent again (with their files)
                status["notify_pending"] = [e for e in status.get("notify") or []
                                            if e.get("event") in lock_manifest.NEW_LOCK_EVENTS]
        if not ok and args.kind == "state" and "backup_documents" not in rec:
            status["notify_pending"] = status.get("notify") or []
    status["delivery"] = rec
    if path.exists() or rec["status"] == "failed":
        path.write_text(json.dumps(status, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rec, ensure_ascii=False))
    return 3 if rec["status"] == "failed" else 0


if __name__ == "__main__":
    sys.exit(main())
