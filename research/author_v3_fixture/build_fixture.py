"""Build the offline fixture of the author's V3.0 workbook (tests/fixtures/author_v3/).

Why: the V3 check (our V2 Core vs the author's ADAA_INTEGRATED_USD_V3_0 Core, 115 months through
the V3 bridge) needs the author's live workbook and live prices.  If the author changes or removes
the publication, or Yahoo / FRED are down, the check cannot run.  This fixture freezes everything it
needs at one point in time so tests/test_author_v3_fixture.py runs with no network at all.

Parts and where they come from (all pinned):
  author   - author_v3_*.csv, author_v2_core.csv: the author's workbooks at fixed commits
             (sha256 of the downloaded file is checked)
  books    - f2r_book.json, tfaa_book.json: the published F2R / TFAA targets per signal month, parsed
             by the engine's own f2r_book() / tfaa_book() from files at fixed commits
  market   - month_end_prices.csv, unrate.csv: month-end adjusted closes (engine fetch_prices() +
             month_end_frame()) and UNRATE (fetch_unrate()) through MARKET_THROUGH.  Needs Yahoo and
             FRED/BLS: run on a machine that has them.

Usage:  python research/author_v3_fixture/build_fixture.py --parts author,books,market
        (--out defaults to tests/fixtures/author_v3).  Never writes docs/data: the UNRATE cache
        that fetch_unrate() writes is redirected to a temp dir.
        --emit-market FILE writes only the market part, gzip+base64 in chunks, for a read-only CI job
        that reports it through annotations.
"""
from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import io
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import run_pipeline as R  # noqa: E402

RAW = "https://raw.githubusercontent.com/slackquant80"
WB_PATH = "public/assets/systems/pds/PDS_Portfolio_History_Current_Definition.xlsx"
SOURCES = {
    # the author's V3.0 cut-over (slackquant-research #257, 2026-12-15 16:20 KST)
    "author_v3": {"url": f"{RAW}/slackquant-research/fee6af3f58206d5d52ce5338cc70139705a112d9/{WB_PATH}",
                  "sha256": "70fe92290cad1b58d84e5335cfb7cd376703d808061c9007fdc7dbabc580dc01"},
    # the author's last v2.0 workbook (same pin as tests/test_reference_only.py V20_WORKBOOK_*)
    "author_v2": {"url": f"{RAW}/slackquant-research/57caa8b0a334bfa3479aecb0aa386377f3b38d53/{WB_PATH}",
                  "sha256": "bd648b514a02afe4cd0f97cb6ac78f19c552ef551489a90259f03ba61883fdba"},
    # F2R public state, release 2026-12-10 (the one in force on 2026-12-15)
    "f2r_state": {"url": f"{RAW}/f2r-forecast-to-rank-allocation/7d2cc48aeac924d90dd48024f02e00733af7e8ba/"
                         "src/dashboard/public_data/f2r_public_state.json", "sha256": None},
    # TFAA page in the same author commit as the V3.0 workbook
    "tfaa_page": {"url": f"{RAW}/slackquant-research/fee6af3f58206d5d52ce5338cc70139705a112d9/"
                         "public/assets/systems/rama/index.html", "sha256": None},
}
MARKET_THROUGH = "2026-11"          # last signal month the author's V3.0 workbook publishes as OFFICIAL
UNRATE_FROM = "2014-01"
FLOAT = "%.17g"                     # round-trips every float64 exactly


def _get(name: str) -> tuple[bytes, str]:
    raw = R._http_get(SOURCES[name]["url"])
    h = hashlib.sha256(raw).hexdigest()
    want = SOURCES[name]["sha256"]
    if want and h != want:
        raise SystemExit(f"{name}: sha256 {h} != pinned {want}")
    return raw, h


def _csv(df: pd.DataFrame, path: Path, index: bool = False) -> None:
    df.to_csv(path, index=index, float_format=FLOAT, lineterminator="\n")


def build_author(out: Path) -> dict:
    meta = {}
    raw, h = _get("author_v3")
    book = pd.read_excel(io.BytesIO(raw), sheet_name=None)
    _csv(book["Core Portfolio"], out / "author_v3_core.csv")
    _csv(book["Adaptive Portfolio"], out / "author_v3_adaptive.csv")
    _csv(book["Metadata"], out / "author_v3_metadata.csv")
    meta["author_v3"] = {**SOURCES["author_v3"], "sha256": h, "sheets_kept": ["Core Portfolio", "Adaptive Portfolio",
                                                                            "Metadata"]}
    raw, h = _get("author_v2")
    _csv(pd.read_excel(io.BytesIO(raw), sheet_name="Core Portfolio"), out / "author_v2_core.csv")
    meta["author_v2"] = {**SOURCES["author_v2"], "sha256": h, "sheets_kept": ["Core Portfolio"]}
    return meta


def build_books(out: Path) -> dict:
    meta = {}
    raw, h = _get("f2r_state")
    f2r = R.f2r_book(json.loads(raw))
    (out / "f2r_book.json").write_text(json.dumps(f2r, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    meta["f2r_state"] = {**SOURCES["f2r_state"], "sha256": h, "parsed_by": "run_pipeline.f2r_book"}
    raw, h = _get("tfaa_page")
    tfaa, bad = R.tfaa_book(R.parse_tfaa_page(raw.decode("utf-8")))
    (out / "tfaa_book.json").write_text(json.dumps(tfaa, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    meta["tfaa_page"] = {**SOURCES["tfaa_page"], "sha256": h, "parsed_by": "run_pipeline.tfaa_book",
                         "rejected_entries": bad}
    return meta


def market_frames() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    with tempfile.TemporaryDirectory() as tmp:
        R.OUT_DIR = Path(tmp)                              # fetch_unrate() writes its cache here, not docs/data
        R.UNRATE_CACHE = Path(tmp) / "unrate_cache.csv"
        daily = R.fetch_prices()
        un, src = R.fetch_unrate()
    m = R.month_end_frame(daily)
    m = m.loc[:pd.Period(MARKET_THROUGH, "M")]
    if m.index[-1] != pd.Period(MARKET_THROUGH, "M"):
        raise SystemExit(f"prices end {m.index[-1]}, need {MARKET_THROUGH}")
    m.index = m.index.astype(str)
    u = un.sort_index().loc[pd.Period(UNRATE_FROM, "M"):pd.Period(MARKET_THROUGH, "M")]
    u = u.rename("UNRATE").to_frame()
    u.index = u.index.astype(str)
    u.index.name = "month"
    info = {"prices_source": "Yahoo (run_pipeline.fetch_prices, auto_adjust)", "prices_last_close": str(daily.index[-1].date()),
            "unrate_source": src, "market_through": MARKET_THROUGH, "built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    return m, u, info


def write_market(out: Path, m, u) -> None:
    _csv(m, out / "month_end_prices.csv", index=True)
    _csv(u, out / "unrate.csv", index=True)


def emit_market(m, u, info, dest: Path) -> None:
    """Write the market part as gzip+base64 chunks (one per line) to dest, for CI jobs that can
    only report through annotations (10 per step).  Decode: join, b64decode, gunzip, json."""
    blob = {}
    for name, df in (("month_end_prices.csv", m), ("unrate.csv", u)):
        buf = io.StringIO()
        df.to_csv(buf, index=True, float_format=FLOAT, lineterminator="\n")
        blob[name] = buf.getvalue()
    payload = json.dumps({"files": blob, "info": info}, sort_keys=True).encode()
    enc = base64.b64encode(gzip.compress(payload, mtime=0)).decode()
    parts = [enc[i:i + 3500] for i in range(0, len(enc), 3500)]
    dest.write_text("\n".join(parts) + "\n", encoding="utf-8")
    print(f"market payload sha256 {hashlib.sha256(payload).hexdigest()} ({len(payload)} bytes, {len(parts)} chunks)")


def write_manifest(out: Path, meta: dict) -> None:
    path = out / "MANIFEST.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    man = {"purpose": "offline fixture of the author's V3.0 publication; see research/author_v3_fixture/build_fixture.py",
           "model_identity": R.AUTHOR_V3_IDENTITY, "sources": {**old.get("sources", {}), **meta.get("sources", {})},
           "market": meta.get("market", old.get("market"))}
    man["files"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted(out.iterdir()) if p.is_file() and p.name != "MANIFEST.json"}
    path.write_text(json.dumps(man, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--parts", default="author,books,market")
    ap.add_argument("--out", default=str(ROOT / "tests" / "fixtures" / "author_v3"))
    ap.add_argument("--emit-market", metavar="FILE", help="write only the market part, encoded, to FILE")
    a = ap.parse_args(argv)
    if a.emit_market:
        emit_market(*market_frames(), Path(a.emit_market))
        return
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    parts = set(a.parts.split(","))
    meta: dict = {"sources": {}}
    if "author" in parts:
        meta["sources"].update(build_author(out))
    if "books" in parts:
        meta["sources"].update(build_books(out))
    if "market" in parts:
        m, u, info = market_frames()
        write_market(out, m, u)
        meta["market"] = info
    write_manifest(out, meta)
    print(f"fixture written to {out}")


if __name__ == "__main__":
    main()
