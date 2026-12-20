"""Author publication watch: has the author not published yet, stopped, or changed the method?
(G-06 self-reliance diagnosis, question 2; handbook open item 12 "원작자 공개 시각·형식 감시")

Records, on every successful update-portfolio run, what the author's three public inputs look like
(the PDS workbook, the F2R public state, the TFAA dashboard page) and keeps the record in
docs/data/author_watch.json.  It is a watch record only:

* run_pipeline.py never reads this file, and this tool never touches any other file.  It runs as a
  separate workflow step AFTER the pipeline, with continue-on-error, so nothing here can change a
  lock, a target, a hold or an alert.
* Any error is caught: the tool then writes nothing (the previous record stays), prints an Actions
  ::warning:: and exits 0.  Network calls have 15 s each and 100 s in all; a source not reached in
  time is recorded as UNREACHABLE.
* With PDS_HALT set it does nothing (a halted run changes nothing under docs/data but run_status).

Per source and run the status is one of
  PUBLISHED      the expected signal month (the last complete calendar month) is published
  NOT_YET        not published, and the lock deadline (day LOCK_DEADLINE_DAY, 22:00 UTC) has not passed
  LATE           not published after the deadline, but the file's path still got commits after the
                 month ended, or the commit history could not be read.  The files also carry preview
                 content that the author's automation refreshes, so this means "the file is still
                 being updated", not "this month's value is coming"
  STALL_SUSPECT  not published after the deadline and no commit to that path since the month ended
                 (the file stopped being updated at all), or two or more months behind ("멈춤 의심")
  UNREACHABLE    the file could not be downloaded (404, network) - unreachable_since tells how long
  FORMAT_CHANGED the file downloaded but is not in a shape this tool can read ("형식 변경 의심")
Separately, a change of the source's identity (workbook Metadata "Model identity"/Authority/universe,
F2R schema_version/rule, TFAA schema/policies), of the author's policy files (scripts/*-policy.json)
or a rewrite of months already published (per-month digests of the published rows) is recorded as an
event ("방식 변경").

File layout (append-only parts: events, first_seen; the others are rewritten each run):
  latest       this run's observation of every source (status, months, identity, last path commit)
  first_seen   source -> signal month -> first time this watch saw it published (publish delay record;
               entries equal to baseline_at_utc were already published when the watch started)
  events       STATUS_CHANGED (not the routine monthly PUBLISHED <-> NOT_YET) / DEFINITION_CHANGED /
               POLICY_FILES_CHANGED / HISTORY_REWRITTEN (a month already published changed by more
               than 1e-6 or, outside TFAA, disappeared; per sheet and month).  During an outage
               (UNREACHABLE / FORMAT_CHANGED) a source keeps `last_good`, and the comparison resumes
               against it, so a change made during the outage is still reported.
               Append-only is enforced by this tool on every run, not by a CI guard on the file.
  recent       the last RECENT_KEEP observations in short form

    python tools/author_watch.py [--out docs/data/author_watch.json] [--summary]
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import numbers
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run_pipeline as RP  # noqa: E402  (URLs, deadline day and the TFAA reader only; read-only use)

SCHEMA = "pds-lite/author-watch/1"
OUT = ROOT / "docs" / "data" / "author_watch.json"
RECENT_KEEP = 60
API = "https://api.github.com"
POLICY_DIR = ("slackquant80", "slackquant-research", "scripts")   # where the V3 policy file appeared
POLICY_RE = re.compile(r".+-policy\.json$")
SOURCES = {"workbook": RP.REF_WORKBOOK_URL, "f2r": RP.F2R_STATE_URL, "tfaa": RP.TFAA_PAGE_URL}
NOT_PUBLISHED = ("NOT_YET", "LATE", "STALL_SUSPECT")
WB_IDENTITY_FIELDS = ("Model identity", "Authority", "Universe order", "Core definition")
_MONTH = re.compile(r"\d{4}-(0[1-9]|1[0-2])")
CALL_TIMEOUT = 15            # seconds per network call
RUN_BUDGET = 100             # seconds for all calls; the workflow step stops at 3 minutes
DIGEST_DECIMALS = 6          # weights are compared to 1e-6: float noise of a recomputation is not a rewrite
_deadline: float | None = None


class OutOfTime(RuntimeError):
    pass


def _left() -> float:
    if _deadline is None:
        return CALL_TIMEOUT
    left = _deadline - time.monotonic()
    if left <= 1:
        raise OutOfTime("author-watch time budget used up")
    return min(CALL_TIMEOUT, left)


# ---------------------------------------------------------------- network (patched in tests)
def http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "pds-lite-author-watch/1.0"})
    with urllib.request.urlopen(req, timeout=_left()) as r:
        return r.read()


def api_get(path: str):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "pds-lite-author-watch/1.0"}
    if os.environ.get("GH_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GH_TOKEN']}"
    with urllib.request.urlopen(urllib.request.Request(API + path, headers=headers), timeout=_left()) as r:
        return json.loads(r.read().decode("utf-8"))


def raw_parts(url: str) -> tuple[str, str, str, str]:
    """https://raw.githubusercontent.com/<owner>/<repo>/<ref>/<path> -> (owner, repo, ref, path)"""
    p = urllib.parse.urlparse(url).path.lstrip("/").split("/", 3)
    return p[0], p[1], p[2], p[3]


# ---------------------------------------------------------------- readers: bytes -> (latest month, identity)
def _max_month(months) -> str | None:
    ok = [str(m) for m in months if isinstance(m, str) and _MONTH.fullmatch(str(m))]
    return max(ok) if ok else None


def _digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:12]


def _clean(v):
    """Numbers as rounded floats (a column read as int one day and float the next is the same value)."""
    if isinstance(v, (bool, np.bool_)) or v is None or isinstance(v, str):
        return v
    if isinstance(v, (numbers.Real, np.number)):
        f = float(v)
        return None if f != f else round(f, DIGEST_DECIMALS) + 0.0
    return str(v)


def read_workbook(b: bytes) -> tuple[str | None, dict, dict]:
    ref = pd.read_excel(io.BytesIO(b), sheet_name=None)
    core = ref["Core Portfolio"]
    published = core[core["Status"].astype(str) != "PREVIEW"]["Signal Month"].astype(str)
    ident = {"sheets": sorted(ref), "core_columns": [str(c) for c in core.columns]}
    md = ref.get("Metadata")
    if md is not None and {"Field", "Value"} <= set(md.columns):
        fields = dict(zip(md["Field"].astype(str).str.strip(), md["Value"].astype(str).str.strip()))
        for k in WB_IDENTITY_FIELDS:
            ident[k] = fields.get(k)
    rows: dict[str, list] = {}
    for sheet in ("Core Portfolio", "Adaptive Portfolio"):
        df = ref.get(sheet)
        if df is None or "Signal Month" not in df.columns:
            continue
        for _, r in df[df["Status"].astype(str) != "PREVIEW"].iterrows():
            rows.setdefault(f"{sheet}|{r['Signal Month']}", []).append(
                [[str(k), _clean(v)] for k, v in r.items() if k != "Status"])
    # one digest per (sheet, month): the Adaptive row arriving days after the Core row is a new key,
    # not a rewrite of the Core month
    return _max_month(published.tolist()), ident, {k: _digest(sorted(v, key=str)) for k, v in rows.items()}


def read_f2r(b: bytes) -> tuple[str | None, dict, dict]:
    s = json.loads(b.decode("utf-8"))
    if not isinstance(s, dict):
        raise ValueError("F2R state is not an object")
    sysd = s.get("system") if isinstance(s.get("system"), dict) else {}
    off = ((s.get("live_state") or {}).get("official") or {})
    hist = ((s.get("historical_targets") or {}).get("full_history") or [])
    if not isinstance(off, dict) or not isinstance(hist, list):
        raise ValueError("F2R state has no official block or history")
    months = [off.get("signal_period")] + [r.get("month") for r in hist if isinstance(r, dict)]
    ident = {"schema_version": s.get("schema_version"), "short_name": sysd.get("short_name"),
             "portfolio_rule": sysd.get("portfolio_rule"), "keys": sorted(s)}
    digests = {str(r["month"]): _digest([r.get(f"rank{k}") for k in range(1, 5)])
               for r in hist if isinstance(r, dict) and r.get("month")}
    return _max_month(months), ident, digests


def read_tfaa(b: bytes) -> tuple[str | None, dict, dict]:
    state = RP.parse_tfaa_page(b.decode("utf-8"))          # raises on a page without the known schema
    book, _ = RP.tfaa_book(state)
    pols = state.get("policies") if isinstance(state.get("policies"), dict) else {}
    ident = {"schema": state.get("schema"), "policies": sorted(pols)}
    pub = {m: v for m, v in book.items() if v.get("src") == "TFAA_PUBLISHED"}
    return _max_month(list(pub)), ident, {m: _digest({k: round(float(x), DIGEST_DECIMALS) + 0.0
                                                          for k, x in v["w"].items()})
                                          for m, v in pub.items()}


READERS = {"workbook": read_workbook, "f2r": read_f2r, "tfaa": read_tfaa}


# ---------------------------------------------------------------- clock and classification
def expected_month(now: datetime) -> str:
    """The signal month the author should publish next: the last complete calendar month."""
    return str(pd.Period(now.strftime("%Y-%m"), "M") - 1)


def deadline_passed(now: datetime, month: str) -> bool:
    final_check, _ = RP.lock_deadlines(month)
    return now > final_check


def months_behind(latest: str | None, expected: str) -> int | None:
    if latest is None:
        return None
    return max(0, (pd.Period(expected, "M") - pd.Period(latest, "M")).n)


def month_end_utc(month: str) -> datetime:
    return (pd.Period(month, "M") + 1).start_time.to_pydatetime().replace(tzinfo=timezone.utc)


def classify(obs: dict, expected: str, now: datetime) -> str:
    if not obs.get("fetched"):
        return "UNREACHABLE"
    if obs.get("read_error"):
        return "FORMAT_CHANGED"
    latest = obs.get("latest_month")
    if latest is not None and latest >= expected:
        return "PUBLISHED"
    behind = months_behind(latest, expected)
    if behind is None or behind >= 2:          # (None cannot happen after observe(): no month = FORMAT_CHANGED)
        return "STALL_SUSPECT"
    if not deadline_passed(now, expected):
        return "NOT_YET"
    c = obs.get("path_commit")
    if c and c.get("date"):
        if datetime.fromisoformat(c["date"].replace("Z", "+00:00")) < month_end_utc(expected):
            return "STALL_SUSPECT"                   # nothing pushed to that file since the month ended
    return "LATE"


# ---------------------------------------------------------------- observation
def last_path_commit(url: str) -> dict | None:
    owner, repo, ref, path = raw_parts(url)
    try:
        r = api_get(f"/repos/{owner}/{repo}/commits?sha={ref}&path={urllib.parse.quote(path)}&per_page=1")
        if not r:
            return None
        c = r[0]
        return {"sha": c["sha"][:12], "date": c["commit"]["committer"]["date"],
                "message": (c["commit"]["message"] or "").splitlines()[0][:120]}
    except Exception as e:  # noqa: BLE001
        print(f"[author-watch] commit history unavailable for {path}: {type(e).__name__}")
        return None


def policy_files() -> dict | None:
    owner, repo, path = POLICY_DIR
    try:
        r = api_get(f"/repos/{owner}/{repo}/contents/{path}")
        return {x["name"]: x["sha"][:12] for x in r if POLICY_RE.fullmatch(x.get("name", ""))}
    except Exception as e:  # noqa: BLE001
        print(f"[author-watch] policy files unavailable: {type(e).__name__}")
        return None


def observe(name: str, url: str) -> dict:
    obs = {"url": url, "fetched": False, "sha256": None, "latest_month": None, "identity": None,
           "month_digests": None, "read_error": None, "path_commit": last_path_commit(url)}
    try:
        b = http_get(url)
    except Exception as e:  # noqa: BLE001
        obs["fetch_error"] = f"{type(e).__name__}: {str(e)[:120]}"
        return obs
    obs["fetched"] = True
    obs["sha256"] = hashlib.sha256(b).hexdigest()
    try:
        obs["latest_month"], obs["identity"], obs["month_digests"] = READERS[name](b)
        if obs["latest_month"] is None:
            raise ValueError("no published signal month found")
    except Exception as e:  # noqa: BLE001
        obs["read_error"] = f"{type(e).__name__}: {str(e)[:120]}"
    return obs


# ---------------------------------------------------------------- record
def empty_record() -> dict:
    return {"schema": SCHEMA,
            "note": "Watch record of the author's public inputs (G-06 question 2). Reference only: "
                    "run_pipeline.py never reads it; it changes no lock, target, hold or alert.",
            "baseline_at_utc": None, "updated_at_utc": None, "latest": None, "first_seen": {}, "events": [], "recent": []}


def update(prev: dict | None, observed: dict, policies: dict | None, now: datetime) -> dict:
    """Pure: the new record from the previous one and this run's observations."""
    rec = json.loads(json.dumps(prev)) if prev else empty_record()
    if rec.get("schema") != SCHEMA:
        raise ValueError(f"unknown author_watch schema {rec.get('schema')!r}")
    at = now.isoformat(timespec="seconds")
    if not rec.get("baseline_at_utc"):
        rec["baseline_at_utc"] = at         # first_seen at this time = already out when the watch began
    exp = expected_month(now)
    old = (rec.get("latest") or {}).get("sources") or {}
    events = rec["events"]

    def event(kind, source, detail):
        events.append({"at_utc": at, "event": kind, "source": source, "expected_month": exp, "detail": detail})

    sources = {}
    for name, obs in observed.items():
        o = dict(obs)
        o["status"] = classify(o, exp, now)
        o["months_behind"] = months_behind(o.get("latest_month"), exp)
        before = old.get(name) or {}
        good = before.get("last_good") or {}
        if before.get("identity") is not None:          # the last run that could read this source
            good = {k: before.get(k) for k in ("at_utc", "latest_month", "identity", "month_digests")}
            good["at_utc"] = (rec.get("latest") or {}).get("at_utc")
        if o.get("identity") is None and good:
            o["last_good"] = good                       # kept through an outage, compared when it ends
        if o["status"] == "UNREACHABLE":
            o["unreachable_since"] = before.get("unreachable_since") or at
        routine = {before.get("status"), o["status"]} == {"PUBLISHED", "NOT_YET"}   # every month; first_seen has it
        if before.get("status") and before["status"] != o["status"] and not routine:
            event("STATUS_CHANGED", name, {"from": before["status"], "to": o["status"],
                                           "latest_month": o.get("latest_month")})
        elif not before and o["status"] != "PUBLISHED":
            event("STATUS_CHANGED", name, {"from": None, "to": o["status"], "latest_month": o.get("latest_month")})
        bi = good.get("identity")
        if bi and o.get("identity") and bi != o["identity"]:
            diff = {k: {"from": bi.get(k), "to": o["identity"].get(k)}
                    for k in sorted(set(bi) | set(o["identity"])) if bi.get(k) != o["identity"].get(k)}
            event("DEFINITION_CHANGED", name, diff)
        bd, nd = good.get("month_digests") or {}, o.get("month_digests") or {}
        changed = sorted(m for m in set(bd) & set(nd) if bd[m] != nd[m])
        # TFAA months can drop out of the reader's book for a day (official vs history disagreement):
        # a removal there is not evidence of a rewrite, so only changed months count for TFAA
        dropped = sorted(set(bd) - set(nd)) if nd and name != "tfaa" else []
        if changed or dropped:                         # months already published were rewritten / removed
            event("HISTORY_REWRITTEN", name, {"months_changed": len(changed), "months_removed": len(dropped),
                                              "first": min(changed + dropped),
                                              "last": max(changed + dropped)})
        lm = o.get("latest_month")
        if lm and not o.get("read_error"):
            seen = rec["first_seen"].setdefault(name, {})
            months = {k.rsplit("|", 1)[-1] for k in (o.get("month_digests") or {})} | {lm}
            newest = max(seen) if seen else None
            if newest is None:
                seen[lm] = at                           # baseline: only the newest month
            else:                                       # every month newer than the last seen (two at once too)
                for m in sorted(x for x in months if newest < x <= lm):
                    seen.setdefault(m, at)
        sources[name] = o

    old_pol = (rec.get("latest") or {}).get("policy_files")
    if policies is None:
        policies_out = old_pol                         # unknown this run: keep the last known set, no event
    else:
        policies_out = policies
        if old_pol is not None and old_pol != policies:
            event("POLICY_FILES_CHANGED", "policy", {
                "added": sorted(set(policies) - set(old_pol)), "removed": sorted(set(old_pol) - set(policies)),
                "changed": sorted(k for k in set(policies) & set(old_pol) if policies[k] != old_pol[k])})

    rec["latest"] = {"at_utc": at, "expected_month": exp,
                     "deadline_passed": deadline_passed(now, exp), "sources": sources,
                     "policy_files": policies_out}
    rec["updated_at_utc"] = at
    rec["recent"] = (rec.get("recent") or []) + [{"at_utc": at, "expected_month": exp,
                                                  "status": {k: v["status"] for k, v in sources.items()}}]
    rec["recent"] = rec["recent"][-RECENT_KEEP:]
    check_append_only(prev, rec)
    return rec


def check_append_only(prev: dict | None, new: dict) -> None:
    if not prev:
        return
    if new["events"][:len(prev.get("events", []))] != prev.get("events", []):
        raise RuntimeError("author_watch events are append-only")
    for src, months in (prev.get("first_seen") or {}).items():
        for m, t in months.items():
            if new["first_seen"].get(src, {}).get(m) != t:
                raise RuntimeError("author_watch first_seen is append-only")


def save(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(json.dumps(obj, ensure_ascii=False, indent=1).encode("utf-8"))
    tmp.replace(path)


KO = {"PUBLISHED": "공개됨", "NOT_YET": "아직(마감 전)", "LATE": "늦음(원작자 활동 있음)",
      "STALL_SUSPECT": "멈춤 의심", "UNREACHABLE": "받을 수 없음", "FORMAT_CHANGED": "형식 변경 의심"}


def summary(rec: dict, new_events: list[dict]) -> str:
    lt = rec["latest"]
    lines = ["", f"### 원작자 공개물 감시 (참고용, 잠금과 무관) — 기대 신호월 {lt['expected_month']}"]
    for name, o in lt["sources"].items():
        ident = o.get("identity") or {}
        tag = ident.get("Model identity") or ident.get("schema_version") or ident.get("schema") or ""
        c = o.get("path_commit") or {}
        lines.append(f"- {name}: **{KO.get(o['status'], o['status'])}** · 최신 {o.get('latest_month')} "
                     f"{('· ' + tag) if tag else ''} · 마지막 경로 커밋 {c.get('date', '확인 불가')}")
    for e in new_events:
        lines.append(f"- ⚠️ {e['event']} {e['source']}: {json.dumps(e['detail'], ensure_ascii=False)[:200]}")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--summary", action="store_true", help="append a short section to GITHUB_STEP_SUMMARY")
    args = ap.parse_args(argv)
    if RP.OPERATOR_HALT:
        print("[author-watch] PDS_HALT set: nothing recorded")
        return 0
    try:
        out = Path(args.out)
        prev = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
        now = datetime.now(timezone.utc)
        global _deadline
        _deadline = time.monotonic() + RUN_BUDGET
        observed = {name: observe(name, url) for name, url in SOURCES.items()}
        rec = update(prev, observed, policy_files(), now)
        save(out, rec)
        new_events = rec["events"][len((prev or {}).get("events", [])):]
        print("[author-watch] " + ", ".join(f"{k}={v['status']}({v.get('latest_month')})"
                                            for k, v in rec["latest"]["sources"].items())
              + (f"; events: {[e['event'] + ':' + e['source'] for e in new_events]}" if new_events else ""))
        if args.summary and os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                f.write(summary(rec, new_events))
    except Exception as e:  # noqa: BLE001  - a watch failure never fails the run or touches other files
        print(f"::warning::author-watch skipped, previous record kept: {type(e).__name__}: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
