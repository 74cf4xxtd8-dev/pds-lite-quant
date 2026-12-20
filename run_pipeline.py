#!/usr/bin/env python3
"""PDS-Lite: personal month-end rebalancing pipeline (Core + Adaptive) for 18 US ETFs.

Reverse-engineered from the public SlackQuant releases:
  * ADAA sleeves  : adaa-decision-diversification/03_Data_and_Code/02_Code/
                    01_EXPORT_G2_TARGET_WEIGHTS_ONLY_v0_11_1.R  (HAA, BAA Aggressive, ADM, legacy FAA)
                    04_EXPORT_G3_CANONICAL_FAA_ONLY_v0_16.R      (canonical FAA, optional variant)
                    build_independent_decision_panel_v0_11.py    (LAA carry_calendar)
  * ADAA mix      : 05_OPEN_G6_PERFORMANCE_EVIDENCE_v0_17.py  alpha_hist = 25/15/17.5/17.5/25
  * PDS Core v1.5 : 0.90 x ADAA + 0.10 x F2R(Top-4 equal weight)
                    (fitted exactly, max error 5.6e-17 on all 253 months of the v1.5
                     PDS_Portfolio_History_Current_Definition.xlsx; locks through signal 2026-10)
  * PDS Core v2.0 : integrated ADAA of seven strategies (PDS doc v2.0, 2026-12-01):
                    HAA 3/20, BAA/ADM/FAA 7/60 each, LAA 1/4, TFAA(GMV) 3/20, F2R 1/10
                    (allocations undisclosed; identified exactly on all 115 months 2017-05..2026-11
                     of ADAA_Portfolio_Target_History.xlsx).  TFAA = slackquant-research
                     public/assets/systems/rama/index.html data object (author-published only).
  * PDS Adaptive  : RB x Core + (1 - RB) x BIL  (PDS doc v1.5, Appendix D).  The author's
                    PPO ensemble and thresholds are private.  Operational RB policy
                    (ADAPTIVE_MODE=reference_only, default): RB = 1.0 (Core 100%) unless the
                    author's official Adaptive row for that month was already published and
                    passed sanity checks when the month was locked.  Values the author publishes
                    later are kept in a separate reference ledger and never rewrite a lock.

Usage
  python run_pipeline.py                      # engine mode (needs yfinance + network)
  python run_pipeline.py --mode reference     # mirror the author's published workbook only
  python run_pipeline.py --backfill-from 2017-03

Outputs (docs/data/):
  portfolio_latest.json   dashboard payload
  official_history.json   append-only lock of official decisions (never rewritten)
  reference_adaptive.json append-only ledger of the author's published Adaptive rows (reference only)
All outputs are written together at the very end, only after every check has passed.

Not investment advice. Weights only; no account data is stored.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import os
import re
import sys
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

# ════════════════════════════════════════════════════════════════════════════
# 1. CONFIG
# ════════════════════════════════════════════════════════════════════════════
ENGINE_VERSION = "pds-lite-1.3.0"
ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "docs" / "data"
LATEST_JSON = OUT_DIR / "portfolio_latest.json"
LOCK_JSON = OUT_DIR / "official_history.json"
REF_LEDGER_JSON = OUT_DIR / "reference_adaptive.json"
DIAG_DIR = OUT_DIR / "diagnostic"            # non-locking modes write here only (git-ignored)

UNIVERSE = ["QQQ", "SPY", "IWM", "EEM", "EFA", "EWY", "VGK", "AGG", "TIP",
            "DBC", "IEF", "TLT", "LQD", "VNQ", "GLD", "HYG", "SHY", "BIL"]
NAMES = {
    "QQQ": "Nasdaq-100", "SPY": "S&P 500", "IWM": "Russell 2000", "EEM": "MSCI EM",
    "EFA": "MSCI EAFE", "EWY": "MSCI Korea", "VGK": "FTSE Europe", "AGG": "US Agg Bond",
    "TIP": "US TIPS", "DBC": "Commodities", "IEF": "UST 7-10Y", "TLT": "UST 20Y+",
    "LQD": "IG Corp", "VNQ": "US REIT", "GLD": "Gold", "HYG": "High Yield",
    "SHY": "UST 1-3Y", "BIL": "T-Bill 1-3M",
}
# Verified against the workbook's "Core Asset Class" sheet (max error 2e-16).
ASSET_CLASS = {
    "Equity": ["QQQ", "SPY", "IWM", "EEM", "EFA", "EWY", "VGK"],
    "Fixed Income": ["AGG", "TIP", "IEF", "TLT", "LQD", "HYG", "SHY"],
    "Real Assets / Other": ["DBC", "VNQ", "GLD"],
    "Cash": ["BIL"],
}
SLEEVE_MIX = {"HAA": 0.25, "BAA": 0.15, "ADM": 0.175, "FAA": 0.175, "LAA": 0.25}
CORE_MIX = {"ADAA": 0.90, "F2R": 0.10}
F2R_UNIVERSE = ["SPY", "QQQ", "IWM", "EFA", "EEM", "VNQ", "DBC", "IEF", "TLT", "EWY", "GLD"]
# Core definition.  v1_5 (PDS doc v1.5, locks through signal 2026-10): 0.9 x ADAA(5) + 0.1 x F2R.
# v2_0 (PDS doc v2.0, author's workbooks from 2026-12-02): Core = integrated ADAA of seven strategies.
# The author does not disclose the strategic allocations; they were identified exactly (all 115
# months 2017-05..2026-11 of ADAA_Portfolio_Target_History.xlsx) as the fractions below, with TFAA
# (formerly RAMA) = its constrained-minimum-variance (GMV) policy and F2R (renamed MVAR) = Top-4.
# Locked months are never recomputed; new locks use CORE_DEFINITION.
V2_MIX = {"HAA": 3 / 20, "BAA": 7 / 60, "ADM": 7 / 60, "FAA": 7 / 60, "LAA": 1 / 4,
          "TFAA": 3 / 20, "F2R": 1 / 10}
CORE_DEFINITIONS = ("v2_0", "v1_5")
CORE_DEFINITION = os.environ.get("CORE_DEFINITION", "v2_0")
# Author V3 (ADAA_INTEGRATED_USD_V3_0, published 2026-12-15 as SHADOW_ONLY / public research only):
# eight strategies (adds DF = Defense First, Carlson 2025), universe DBC -> PDBC plus USDU.  Identified
# exactly (max error 1.3e-16, all 115 months 2017-05..2026-11, against the author's own V2 history):
#   V3 = 1/4*LAA + 1/10*F2R + 3/20*DF + 10/13*(V2 Core - 1/4*LAA - 1/10*F2R)
# i.e. LAA and F2R keep their weights, DF takes 15% and HAA/BAA/ADM/FAA/TFAA shrink from 65% to 50%.
# The engine does NOT trade V3.  It uses this relation only as a bridge so that the author's V3
# publication still verifies our V2 Core (all non-DF assets to 1e-6, and the remainder must be one
# valid DF allocation: 15% x 40/30/20/10 by rank over TLT/GLD/PDBC/USDU, failures to SPY).
AUTHOR_V3_IDENTITY = "ADAA_INTEGRATED_USD_V3_0"
AUTHOR_V3_ALIAS = {"PDBC": "DBC"}                 # author column -> engine column (same Core slot)
AUTHOR_V3_EXTRA = ["USDU"]                         # author columns the engine universe does not hold
V3_ANCHORS = {"LAA": 1 / 4, "F2R": 1 / 10}
V3_DF_WEIGHT = 3 / 20
V3_SCALE = (1 - sum(V3_ANCHORS.values()) - V3_DF_WEIGHT) / (1 - sum(V3_ANCHORS.values()))   # = 10/13
DF_ASSETS = ("TLT", "GLD", "DBC", "USDU")          # engine labels (DBC = the author's PDBC)
DF_FALLBACK = "SPY"
DF_RANK_WEIGHTS = (0.4, 0.3, 0.2, 0.1)
# V3 shadow (information only, never traded, never locked): the author's V3 Core recomputed from our
# V2 sleeves + the Defense First sleeve from prices.  DF rule reproduced 115/115 months
# (pm/reports/2026-12_DF규칙_시세재현.md): score = mean of 1/3/6/12-month month-end returns over
# TLT/GLD/PDBC/USDU, ranks 40/30/20/10, an asset scoring <= BIL's same score goes to SPY.
# PDBC/USDU prices come from a separate download; any failure only marks the shadow unavailable.
V3_SHADOW = os.environ.get("V3_SHADOW", "on")          # "off" skips the extra download
V3_SHADOW_TICKERS = ["PDBC", "USDU"]
DF_LOOKBACKS = (1, 3, 6, 12)
DF_CASH = "BIL"
# The bridge's 1e-6 tolerance is what separates a one-slot ADM/FAA error (7/78 x 1/6 = 0.014957) from
# the 0.015 DF grid (4.3e-5 apart).  Keep the author-Core tolerance well below 4e-5.
# Adaptive under a V3 workbook: the author's Risk Budget is then computed by the author's V3 model.
# "applied" (owner decision D-V3RB, 2026-12-15, from the January 2027 lock): the author's V3 row is
# used exactly like a V2 row (source REFERENCE_..._AT_LOCK_V3).
# "not_applied": a LIVE lock uses RB = 1.0 and records CORE_DEFAULT_AUTHOR_V3_RB_NOT_APPLIED; the
# author's V3 value is still shown as a reference.
AUTHOR_V3_ADAPTIVE = "applied"
AUTHOR_V3_ADAPTIVE_POLICIES = ("not_applied", "applied")
CORE_DEFINITION_TEXT = {
    "v2_0": "Core = ADAA 통합(HAA 15·BAA 11.67·ADM 11.67·FAA 11.67·LAA 25·TFAA 15·F2R 10)",
    "v1_5": "Core = 0.9×ADAA(HAA25·BAA15·ADM17.5·FAA17.5·LAA25) + 0.1×F2R Top-4",
}

# Adaptive modes
#   reference_only        (default, operational) RB = 1.0 unless the author's official row for the
#                         month is already published AND sane at lock time; previews always RB = 1.0
#   core_only             (operational) RB = 1.0 always; author values are reference only
#   reference_then_proxy  (diagnostic, pre-1.1 behaviour) author value, else the transparent proxy
#   proxy                 (diagnostic) transparent proxy only
# Diagnostic modes never write the official lock, the ledger or portfolio_latest.json.
ADAPTIVE_MODES = ("reference_only", "core_only", "reference_then_proxy", "proxy")
LOCKING_MODES = ("reference_only", "core_only")
ADAPTIVE_MODE = os.environ.get("ADAPTIVE_MODE", "reference_only")
ADAPTIVE_FLOOR = 0.55            # lowest RB observed in the published history (2024-09, 2026-06)
REF_USABLE_STATUS = ("OFFICIAL", "FORWARD_MONITOR", "HISTORY")   # PREVIEW is never executed

# Fail-safe thresholds (a breach stops the run: nothing is written, the previous official stays)
INTEGRITY_WINDOW = 400           # trading days checked for gaps / jumps (covers the 13-month lookbacks)
MAX_DAILY_MOVE = 0.25            # |daily return| above this for a diversified ETF = data error
FROZEN_ALL_DAYS = 2              # all 18 closes unchanged this many days in a row = frozen feed
FROZEN_ONE_DAYS = 10             # one ticker unchanged this many days in a row = stale ticker
# Pre-lock sanity of the record about to be locked (handbook design 'pre-lock sanity').  Weights are
# re-checked in the exact form that is saved (a failure is a hold that no manual release can pass).
# Turnover: one-way |new Adaptive - previous official Adaptive| / 2 above this holds the lock (PENDING,
# then BLOCKED on day 10) and alerts at once; a reviewed manual release may still lock it.  0.85 sits
# 15 points above the largest month seen: our committed lock (117 months, CI 2026-12-20) max 0.700
# (2018-12), 5 months above 0.5; the author's published V3 history max 0.630 (Core, 115 months), so it
# only fires on a month unlike any seen so far.
LOCK_WEIGHT_TOL = 1e-8           # same as tools/lock_guard.py weights_ok on the saved lock (10-decimal rounding adds <= 9e-10)
MAX_LOCK_TURNOVER = 0.85
# The official lock waits until the author's F2R Top-4 for that month is published (2-8 days after
# month-end in 2026-08..10).  Locking a preview/proxy F2R would freeze a Core that differs from the
# author's.  Set to "0" only as an emergency override.
OFFICIAL_REQUIRES_F2R_PUBLISHED = os.environ.get("OFFICIAL_REQUIRES_F2R_PUBLISHED", "1") != "0"
# v2_0: the same for the author's TFAA target (read from the TFAA dashboard page).  "0" = emergency only.
OFFICIAL_REQUIRES_TFAA_PUBLISHED = os.environ.get("OFFICIAL_REQUIRES_TFAA_PUBLISHED", "1") != "0"
# ... and until the author's own Core row for that month is published AND equals ours (<= 1e-6).
# The author's Core OFFICIAL row appeared the same day as F2R (2026-09: 10/02, 2026-10: 11/02).
OFFICIAL_REQUIRES_AUTHOR_CORE = os.environ.get("OFFICIAL_REQUIRES_AUTHOR_CORE", "1") != "0"
# Lock deadline in the holding month: the scheduled run of day LOCK_DEADLINE_DAY at >= 22:00 UTC is
# the final check.  Still incomplete then -> BLOCKED: no lock, keep current holdings, alert.  Data
# that arrives after the end of that day is never locked automatically; only a manual release
# (MANUAL_RELEASE_MONTH=YYYY-MM via workflow_dispatch) can lock it, and only with complete data.
LOCK_DEADLINE_DAY = 10
LOCK_FINAL_CHECK_UTC_HOUR = 22
MANUAL_RELEASE_MONTH = os.environ.get("MANUAL_RELEASE_MONTH", "").strip()
MANUAL_RELEASE_REASON = os.environ.get("MANUAL_RELEASE_REASON", "").strip()   # required with a release
RELEASE_MAX_PRICE_AGE_DAYS = 5   # a manual release needs prices no older than this (calendar days)
# Operator halt (repository variable PDS_HALT=1): no new month is locked at all, the current holdings
# stay, every run reports HALTED.  Step 1 of any rollback or incident; cleared by removing the variable.
# Any value other than empty/0/false/no/off counts as halted (a typo halts rather than runs).
OPERATOR_HALT = os.environ.get("PDS_HALT", "").strip().lower() not in ("", "0", "false", "no", "off")
# A manual release must also pass the authorization gathered by tools/release_auth.py in the workflow:
# run on main, requested by a repository admin, approved in the protected environment below.
RELEASE_ENVIRONMENT = "pds-manual-release"
RELEASE_AUTH_PATH = Path(os.environ.get("RELEASE_AUTH_PATH", "release_auth.json"))
# What this run did, for the workflow's status/alert steps (outside docs/data, never committed).
RUN_RESULT_PATH = Path(os.environ.get("RUN_RESULT_PATH", "run_result.json"))
STATUS_JSON = OUT_DIR / "run_status.json"         # written by the workflow; read here for the halt report
EVENTS_JSON = OUT_DIR / "official_events.json"   # append-only audit: PENDING / BLOCKED / LOCKED / releases
RELEASES_JSON = OUT_DIR / "manual_releases.json"  # append-only: every manual release request and its checks
LIVE_LOCK_MAX_DAYS = 14          # a lock this many days after the cutoff counts as a live record
PROXY_TARGET_VOL = 0.10          # annualised; YOUR parameter, not the author's
PROXY_VOL_WINDOW = 63            # trading days
COST_PER_SIDE = 0.0010           # 10 bp per side, as in F2R / momentum-market-regularity

# IRP (Korean retirement account) conversion
IRP_RISK_CAP = 0.70
IRP_CAP_BUFFER = 0.02            # target <= 68% so price drift does not breach 70%
IRP_OVERFLOW = "329750"          # where the excess risk weight goes (safe asset)
# Per-account maps: the two IRP accounts can buy different ETFs.
IRP_ACCOUNT_NAMES = {"samsung": "삼성증권 IRP", "nh": "농협은행 IRP"}
IRP_DEFAULT_ACCOUNT = "samsung"   # the legacy payload key "irp" carries this account
# us ticker -> (KRX code, name, class RISK/SAFE, note)
_IRP_COMMON = {
    "QQQ": ("379810", "KODEX 미국나스닥100", "RISK", "같은 지수, 기보유"),
    "SPY": ("360750", "TIGER 미국S&P500", "RISK", ""),
    "IWM": ("360750", "TIGER 미국S&P500", "RISK", "대체: 퇴직연금 가능한 러셀2000 ETF 없음"),
    "EEM": ("195980", "PLUS 신흥국MSCI(합성 H)", "RISK", ""),
    "EFA": ("251350", "KODEX MSCI선진국", "RISK", "대체: MSCI World(미국 포함)"),
    "EWY": ("069500", "KODEX 200", "RISK", ""),
    "AGG": ("0091C0", "KODEX 미국10년국채액티브(H)", "SAFE", "대체: 종합채권→10년 국채"),
    "TIP": ("0091C0", "KODEX 미국10년국채액티브(H)", "SAFE", "대체: 국내 TIPS ETF 없음"),
    "IEF": ("0091C0", "KODEX 미국10년국채액티브(H)", "SAFE", ""),
    "DBC": ("411060", "ACE KRX금현물", "RISK", "대체: 원자재 선물 ETF는 퇴직연금 매수 불가"),
    "GLD": ("411060", "ACE KRX금현물", "RISK", ""),
    "SHY": ("329750", "TIGER 미국달러단기채권액티브", "SAFE", ""),
    "BIL": ("329750", "TIGER 미국달러단기채권액티브", "SAFE", ""),
}
IRP_MAPS = {
    "samsung": {**_IRP_COMMON,
        "VGK": ("195930", "TIGER 유로스탁스50(합성 H)", "RISK", ""),
        "TLT": ("458250", "TIGER 미국30년국채스트립액티브(합성H)", "SAFE", "듀레이션이 TLT보다 김"),
        "LQD": ("458260", "TIGER 미국투자등급회사채액티브(H)", "SAFE", ""),
        "VNQ": ("182480", "TIGER 미국MSCI리츠(합성 H)", "RISK", ""),
        "HYG": ("182490", "TIGER 단기선진하이일드(합성 H)", "RISK", "대체: 단기 선진국 하이일드"),
    },
    "nh": {**_IRP_COMMON,
        "VGK": ("379790", "RISE 유로스탁스50(H)", "RISK", "농협 대체: 같은 지수 Euro Stoxx 50"),
        "TLT": ("453850", "ACE 미국30년국채액티브(H)", "SAFE", "농협 대체: 미국 20년+ 국채"),
        "LQD": ("468630", "KODEX iShares미국투자등급회사채액티브", "SAFE", "농협 대체: LQD 재간접, 환노출"),
        "VNQ": ("352560", "KODEX 미국부동산리츠(H)", "RISK", "농협 대체"),
        "HYG": ("468630", "KODEX iShares미국투자등급회사채액티브", "SAFE", "농협 대체: 하이일드 ETF 없음"),
    },
}
# Codes confirmed buyable in each account (code -> evidence). Every mapped code must be listed here,
# otherwise to_irp refuses to produce a target (fail-safe: never a target in an unconfirmed ETF).
_SS_OK, _SS_OK2, _SS_HELD = "사용자 확인 2026-11-28", "사용자 확인 2026-11-29", "보유 중 2026-11-28"
_NH_OK = "농협 상품몰 운용상품조회(ETF) 266종 2026-11-28"
IRP_VERIFIED = {
    "samsung": {**{c: _SS_OK for c in ("0091C0", "069500", "133690", "182480", "195930", "195980",
                                       "251350", "329750", "360750", "411060", "458250", "458260")},
                "182490": _SS_OK2, "379810": _SS_HELD},
    "nh": {c: _NH_OK for c in ("0091C0", "069500", "195980", "251350", "329750", "352560", "360750",
                               "379790", "379810", "411060", "453850", "468630")},
}

PRICE_START = os.environ.get("PRICE_START", "2015-01-01")
REF_WORKBOOK_URL = ("https://raw.githubusercontent.com/slackquant80/slackquant-research/main/"
                    "public/assets/systems/pds/PDS_Portfolio_History_Current_Definition.xlsx")
F2R_STATE_URL = ("https://raw.githubusercontent.com/slackquant80/f2r-forecast-to-rank-allocation/main/"
                 "src/dashboard/public_data/f2r_public_state.json")
# TFAA has no data endpoint: its public dashboard embeds the data object as `const D={...}`.
TFAA_PAGE_URL = ("https://raw.githubusercontent.com/slackquant80/slackquant-research/main/"
                 "public/assets/systems/rama/index.html")
TFAA_SCHEMA = "RAMA_PUBLIC_WORKSPACE_V1"
TFAA_POLICY = "GMV"
UNRATE_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=UNRATE"
US_CLOSE_SAFE_UTC = 21 * 60 + 30   # treat a daily bar as final only after 21:30 UTC
KST = timezone(timedelta(hours=9))
TOL = 1e-9


# ════════════════════════════════════════════════════════════════════════════
# 2. DATA ACCESS (all network calls live here)
# ════════════════════════════════════════════════════════════════════════════
def _http_get(url: str, tries: int = 3, timeout: int = 60) -> bytes:
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "pds-lite/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (k + 1))
    raise RuntimeError(f"GET failed: {url}: {last}")


def fetch_prices(start: str = PRICE_START) -> pd.DataFrame:
    """Daily adjusted closes (dividends/splits adjusted) for the 18 ETFs."""
    import yfinance as yf  # imported lazily so reference mode works without it
    last = None
    for k in range(3):
        try:
            raw = yf.download(UNIVERSE, start=start, auto_adjust=True, progress=False,
                              threads=False, group_by="column")
            px = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw
            px = px[UNIVERSE].sort_index()
            px.index = pd.to_datetime(px.index).tz_localize(None)
            px = px.dropna(how="all")
            if px.iloc[-1].isna().any():          # a ticker missing today's bar -> drop the row
                px = px.iloc[:-1]
            if len(px) < 300:
                raise RuntimeError("too few rows")
            check_price_integrity(px)             # bad data -> retry, then fail closed
            return px
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(5 * (k + 1))
    raise RuntimeError(f"price download failed: {last}")


def check_price_integrity(px: pd.DataFrame) -> None:
    """Fail-safe on the price panel that every signal is computed from.
    Raises RuntimeError (-> no output is written) on gaps, implausible jumps or frozen feeds.
    month_end_frame() takes the last *available* close per month, so a silent gap would
    otherwise feed a stale price into the momentum ranks."""
    if list(px.columns) != UNIVERSE:
        raise RuntimeError(f"price columns {list(px.columns)} != universe")
    w = px.iloc[-INTEGRITY_WINDOW:]
    if w.isna().any().any():
        bad = {t: [str(d.date()) for d in w.index[w[t].isna()]][:5] for t in UNIVERSE if w[t].isna().any()}
        raise RuntimeError(f"price gaps in the last {len(w)} sessions: {bad}")
    if (w <= 0).any().any():
        raise RuntimeError("non-positive price")
    r = w.pct_change(fill_method=None).iloc[1:]
    jump = r.abs() > MAX_DAILY_MOVE
    if jump.any().any():
        bad = {t: [str(d.date()) for d in r.index[jump[t]]] for t in UNIVERSE if jump[t].any()}
        raise RuntimeError(f"daily move > {MAX_DAILY_MOVE:.0%}: {bad}")
    flat = (r == 0)
    all_flat = flat.all(axis=1).astype(int)
    if all_flat.groupby((all_flat == 0).cumsum()).cumsum().max() >= FROZEN_ALL_DAYS:
        raise RuntimeError(f"all closes unchanged for {FROZEN_ALL_DAYS}+ sessions (frozen feed)")
    for t in UNIVERSE:
        if t == "BIL":                                   # T-bill ETF can legitimately sit flat for days
            continue
        f = flat[t].astype(int)
        if f.groupby((f == 0).cumsum()).cumsum().max() >= FROZEN_ONE_DAYS:
            raise RuntimeError(f"{t} close unchanged for {FROZEN_ONE_DAYS}+ sessions (stale ticker)")


UNRATE_CACHE = OUT_DIR / "unrate_cache.csv"


def _unrate_fred() -> pd.Series:
    df = pd.read_csv(io.BytesIO(_http_get(UNRATE_URL, tries=2, timeout=30)))
    df.columns = ["date", "UNRATE"]
    s = pd.to_numeric(df["UNRATE"], errors="coerce")
    s.index = pd.to_datetime(df["date"]).dt.to_period("M")
    return s


def _unrate_bls() -> pd.Series:
    """BLS LNS14000000 = the series FRED republishes as UNRATE (seasonally adjusted)."""
    now = datetime.now(timezone.utc).year
    vals = {}
    for y0 in range(int(PRICE_START[:4]) - 2, now + 1, 10):        # v1 API: <=10 years per call
        body = json.dumps({"seriesid": ["LNS14000000"], "startyear": str(y0),
                           "endyear": str(min(y0 + 9, now))}).encode()
        req = urllib.request.Request("https://api.bls.gov/publicAPI/v1/timeseries/data/", data=body,
                                     headers={"Content-Type": "application/json",
                                              "User-Agent": "pds-lite/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            js = json.loads(r.read())
        if js.get("status") != "REQUEST_SUCCEEDED":
            raise RuntimeError(f"BLS: {js.get('message')}")
        for d in js["Results"]["series"][0]["data"]:
            if d["period"].startswith("M") and d["period"] != "M13":
                vals[pd.Period(f"{d['year']}-{d['period'][1:]}", "M")] = pd.to_numeric(d["value"], errors="coerce")
    s = pd.Series(vals).sort_index()
    return s.reindex(pd.period_range(s.index.min(), s.index.max(), freq="M"))


def fetch_unrate() -> tuple[pd.Series, str]:
    """FRED -> BLS -> committed cache. Returns (series, source)."""
    for name, fn in (("FRED", _unrate_fred), ("BLS", _unrate_bls)):
        try:
            s = fn()
            if s.dropna().size < 24:
                raise RuntimeError("too few observations")
            if not OPERATOR_HALT:                     # a halted run changes nothing under docs/data
                OUT_DIR.mkdir(parents=True, exist_ok=True)
                s.rename("UNRATE").to_frame().to_csv(UNRATE_CACHE, index_label="month")
            return s, name
        except Exception as e:  # noqa: BLE001
            print(f"[warn] UNRATE via {name} failed: {e}")
    if UNRATE_CACHE.exists():
        c = pd.read_csv(UNRATE_CACHE)
        s = pd.Series(pd.to_numeric(c["UNRATE"], errors="coerce").values,
                      index=pd.PeriodIndex(c["month"], freq="M"))
        return s, "CACHE"
    raise RuntimeError("UNRATE unavailable from FRED, BLS and cache")


def fetch_f2r_state() -> dict | None:
    try:
        return json.loads(_http_get(F2R_STATE_URL))
    except Exception as e:  # noqa: BLE001
        print(f"[warn] F2R state unavailable: {e}")
        return None


def parse_tfaa_page(html: str) -> dict:
    """The data object embedded in the TFAA dashboard page.  Raises on anything unexpected."""
    key = "const D="
    i = html.find(key)
    if i < 0:
        raise ValueError("TFAA data object not found in the page")
    state, _ = json.JSONDecoder().raw_decode(html[i + len(key):])
    if not isinstance(state, dict) or state.get("schema") != TFAA_SCHEMA:
        raise ValueError(f"unexpected TFAA schema {state.get('schema') if isinstance(state, dict) else None!r}")
    return state


def fetch_tfaa_state() -> dict | None:
    try:
        return parse_tfaa_page(_http_get(TFAA_PAGE_URL).decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"[warn] TFAA state unavailable: {e}")
        return None


def fetch_reference_workbook() -> dict[str, pd.DataFrame] | None:
    try:
        ref = pd.read_excel(io.BytesIO(_http_get(REF_WORKBOOK_URL)), sheet_name=None)
    except Exception as e:  # noqa: BLE001
        print(f"[warn] reference workbook unavailable: {e}")
        return None
    return normalize_reference_workbook(ref)


def _workbook_identity(ref: dict) -> str | None:
    md = ref.get("Metadata")
    if md is None or not {"Field", "Value"} <= set(md.columns):
        return None
    hit = md[md["Field"].astype(str).str.strip() == "Model identity"]["Value"]
    return str(hit.iloc[0]).strip() if len(hit) == 1 else None


def normalize_reference_workbook(ref: dict) -> dict | None:
    """Accept the two known forms of the author's workbook, anything else is unavailable (fail-safe hold).
      V2 form: every UNIVERSE column (as through 2026-12-14).
      V3 form (2026-12-15, Model identity ADAA_INTEGRATED_USD_V3_0): PDBC instead of DBC, plus USDU.
        PDBC is renamed to DBC (the same Core slot) and USDU is kept, so the Core sheet then carries
        UNIVERSE + AUTHOR_V3_EXTRA; author_is_v3() tells the comparisons to use the V3 bridge.
    A V3-shaped workbook under any other model identity is refused: its mix is not identified."""
    v3_cols = [{v: k for k, v in AUTHOR_V3_ALIAS.items()}.get(a, a) for a in UNIVERSE] + AUTHOR_V3_EXTRA
    assets = set(UNIVERSE) | set(v3_cols)
    form = None
    for sheet in ("Core Portfolio", "Adaptive Portfolio"):
        if sheet not in ref:
            continue
        cols = set(ref[sheet].columns)
        if sheet != "Core Portfolio" and not cols & assets:
            continue                                  # an Adaptive sheet of State/RB only has no universe
        if set(UNIVERSE) <= cols and not cols & (set(AUTHOR_V3_ALIAS) | set(AUTHOR_V3_EXTRA)):
            f = "v2"
        elif set(v3_cols) <= cols and not cols & set(AUTHOR_V3_ALIAS.values()):
            f = "v3"
        else:
            print(f"[warn] reference workbook unavailable: '{sheet}' columns match neither the engine "
                  f"universe nor the author's V3 universe (missing {[a for a in UNIVERSE if a not in cols]})")
            return None
        if form not in (None, f):
            print("[warn] reference workbook unavailable: Core and Adaptive sheets use different universes")
            return None
        form = f
    if form != "v3":
        return ref
    ident = _workbook_identity(ref)
    if ident != AUTHOR_V3_IDENTITY:
        print(f"[warn] reference workbook unavailable: V3-shaped universe (PDBC/USDU instead of DBC) under "
              f"model identity {ident!r}, "
              f"only {AUTHOR_V3_IDENTITY} is identified")
        return None
    out = dict(ref)
    for sheet in ("Core Portfolio", "Adaptive Portfolio"):
        if sheet in out:
            out[sheet] = out[sheet].rename(columns=AUTHOR_V3_ALIAS)
    print(f"[info] author workbook is {AUTHOR_V3_IDENTITY}: compared through the V3 bridge (PDBC read as DBC)")
    return out


def author_is_v3(ref) -> bool:
    return bool(ref) and "Core Portfolio" in ref and all(a in ref["Core Portfolio"].columns
                                                         for a in AUTHOR_V3_EXTRA)


# ════════════════════════════════════════════════════════════════════════════
# 3. CLOCK: which month is OFFICIAL, which is PREVIEW
# ════════════════════════════════════════════════════════════════════════════
def _nyse_last_session(period: pd.Period) -> pd.Timestamp:
    from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday,
                                        USLaborDay, USMartinLutherKingJr, USMemorialDay,
                                        USPresidentsDay, USThanksgivingDay, nearest_workday)

    class NYSE(AbstractHolidayCalendar):
        rules = [Holiday("NY", month=1, day=1, observance=nearest_workday),
                 USMartinLutherKingJr, USPresidentsDay, GoodFriday, USMemorialDay,
                 Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01",
                         observance=nearest_workday),
                 Holiday("July4", month=7, day=4, observance=nearest_workday),
                 USLaborDay, USThanksgivingDay,
                 Holiday("Xmas", month=12, day=25, observance=nearest_workday)]

    bday = pd.offsets.CustomBusinessDay(calendar=NYSE())
    end = period.to_timestamp(how="end").normalize()
    rng = pd.date_range(period.to_timestamp(how="start"), end, freq=bday)
    return rng[-1]


def split_clock(daily: pd.DataFrame, now_utc: datetime) -> tuple[pd.Period, pd.Period | None]:
    """Return (last complete signal month, partial preview month or None)."""
    last_day = daily.index[-1]
    last_p = last_day.to_period("M")
    bar_final = (now_utc.date() > last_day.date()) or (
        now_utc.hour * 60 + now_utc.minute >= US_CLOSE_SAFE_UTC)
    month_done = last_day >= _nyse_last_session(last_p) and bar_final
    if month_done:
        return last_p, None
    return last_p - 1, last_p


def month_end_frame(daily: pd.DataFrame) -> pd.DataFrame:
    """Last available close per calendar month (== xts::to.monthly(indexAt='lastof')).
    For the open month this is the latest close -> PREVIEW semantics."""
    m = daily.groupby(daily.index.to_period("M")).last()
    m.index.name = "signal_month"
    return m


# ════════════════════════════════════════════════════════════════════════════
# 4. ADAA SLEEVES — line-by-line ports of the author's frozen rules
#    m: month-end price frame (PeriodIndex), i: integer row = signal month
# ════════════════════════════════════════════════════════════════════════════
def _p(m, a):
    return m[a].to_numpy(dtype=float)


def _complete(m, i, assets, lags) -> bool:
    if i - max(lags) < 0:
        return False
    rows = [i - k for k in lags]
    return not np.isnan(m[assets].to_numpy(dtype=float)[rows]).any()


def _ratio_avg(m, a, i, lags):            # mean(P_t / P_{t-k})
    p = _p(m, a)
    return float(np.mean([p[i] / p[i - k] for k in lags]))


def _sma_ratio(m, a, i, k=13):            # P_t / mean(P_{t-12..t})
    p = _p(m, a)
    return float(p[i] / p[i - k + 1:i + 1].mean())


def _rank(d: dict) -> pd.Series:          # R rank(ties.method="average")
    return pd.Series(d, dtype=float).rank(method="average")


def _zero():
    return pd.Series(0.0, index=UNIVERSE)


def sleeve_haa(m, i):
    risk = ["SPY", "QQQ", "IWM", "EFA", "EEM", "VNQ", "DBC", "IEF", "TLT", "EWY", "GLD"]
    safe = ["IEF", "BIL"]
    if not _complete(m, i, sorted(set(risk + safe + ["TIP"])), (0, 1, 3, 6, 12)):
        return None
    tip = _p(m, "TIP")
    canary = sum(tip[i] / tip[i - k] - 1 for k in (1, 3, 6, 12))          # TIP 1/3/6/12 canary
    w = _zero()
    if canary > 0:                                                          # offensive: Top-6 x 1/6
        rr = _rank({a: _ratio_avg(m, a, i, (1, 3, 6, 12)) for a in risk})
        w[rr[rr >= 6].index] = 1 / 6
    else:                                                                   # defensive: best of IEF/BIL
        rr = _rank({a: _ratio_avg(m, a, i, (1, 3, 6, 12)) for a in safe})
        sel = rr[rr >= 2].index
        w[sel if len(sel) else ["BIL"]] = 1.0
    return w


def sleeve_baa(m, i):
    risk = ["QQQ", "EEM", "EFA", "AGG"]
    safe = ["TIP", "DBC", "IEF", "TLT", "LQD", "AGG", "BIL"]
    cana = ["SPY", "EEM", "EFA", "AGG"]
    if not _complete(m, i, sorted(set(risk + safe + cana)), (0, 1, 3, 6, 12)):
        return None

    def w13612(a):
        p = _p(m, a)
        return (12 * (p[i] / p[i - 1] - 1) + 4 * (p[i] / p[i - 3] - 1)
                + 2 * (p[i] / p[i - 6] - 1) + (p[i] / p[i - 12] - 1))

    w = _zero()
    if all(w13612(a) >= 0 for a in cana):                                   # all canaries >= 0
        rr = _rank({a: _sma_ratio(m, a, i) for a in risk})
        w[rr[rr == 4].index] = 1.0                                          # Top-1 by SMA13 ratio
    else:
        ss = {a: _sma_ratio(m, a, i) for a in safe}
        rr = _rank(ss)
        w[rr[rr >= 5].index] = 1 / 3                                        # Top-3 x 1/3
        for a in safe:
            if a != "BIL" and ss[a] <= ss["BIL"]:
                w[a] = 0.0                                                  # worse than cash -> cash
        w["BIL"] += 1.0 - w.sum()
    return w


def _safe_residual(m, i, w, risk):
    res = 1.0 - w[risk].sum()
    w["SHY" if _sma_ratio(m, "SHY", i) > _sma_ratio(m, "BIL", i) else "BIL"] += res
    return w


ADM_FAA_RISK = ["SPY", "QQQ", "VGK", "EWY", "EEM", "VNQ", "DBC", "GLD", "TLT", "HYG", "LQD", "TIP"]


def sleeve_adm(m, i):
    risk, safe = ADM_FAA_RISK, ["SHY", "BIL"]
    if not _complete(m, i, risk + safe, (0, 1, 3, 6, 12)):
        return None
    sc = {a: _ratio_avg(m, a, i, (1, 3, 6)) for a in risk}
    rr = _rank(sc)
    w = _zero()
    for a in rr[rr >= 7].index:                                             # Top-6 ...
        if sc[a] >= 1:                                                      # ... with absolute momentum
            w[a] = 1 / 6
    return _safe_residual(m, i, w, risk)


FAA_VARIANTS = {
    # name: (peer_only_correlation, exact_n)
    "canonical_v016": (True, True),     # peer-only corr, exact Top-6 stable    (04_EXPORT_G3_CANONICAL_FAA_ONLY_v0_16.R)
    "legacy_v011": (False, False),      # EW incl. self, rank<=6, 1/len(sel)    (01_EXPORT_G2_..._v0_11_1.R build_faa)
    "peer_rank": (True, False),         # peer-only corr, rank<=6, 1/len(sel)
}
# legacy_v011 reproduces the published PDS Core: 116/116 months on real Yahoo data (2017-03..2026-10);
# canonical_v016 (the paper's corrected FAA) matched only 77/116.
FAA_VARIANT = os.environ.get("FAA_VARIANT", "legacy_v011")


def sleeve_faa(m, i, variant: str | None = None):
    """FAA sleeve. Variants differ in correlation definition and tie handling."""
    peer_only, exact_n = FAA_VARIANTS[variant or FAA_VARIANT]
    risk, safe = ADM_FAA_RISK, ["SHY", "BIL"]
    if i < 12 or not _complete(m, i, risk + safe, (0, 3, 6, 12)):
        return None
    px = m[risk].to_numpy(dtype=float)
    rwin = px[i - 5:i + 1] / px[i - 6:i] - 1                                # last 6 monthly returns
    if np.isnan(rwin).any():
        return None
    mom = {a: _ratio_avg(m, a, i, (3, 6, 12)) for a in risk}
    vol, corv = {}, {}
    ew_all = rwin.mean(axis=1)
    for j, a in enumerate(risk):
        vol[a] = float(np.std(rwin[:, j], ddof=1))
        peer = np.delete(rwin, j, axis=1).mean(axis=1) if peer_only else ew_all
        corv[a] = float(np.corrcoef(rwin[:, j], peer)[0, 1])
    if not all(np.isfinite(list(mom.values()) + list(vol.values()) + list(corv.values()))):
        return None
    M = _rank({a: -mom[a] for a in risk})
    V = _rank(vol)
    C = _rank(corv)
    agg = M + 0.5 * V + 0.5 * C                                             # R + 0.5V + 0.5C
    if exact_n:
        sel = sorted(risk, key=lambda a: (agg[a], a))[:6]
    else:                                                                   # ties can select 5 or 7
        rr = agg.rank(method="average")
        sel = list(rr[rr <= 6].index)
    if not sel:
        return None
    w = _zero()
    for a in sel:
        if mom[a] >= 1:
            w[a] = 1 / len(sel)
    return _safe_residual(m, i, w, risk)


def unrate_carry_calendar(unrate: pd.Series, through: pd.Period) -> tuple[pd.Series, bool]:
    """Calendar-complete UNRATE with missing months carried forward (e.g. Oct-2025)."""
    u = unrate.sort_index()
    full = pd.period_range(u.index.min(), max(through, u.index.max()), freq="M")
    raw = u.reindex(full)
    carried = bool(pd.isna(raw.get(through, np.nan)))
    return raw.ffill(), carried


def sleeve_laa(m, i, unrate):
    assets = ["SPY", "QQQ", "EEM", "EWY", "IEF", "GLD", "SHY"]
    sm = m.index[i]
    om = sm - 1                                                             # obs t-1 -> signal t
    ua, carried = unrate_carry_calendar(unrate, om)
    if om not in ua.index or pd.isna(ua[om]):
        return None, carried
    hist = ua.loc[:om].tail(13)
    if len(hist) < 13 or i < 10:
        return None, carried
    spy = _p(m, "SPY")[i - 10:i + 1]
    if np.isnan(spy).any() or m.iloc[i][assets].isna().any():
        return None, carried
    sp_score = spy[-1] / spy.mean()                                         # SPY / 11-month SMA
    un_score = ua[om] / hist.mean()                                         # UNRATE / 13-month SMA
    w = _zero()
    w[["SPY", "EEM", "EWY", "IEF", "GLD"]] = [0.175, 0.05, 0.025, 0.25, 0.25]
    w["QQQ" if (sp_score > 1 or un_score < 1) else "SHY"] = 0.25
    return w, carried


def adaa_weights(m, i, unrate):
    sl = {"HAA": sleeve_haa(m, i), "BAA": sleeve_baa(m, i),
          "ADM": sleeve_adm(m, i), "FAA": sleeve_faa(m, i)}
    sl["LAA"], carried = sleeve_laa(m, i, unrate)
    if any(v is None for v in sl.values()):
        missing = [k for k, v in sl.items() if v is None]
        raise RuntimeError(f"ADAA incomplete for {m.index[i]}: {missing}")
    w = sum(SLEEVE_MIX[k] * sl[k] for k in SLEEVE_MIX)
    return w, sl, carried


# ════════════════════════════════════════════════════════════════════════════
# 5. F2R (10%): use the author's published Top-4; momentum proxy as fallback
# ════════════════════════════════════════════════════════════════════════════
def f2r_book(state: dict | None) -> dict[str, dict]:
    """signal_month -> {'w': {ticker: 0.25}, 'src': ...}"""
    out: dict[str, dict] = {}
    if not state:
        return out
    for r in state.get("historical_targets", {}).get("full_history", []):
        out[r["month"]] = {"w": {r[f"rank{k}"]: 0.25 for k in range(1, 5)}, "src": "F2R_PUBLISHED"}
    live = state.get("live_state", {})
    off = live.get("official", {})
    if off.get("signal_period"):
        out[off["signal_period"]] = {"w": {h["asset"]: float(h["target_weight"]) for h in off["holdings"]},
                                     "src": "F2R_PUBLISHED"}
    pv = live.get("preview", {})
    if pv.get("available") and pv.get("signal_period") and pv["signal_period"] not in out:
        out[pv["signal_period"]] = {"w": {h["asset"]: float(h["target_weight"]) for h in pv["holdings"]},
                                    "src": "F2R_PREVIEW"}
    return out


def f2r_proxy(m, i):
    """Fallback only. The real F2R is a Ridge/ElasticNet/XGBoost rank ensemble + 20% Chronos-2
    (f2r-model-adoption-replication: VARIANT_MAP.md C3_REX3_CHRONOS20); features are private.
    Tie-break follows TIE_BREAKING_AND_INTEGRATION_SPEC.md: score desc, then fixed asset order."""
    sc = {a: _ratio_avg(m, a, i, (1, 3, 6, 12)) for a in F2R_UNIVERSE}
    top = sorted(F2R_UNIVERSE, key=lambda a: (-sc[a], F2R_UNIVERSE.index(a)))[:4]
    return {a: 0.25 for a in top}


def f2r_weights(book, m, i):
    key = str(m.index[i])
    if key in book:
        w, src = book[key]["w"], book[key]["src"]
    else:
        w, src = f2r_proxy(m, i), "F2R_PROXY_MOMENTUM"
    s = _zero()
    for a, v in w.items():
        s[a] += v
    return s, src


# ════════════════════════════════════════════════════════════════════════════
# 5b. TFAA (v2_0, 15%): the author's published target only; no estimate is ever locked
# ════════════════════════════════════════════════════════════════════════════
def _tfaa_target(w) -> dict | None:
    """A published TFAA target if it is a valid long-only weight vector on our universe, else None."""
    if not isinstance(w, dict) or not w:
        return None
    try:
        out = {str(a): float(v) for a, v in w.items()}
    except (TypeError, ValueError):
        return None
    if any(a not in UNIVERSE for a in out) or any(not math.isfinite(v) or v < -TOL for v in out.values()):
        return None
    if abs(sum(out.values()) - 1.0) > 1e-9:
        return None
    return out


TFAA_ROW_STATUSES = ("FROZEN", "CURRENT_VINTAGE_RECONSTRUCTION")   # history rows we accept as published
_TFAA_DATE = re.compile(r"\d{4}-(0[1-9]|1[0-2])-\d{2}")
_TFAA_MONTH = re.compile(r"\d{4}-(0[1-9]|1[0-2])")


def _tfaa_signal_month(close) -> str | None:
    """'YYYY-MM-DD' -> 'YYYY-MM'.  Anything else (missing, NaT, numbers, other formats) -> None."""
    if not isinstance(close, str) or not _TFAA_DATE.fullmatch(close):
        return None
    try:
        return str(pd.Timestamp(close).to_period("M"))
    except (TypeError, ValueError):
        return None


def _same_target(a: dict, b: dict) -> bool:
    return max(abs(a.get(k, 0.0) - b.get(k, 0.0)) for k in set(a) | set(b)) <= 1e-12


def tfaa_book(state: dict | None) -> tuple[dict[str, dict], list[str]]:
    """signal_month -> {'w': {ticker: weight}, 'src': ...} and a list of rejected entries.
    Never raises: a page that does not have the expected shape gives an empty book (every month
    holds, TFAA_REJECTED_ENTRIES flag) instead of aborting the run."""
    try:
        return _tfaa_book(state)
    except Exception as e:  # noqa: BLE001
        return {}, [f"TFAA state malformed ({type(e).__name__}: {str(e)[:60]})"]


def _tfaa_book(state) -> tuple[dict[str, dict], list[str]]:
    """History rows are keyed by holding month (signal month = holding month - 1) and are accepted
    only with a published status and a CLOSED historyClock entry for that signal month.  The
    official block is accepted only if its signal close equals D.signal and the OPEN historyClock
    entry, and (when present) the GMV policy's current `partial` row holds the same target.  An
    official target that disagrees with a history row of the same month drops both."""
    if not state:
        return {}, []
    if not isinstance(state, dict):
        return {}, ["TFAA state is not an object"]
    pols = state.get("policies")
    pol = pols.get(TFAA_POLICY) if isinstance(pols, dict) else None
    rows = pol.get("rows") if isinstance(pol, dict) else None
    if not isinstance(rows, list):
        return {}, [f"policies.{TFAA_POLICY}.rows missing"]
    clock = state.get("historyClock") if isinstance(state.get("historyClock"), dict) else {}
    out: dict[str, dict] = {}
    bad: list[str] = []
    for r in rows:
        if not isinstance(r, list) or len(r) < 7 or not isinstance(r[0], str) or not _TFAA_MONTH.fullmatch(r[0]):
            bad.append(f"row {str(r)[:40]}")
            continue
        sm = str(pd.Period(r[0], "M") - 1)
        if r[6] not in TFAA_ROW_STATUSES:
            bad.append(f"history {sm} status {str(r[6])[:20]}")
            continue
        c = clock.get(r[0])
        if not isinstance(c, dict) or c.get("state") != "CLOSED" or c.get("signalMonth") != sm:
            bad.append(f"history {sm} clock")
            continue
        w = _tfaa_target(r[4])
        if w is None:
            bad.append(f"history {sm}")
            continue
        out[sm] = {"w": w, "src": "TFAA_PUBLISHED"}

    off = state.get("official")
    if off is not None and not isinstance(off, dict):
        bad.append("official malformed")
    elif off and off.get("target"):
        close = off.get("signalClose")
        sm = _tfaa_signal_month(close)
        w = _tfaa_target(off.get("target"))
        open_c = [c for c in clock.values() if isinstance(c, dict) and c.get("state") == "OPEN"]
        part = pol.get("partial")
        why = None
        if sm is None or w is None:
            why = "target or signal close invalid"
        elif state.get("signal") != close:
            why = f"signal close {close} != page signal {state.get('signal')}"
        elif len(open_c) != 1 or open_c[0].get("signalClose") != close or open_c[0].get("signalMonth") != sm:
            why = "no matching OPEN historyClock entry"
        elif part is not None and not (isinstance(part, list) and len(part) > 4 and part[0] == str(pd.Period(sm, "M") + 1)
                                       and _tfaa_target(part[4]) is not None and _same_target(_tfaa_target(part[4]), w)):
            why = f"differs from the {TFAA_POLICY} current-period target"
        elif sm in out and not _same_target(out[sm]["w"], w):
            why = "differs from the history row of the same month"
            out.pop(sm)
        if why:
            bad.append(f"official {close}: {why}")
        else:
            out[sm] = {"w": w, "src": "TFAA_PUBLISHED"}

    pv = state.get("preview")
    if pv is not None and not isinstance(pv, dict):
        bad.append("preview malformed")
    elif pv and pv.get("target"):
        sm = _tfaa_signal_month(pv.get("signalClose"))
        w = _tfaa_target(pv.get("target"))
        if sm is None or w is None:
            bad.append(f"preview {pv.get('signalClose')}")
        elif sm not in out:                                   # a preview never overrides a published month
            out[sm] = {"w": w, "src": "TFAA_PREVIEW"}
    return out, bad


def tfaa_weights(book: dict, m, i):
    """(weights, source).  A month without a published target gets a BIL placeholder marked
    TFAA_UNAVAILABLE_BIL: such a month can be shown as a preview but never locked."""
    key = str(m.index[i])
    s = _zero()
    if key in book:
        for a, v in book[key]["w"].items():
            s[a] += v
        return s, book[key]["src"]
    s["BIL"] = 1.0
    return s, "TFAA_UNAVAILABLE_BIL"


# ════════════════════════════════════════════════════════════════════════════
# 6. CORE, ADAPTIVE, ASSET CLASS, IRP
# ════════════════════════════════════════════════════════════════════════════
def core_weights(adaa, f2r):
    """v1_5 Core from the 5-sleeve ADAA mix and F2R."""
    return CORE_MIX["ADAA"] * adaa + CORE_MIX["F2R"] * f2r


def core_from(sleeves: dict, f2r, tfaa, definition: str | None = None):
    """Core of the given definition from the five ADAA sleeves, F2R and (v2_0) TFAA.
    v1_5 keeps the exact float operations of the earlier releases (bit-identical locks)."""
    definition = definition or CORE_DEFINITION
    if definition == "v1_5":
        return core_weights(sum(SLEEVE_MIX[k] * sleeves[k] for k in SLEEVE_MIX), f2r)
    if definition == "v2_0":
        return (sum(V2_MIX[k] * sleeves[k] for k in SLEEVE_MIX)
                + V2_MIX["TFAA"] * tfaa + V2_MIX["F2R"] * f2r)
    raise RuntimeError(f"unknown CORE_DEFINITION {definition!r}")


def apply_risk_budget(core, rb):
    w = core * rb
    w["BIL"] += 1.0 - rb
    return w


def reference_adaptive(ref: dict | None) -> dict[str, dict]:
    if not ref or "Adaptive Portfolio" not in ref:
        return {}
    df = ref["Adaptive Portfolio"]
    out = {}
    pri = {"OFFICIAL": 0, "PREVIEW": 1, "HISTORY": 2, "FORWARD_MONITOR": 3}
    v3 = author_is_v3(ref)
    for _, r in df.sort_values("Status", key=lambda s: s.map(pri)).iterrows():
        key = str(r["Signal Month"]) + ("P" if r["Status"] == "PREVIEW" else "")
        out.setdefault(key, {"state": r["State"], "rb": float(r["Risk Budget"]), "status": r["Status"],
                             **({"model": AUTHOR_V3_IDENTITY} if v3 else {})})
    return out


def reference_row_problems(row: dict | None) -> list[str]:
    """Invariants every published Adaptive row has satisfied (2021-04..2026-11). A row that breaks
    one is never applied (RB falls back to 1.0) and is flagged."""
    if row is None:
        return ["missing"]
    p = []
    if row.get("status") not in REF_USABLE_STATUS:
        p.append(f"status {row.get('status')!r} not executable")
    st, rb = row.get("state"), row.get("rb")
    if st not in ("NORMAL", "DEFENSIVE"):
        p.append(f"state {st!r}")
    if not isinstance(rb, (int, float)) or not math.isfinite(rb):
        p.append(f"risk budget {rb!r}")
    elif st == "NORMAL" and abs(rb - 1.0) > 1e-9:
        p.append(f"NORMAL with RB {rb}")
    elif st == "DEFENSIVE" and not (ADAPTIVE_FLOOR - 1e-9 <= rb < 1.0):
        p.append(f"DEFENSIVE with RB {rb} outside [{ADAPTIVE_FLOOR}, 1)")
    return p


def adaptive_proxy(core, daily, asof, m, i):
    """Transparent stand-in for the private PPO+vol hybrid (YOUR rule, not the author's).
    Mirrors the documented hybrid shape: DEFENSIVE only if BOTH signals indicate caution.
      trend  : the author's fixed 12-month defensive trend rule
               (protection-patience-replication/src/build_strategy_panel.py:
                trailing 12m market wealth / trailing 12m cash wealth - 1 <= 0), SPY vs BIL;
      vol    : point-in-time volatility budget = target vol / 63-day realised Core vol < 1."""
    rets = daily.loc[:asof, UNIVERSE].pct_change(fill_method=None).tail(PROXY_VOL_WINDOW)
    sigma = float((rets.fillna(0.0) @ core).std(ddof=1) * math.sqrt(252))
    vol_budget = 1.0 if sigma <= 0 else min(1.0, PROXY_TARGET_VOL / sigma)
    spy, bil = _p(m, "SPY"), _p(m, "BIL")
    trailing_excess = float((spy[i] / spy[i - 12]) / (bil[i] / bil[i - 12]) - 1.0)
    caution = trailing_excess <= 0.0
    diag = {"sigma": sigma, "vol_budget": vol_budget, "trend12_excess": trailing_excess}
    if caution and vol_budget < 1:
        return "DEFENSIVE", max(ADAPTIVE_FLOOR, vol_budget), diag
    return "NORMAL", 1.0, diag


def asset_classes(w):
    return {k: float(w[v].sum()) for k, v in ASSET_CLASS.items()}


def check_irp_map(account: str) -> dict:
    """The account's map must cover every US ticker and use only codes confirmed for that account."""
    if account not in IRP_MAPS:
        raise RuntimeError(f"IRP account {account!r} unknown (have {sorted(IRP_MAPS)})")
    mp, ok = IRP_MAPS[account], IRP_VERIFIED.get(account, {})
    missing = [t for t in UNIVERSE if t not in mp]
    if missing:
        raise RuntimeError(f"IRP {account}: no mapping for {missing}")
    bad = sorted({v[0] for v in mp.values() if v[0] not in ok})
    if bad:
        raise RuntimeError(f"IRP {account}: codes not in IRP_VERIFIED: {bad}")
    if IRP_OVERFLOW not in ok or not any(v[0] == IRP_OVERFLOW for v in mp.values()):
        raise RuntimeError(f"IRP {account}: overflow code {IRP_OVERFLOW} not mapped/verified")
    return mp


def to_irp(w_us: pd.Series, account: str) -> dict:
    mp = check_irp_map(account)
    rows: dict[str, dict] = {}
    for t, wt in w_us.items():
        if wt <= TOL:
            continue
        code, name, cls, note = mp[t]
        r = rows.setdefault(code, {"code": code, "name": name, "class": cls, "weight": 0.0,
                                   "from": [], "notes": set()})
        r["weight"] += float(wt)
        r["from"].append(t)
        if note:
            r["notes"].add(f"{t}: {note}")
    risk = sum(r["weight"] for r in rows.values() if r["class"] == "RISK")
    cap = IRP_RISK_CAP - IRP_CAP_BUFFER
    moved = 0.0
    if risk > cap:
        scale = cap / risk
        for r in rows.values():
            if r["class"] == "RISK":
                moved += r["weight"] * (1 - scale)
                r["weight"] *= scale
        code = IRP_OVERFLOW
        name = next(v[1] for v in mp.values() if v[0] == code)
        r = rows.setdefault(code, {"code": code, "name": name, "class": "SAFE", "weight": 0.0,
                                   "from": [], "notes": set()})
        r["weight"] += moved
        r["from"].append("CAP_OVERFLOW")
    out = sorted(rows.values(), key=lambda r: -r["weight"])
    for r in out:
        r["notes"] = sorted(r["notes"])
    total = sum(r["weight"] for r in out)
    if abs(total - 1) > 1e-8:
        raise RuntimeError(f"IRP weights sum {total}")
    risk_after = sum(r["weight"] for r in out if r["class"] == "RISK")
    return {"rows": out, "risk_before_cap": risk, "risk_after_cap": risk_after,
            "moved_to_safe": moved, "cap": IRP_RISK_CAP, "cap_target": cap,
            "account": account, "account_name": IRP_ACCOUNT_NAMES[account]}


def check_weights(w: pd.Series, label: str):
    if (w < -TOL).any():
        raise RuntimeError(f"{label}: negative weight {w[w < -TOL].to_dict()}")
    if abs(float(w.sum()) - 1.0) > 1e-8:
        raise RuntimeError(f"{label}: weights sum {w.sum()}")


# ════════════════════════════════════════════════════════════════════════════
# 7. DECISIONS
# ════════════════════════════════════════════════════════════════════════════
@dataclass
class Decision:
    status: str              # OFFICIAL | PREVIEW | HISTORY
    signal_month: str
    holding_month: str
    core: pd.Series
    adaptive: pd.Series
    state: str
    rb: float
    sources: dict

    def to_json(self):
        return {
            "status": self.status, "signal_month": self.signal_month,
            "holding_month": self.holding_month, "state": self.state, "risk_budget": self.rb,
            "core": {k: round(float(v), 10) for k, v in self.core.items()},
            "adaptive": {k: round(float(v), 10) for k, v in self.adaptive.items()},
            "sources": self.sources,
        }


def adaptive_rule(mode: str, status: str, kind: str, sm: str, ref_adapt: dict,
                  proxy: tuple[str, float]) -> tuple[str, float, str, dict | None]:
    """Return (state, rb, source, reference_seen).  kind: LIVE | BACKFILL | PREVIEW.

    reference_only: only a LIVE official lock may use the author's row, and only if that row is
    already in the workbook fetched by this run (= published before the lock) and passes
    reference_row_problems().  Backfilled months and previews are RB = 1.0: the author's values
    for them were not available in real time, so they stay in the reference ledger."""
    if mode == "proxy":
        return proxy[0], proxy[1], "PROXY_VOL_TREND", None
    if mode == "reference_then_proxy":                        # pre-1.1 behaviour, diagnostic only
        key = sm + ("P" if status == "PREVIEW" else "")
        if key in ref_adapt:
            r = ref_adapt[key]
            return r["state"], r["rb"], f"REFERENCE_{r['status']}", r
        return proxy[0], proxy[1], "PROXY_VOL_TREND", None
    if mode == "core_only":
        return "NORMAL", 1.0, "CORE_ONLY", ref_adapt.get(sm)
    if mode != "reference_only":
        raise RuntimeError(f"unknown ADAPTIVE_MODE {mode!r}")
    row = ref_adapt.get(sm)                                   # never the 'P' (PREVIEW) key
    if kind == "PREVIEW":
        return "NORMAL", 1.0, "CORE_DEFAULT_PREVIEW", ref_adapt.get(sm + "P")
    if kind == "BACKFILL":
        return "NORMAL", 1.0, "CORE_DEFAULT_BACKFILL", row
    if row is None:
        return "NORMAL", 1.0, "CORE_DEFAULT_REFERENCE_NOT_PUBLISHED", None
    if reference_row_problems(row):
        return "NORMAL", 1.0, "CORE_DEFAULT_REFERENCE_REJECTED", row
    if row.get("model") == AUTHOR_V3_IDENTITY:
        if AUTHOR_V3_ADAPTIVE not in AUTHOR_V3_ADAPTIVE_POLICIES:
            raise RuntimeError(f"unknown AUTHOR_V3_ADAPTIVE {AUTHOR_V3_ADAPTIVE!r}")
        if AUTHOR_V3_ADAPTIVE != "applied":
            return "NORMAL", 1.0, "CORE_DEFAULT_AUTHOR_V3_RB_NOT_APPLIED", row
        return row["state"], float(row["rb"]), f"REFERENCE_{row['status']}_AT_LOCK_V3", row
    return row["state"], float(row["rb"]), f"REFERENCE_{row['status']}_AT_LOCK", row


def decide(status, m, i, daily, unrate, f2r, ref_adapt, asof, kind: str = "LIVE",
           mode: str | None = None, tfaa: dict | None = None) -> Decision:
    mode = mode or ADAPTIVE_MODE
    if CORE_DEFINITION not in CORE_DEFINITIONS:
        raise RuntimeError(f"unknown CORE_DEFINITION {CORE_DEFINITION!r}")
    _, sleeves, carried = adaa_weights(m, i, unrate)
    f2w, f2src = f2r_weights(f2r, m, i)
    if CORE_DEFINITION == "v2_0":
        tfw, tfsrc = tfaa_weights(tfaa or {}, m, i)
    else:
        tfw, tfsrc = None, "NOT_USED_V1_5"
    core = core_from(sleeves, f2w, tfw)
    sm = str(m.index[i])
    p_state, p_rb, diag = adaptive_proxy(core, daily, asof, m, i)
    state, rb, asrc, seen = adaptive_rule(mode, status, kind, sm, ref_adapt, (p_state, p_rb))
    if state == "NORMAL" and rb != 1.0 or state == "DEFENSIVE" and not (ADAPTIVE_FLOOR - 1e-9 <= rb < 1.0) \
            or state not in ("NORMAL", "DEFENSIVE"):
        raise RuntimeError(f"adaptive {sm}: inconsistent state/RB {state}/{rb}")
    adaptive = apply_risk_budget(core, rb)
    check_weights(core, f"core {sm}")
    check_weights(adaptive, f"adaptive {sm}")
    return Decision(status, sm, str(m.index[i] + 1), core, adaptive, state, rb, {
        "f2r": f2src, "adaptive": asrc, "adaptive_mode": mode, "unrate_carried": carried,
        "asof": str(asof.date()),
        "reference_seen": None if seen is None else {"status": seen["status"], "state": seen["state"],
                                                     "rb": seen["rb"], "problems": reference_row_problems(seen)
                                                     if seen.get("status") != "PREVIEW" else []},
        "proxy": {"state": p_state, "rb": p_rb, **{k: (round(v, 6) if isinstance(v, float) else v)
                                                   for k, v in diag.items()}},
        "sleeves": {k: {a: round(float(x), 6) for a, x in v.items() if x > TOL} for k, v in sleeves.items()},
        **({} if CORE_DEFINITION == "v1_5" else {
            "core_definition": CORE_DEFINITION, "tfaa": tfsrc,
            "tfaa_target": {a: round(float(x), 6) for a, x in tfw.items() if x > TOL}}),
    })


def load_lock() -> list[dict]:
    if LOCK_JSON.exists():
        return json.loads(LOCK_JSON.read_text(encoding="utf-8"))
    return []


def save_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    # Bytes, not text mode: text mode turns "\n" into "\r\n" on Windows, so a local run would
    # rewrite the append-only lock with different bytes. Linux output is unchanged.
    tmp.write_bytes(json.dumps(obj, ensure_ascii=False, indent=1).encode("utf-8"))
    tmp.replace(path)


def _canon(x) -> str:
    return json.dumps(x, sort_keys=True, ensure_ascii=False)


def assert_lock_append_only(before: list[dict], after: list[dict]) -> int:
    """Every previously locked month must survive byte-for-byte; only new months may be added.
    Returns the number of new entries.  Any violation aborts the run (nothing is written)."""
    b = {d["signal_month"]: _canon(d) for d in before}
    a = {d["signal_month"]: _canon(d) for d in after}
    if len(b) != len(before) or len(a) != len(after):
        raise RuntimeError("duplicate signal months in the official lock")
    lost = sorted(set(b) - set(a))
    changed = sorted(k for k in b if k in a and a[k] != b[k])
    if lost or changed:
        raise RuntimeError(f"official lock is append-only: removed {lost}, changed {changed}")
    if [d["signal_month"] for d in after] != sorted(a):
        raise RuntimeError("official lock not in signal-month order")
    return len(a) - len(b)


# ── reference ledger: what the author published, and when this pipeline first saw it ──────────
def load_ref_ledger() -> dict:
    if REF_LEDGER_JSON.exists():
        return json.loads(REF_LEDGER_JSON.read_text(encoding="utf-8"))
    return {"schema": "pds-lite/reference-adaptive/1", "source": REF_WORKBOOK_URL,
            "note": "Author-published Adaptive rows, reference only. Never used to rewrite official_history.json.",
            "rows": {}}


def update_ref_ledger(ledger: dict, ref, now_utc: datetime) -> tuple[dict, list[str]]:
    """Append-only: new rows are added with first_seen_utc; a changed value appends a revision;
    a row that disappears keeps its last value and gets missing_since_utc.  Nothing is deleted.
    Rows present when the ledger is first created are marked seeded=true (their real publication
    time is unknown)."""
    led = json.loads(json.dumps(ledger))                     # deep copy
    rows = led.setdefault("rows", {})
    seeding = not rows
    ts = now_utc.isoformat(timespec="seconds")
    notes: list[str] = []
    led["last_fetch_utc"] = ts
    if not ref or "Adaptive Portfolio" not in ref:
        led["last_fetch_ok"] = False
        return led, ["REFERENCE_UNAVAILABLE"]
    led["last_fetch_ok"] = True
    seen = set()
    for _, r in ref["Adaptive Portfolio"].iterrows():
        sm, status = str(r["Signal Month"]), str(r["Status"])
        key = f"{sm}|{status}"
        seen.add(key)
        cur = {"state": str(r["State"]), "risk_budget": float(r["Risk Budget"])}
        if key not in rows:
            rows[key] = {"signal_month": sm, "status": status, **cur, "first_seen_utc": ts,
                         "last_seen_utc": ts, "seeded": seeding, "revisions": []}
            if not seeding:
                notes.append(f"REFERENCE_NEW {key} {cur['state']} {cur['risk_budget']:.4f}")
            continue
        row = rows[key]
        row["last_seen_utc"] = ts
        row.pop("missing_since_utc", None)
        if row["state"] != cur["state"] or abs(row["risk_budget"] - cur["risk_budget"]) > 1e-9:
            row["revisions"].append({"seen_utc": ts, "from": {"state": row["state"],
                                                               "risk_budget": row["risk_budget"]}, "to": cur})
            row.update(cur)
            notes.append(f"REFERENCE_REVISED {key} -> {cur['state']} {cur['risk_budget']:.4f}")
    for key, row in rows.items():
        if key not in seen and "missing_since_utc" not in row:
            row["missing_since_utc"] = ts
    led["rows"] = dict(sorted(rows.items()))
    return led, notes


def reference_view(ledger: dict, sm: str | None, preview: bool = False) -> dict | None:
    """Best published row for a signal month from the ledger (for display only)."""
    if not sm:
        return None
    order = ("PREVIEW",) if preview else ("OFFICIAL", "FORWARD_MONITOR", "HISTORY")
    for st in order:
        r = ledger.get("rows", {}).get(f"{sm}|{st}")
        if r:
            return {k: r[k] for k in ("signal_month", "status", "state", "risk_budget", "first_seen_utc",
                                      "seeded") if k in r}
    return None


def series_from(d: dict) -> pd.Series:
    return pd.Series({a: float(d.get(a, 0.0)) for a in UNIVERSE})


# ════════════════════════════════════════════════════════════════════════════
# 8. VALIDATION against the author's published workbook
# ════════════════════════════════════════════════════════════════════════════
def validate_against_reference(decisions: list[dict], ref, f2r: dict | None = None) -> dict:
    """Locked months vs the author's current publication (information only).  For a V3-form workbook
    the bridge needs each lock's LAA sleeve (recorded in the lock) and the published F2R target of
    that month (f2r = f2r_book(...)); without them the month counts as a mismatch."""
    if not ref or "Core Portfolio" not in ref:
        return {"available": False}
    df = ref["Core Portfolio"]
    months = set(df[df["Status"] != "PREVIEW"]["Signal Month"].astype(str))
    diffs, mism = [], []
    for d in decisions:
        sm = d["signal_month"]
        if sm not in months:
            continue
        ref_w = _author_core(ref, sm)
        if ref_w is None:                                 # duplicate author rows that disagree
            diffs.append(float("inf"))
            mism.append({"signal_month": sm, "max_abs_diff": None, "reason": "author rows disagree"})
            continue
        laa = (d.get("sources") or {}).get("sleeves", {}).get("LAA")
        f2w = (f2r or {}).get(sm)
        diff = core_vs_author(series_from(d["core"]), ref_w, None if laa is None else series_from(laa),
                              None if f2w is None else series_from(f2w["w"]))
        diffs.append(diff)
        if diff > 1e-6:
            mism.append({"signal_month": sm, "max_abs_diff": diff if math.isfinite(diff) else None})
    finite = [x for x in diffs if math.isfinite(x)]
    return {"available": True, "months_checked": len(diffs),
            "exact_matches": int(sum(x <= 1e-6 for x in diffs)),
            "max_abs_diff": max(finite) if finite else None, "mismatches": mism[-12:]}


def validate_definition(m, unrate, f2r, tfaa, ref, backfill_from: str, last_off, through: str | None = None) -> dict:
    """Does this engine reproduce the author's published Core of the CURRENT definition?  Every
    non-preview author month is recomputed from our sleeves + published F2R (+ TFAA) and compared.
    Locked months are not involved: a lock is never recomputed, and months locked under an earlier
    definition (v1_5) are expected to differ from the author's current-definition reconstruction.
    through: only months up to this signal month (the manual-release check uses the latest lock, so
    the month being released is judged by its own Core comparison, as before)."""
    if not ref or "Core Portfolio" not in ref:
        return {"available": False}
    df = ref["Core Portfolio"]
    df = df[df["Status"] != "PREVIEW"].copy()
    df["Signal Month"] = df["Signal Month"].astype(str)
    diffs, mism, skipped = [], [], []
    for sm in sorted(set(df["Signal Month"])):
        p = pd.Period(sm, "M")
        if sm < backfill_from or p > last_off or p not in m.index or (through and sm > through):
            continue
        i = m.index.get_loc(p)
        if _author_core_conflict(ref, sm):                    # duplicate author rows that disagree
            diffs.append(float("inf"))
            mism.append({"signal_month": sm, "max_abs_diff": None, "reason": "author rows disagree"})
            continue
        try:
            _, sl, _ = adaa_weights(m, i, unrate)
        except RuntimeError:
            skipped.append(sm)
            continue
        f2w, _ = f2r_weights(f2r, m, i)
        tfw, tfsrc = tfaa_weights(tfaa or {}, m, i) if CORE_DEFINITION == "v2_0" else (None, None)
        diff = core_vs_author(core_from(sl, f2w, tfw), _author_core(ref, sm), sl["LAA"], f2w)
        diffs.append(diff)
        if diff > 1e-6:
            mism.append({"signal_month": sm, "max_abs_diff": diff if math.isfinite(diff) else None,
                         **({"tfaa": tfsrc} if tfsrc and tfsrc != "TFAA_PUBLISHED" else {})})
    finite = [x for x in diffs if math.isfinite(x)]
    # skipped = author months our engine could not compute (sleeve data too short): they count as
    # unchecked, and a non-empty list keeps the check from reading as complete.
    return {"available": True, "definition": CORE_DEFINITION,
            "basis": "engine recomputation of the current Core definition vs the author's published Core"
                     + (f" ({AUTHOR_V3_IDENTITY} through the V3 bridge)" if author_is_v3(ref) else ""),
            "author_model": AUTHOR_V3_IDENTITY if author_is_v3(ref) else "v2_form",
            "months_checked": len(diffs) + len(skipped), "exact_matches": int(sum(x <= 1e-6 for x in diffs)),
            "max_abs_diff": max(finite) if finite else None, "mismatches": mism[-12:], "skipped": skipped}


# ════════════════════════════════════════════════════════════════════════════
# 9. PAYLOAD
# ════════════════════════════════════════════════════════════════════════════
def _rows(w_core: dict, w_adapt: dict, prev: dict | None):
    rows = []
    for t in UNIVERSE:
        c, a = float(w_core.get(t, 0)), float(w_adapt.get(t, 0))
        p = float(prev.get(t, 0)) if prev else None
        if c > TOL or a > TOL or (p and p > TOL):
            rows.append({"ticker": t, "name": NAMES[t], "core": c, "adaptive": a,
                         "delta": None if p is None else a - p,
                         "class": next(k for k, v in ASSET_CLASS.items() if t in v)})
    return sorted(rows, key=lambda r: -r["adaptive"])


def _block(d: dict | None, prev_adapt: dict | None):
    if not d:
        return None
    ad = series_from(d["adaptive"])
    co = series_from(d["core"])
    # target-to-target turnover (ignores intra-month drift, so it understates real turnover)
    l1 = float((ad - series_from(prev_adapt)).abs().sum()) if prev_adapt else None
    out = {
        "status": d.get("status"),
        "signal_month": d["signal_month"], "holding_month": d["holding_month"],
        "state": d["state"], "risk_budget": d["risk_budget"], "sources": d.get("sources", {}),
        "turnover_one_way": None if l1 is None else l1 / 2,
        "est_cost": None if l1 is None else l1 * COST_PER_SIDE,
        "us": _rows(d["core"], d["adaptive"], prev_adapt),
        "asset_class": {"core": asset_classes(co), "adaptive": asset_classes(ad)},
    }
    accts = {a: {"adaptive": to_irp(ad, a), "core": to_irp(co, a)} for a in IRP_MAPS}
    out["irp_accounts"] = accts
    out["irp"] = accts[IRP_DEFAULT_ACCOUNT]          # legacy key, same value as the Samsung account
    return out


def record_class(d: dict) -> str:
    """LIVE = locked by the scheduled run within LIVE_LOCK_MAX_DAYS of the signal cutoff;
    RECONSTRUCTED = filled in later (backfill or a late first run).  Derived, never stored."""
    try:
        cutoff = datetime.fromisoformat(d["sources"]["asof"]).replace(tzinfo=timezone.utc)
        locked = datetime.fromisoformat(d["locked_at_utc"])
    except (KeyError, TypeError, ValueError):
        return "UNKNOWN"
    if d.get("origin") == "LIVE" and (locked - cutoff).days <= LIVE_LOCK_MAX_DAYS:
        return "LIVE"
    return "RECONSTRUCTED"


def build_payload(history: list[dict], preview: dict | None, validation: dict, mode: str,
                  asof: str, flags: list[str], reference: dict | None = None) -> dict:
    history = sorted(history, key=lambda d: d["signal_month"])
    official = history[-1]
    prev = history[-2]["adaptive"] if len(history) > 1 else None
    now = datetime.now(timezone.utc)
    trend = [{"signal_month": d["signal_month"], "holding_month": d["holding_month"],
              "state": d["state"], "risk_budget": d["risk_budget"],
              "adaptive_source": d.get("sources", {}).get("adaptive"), "record_class": record_class(d),
              "core": asset_classes(series_from(d["core"])),
              "adaptive": asset_classes(series_from(d["adaptive"]))} for d in history]
    out = {
        "schema": "pds-lite/1", "engine": ENGINE_VERSION, "mode": mode,
        "generated_at_utc": now.isoformat(timespec="seconds"),
        "generated_at_kst": now.astimezone(KST).strftime("%Y-%m-%d %H:%M KST"),
        "market_asof": asof, "flags": flags,
        "official": _block(official, prev),
        "preview": _block(preview, official["adaptive"]) if preview else None,
        "history": trend, "validation": validation,
        "config": {"sleeve_mix": SLEEVE_MIX, "core_mix": CORE_MIX, "core_definition": CORE_DEFINITION,
                   "core_definition_text": CORE_DEFINITION_TEXT.get(CORE_DEFINITION),
                   "v2_mix": V2_MIX, "official_requires_tfaa_published": OFFICIAL_REQUIRES_TFAA_PUBLISHED,
                   "adaptive_mode": ADAPTIVE_MODE,
                   "adaptive_floor": ADAPTIVE_FLOOR, "irp_cap": IRP_RISK_CAP,
                   "irp_cap_buffer": IRP_CAP_BUFFER,
                   "official_requires_f2r_published": OFFICIAL_REQUIRES_F2R_PUBLISHED,
                   "official_requires_author_core": OFFICIAL_REQUIRES_AUTHOR_CORE,
                   "lock_deadline_day": LOCK_DEADLINE_DAY,
                   "lock_final_check_utc_hour": LOCK_FINAL_CHECK_UTC_HOUR},
        "disclaimer": "Research reconstruction for personal monitoring. Not investment advice.",
    }
    if reference is not None:
        out["reference"] = reference
    return out


# ════════════════════════════════════════════════════════════════════════════
# 10. MODES
# ════════════════════════════════════════════════════════════════════════════
def run_reference(ref) -> dict:
    """Mirror the author's published workbook (no prices needed)."""
    if not ref:
        raise RuntimeError("reference workbook unavailable")
    if author_is_v3(ref):
        raise RuntimeError(f"reference mode mirrors V2-form workbooks only: {AUTHOR_V3_IDENTITY} holds "
                           f"{AUTHOR_V3_EXTRA}, which the engine universe does not")
    core = ref["Core Portfolio"]
    adapt = ref["Adaptive Portfolio"]
    amap = reference_adaptive(ref)
    hist, preview = [], None
    for _, r in core.iterrows():
        sm = str(r["Signal Month"])
        key = sm + ("P" if r["Status"] == "PREVIEW" else "")
        cw = r[UNIVERSE].astype(float)
        a = amap.get(key)
        state, rb = (a["state"], a["rb"]) if a else ("NORMAL", 1.0)
        aw = apply_risk_budget(cw, rb)
        d = {"status": r["Status"], "signal_month": sm, "holding_month": str(r["Holding Month"]),
             "state": state, "risk_budget": rb,
             "core": cw.to_dict(), "adaptive": aw.to_dict(),
             "sources": {"core": "REFERENCE_WORKBOOK",
                         "adaptive": f"REFERENCE_{a['status']}" if a else "NOT_PUBLISHED_DEFAULT_NORMAL"}}
        if r["Status"] == "PREVIEW":
            preview = d
        else:
            hist.append(d)
    asof = str(adapt["Signal Month"].iloc[0])
    return build_payload(hist, preview, {"available": True, "note": "reference mode = published values"},
                         "reference", asof, ["REFERENCE_MODE"])


def diagnose_faa_variants(m, unrate, f2r, ref, backfill_from, last_off, tfaa: dict | None = None) -> dict:
    """Core match rate vs the published workbook for each FAA variant (other sleeves fixed)."""
    if not ref or "Core Portfolio" not in ref:
        return {}
    df = ref["Core Portfolio"]
    df = df[df["Status"] != "PREVIEW"].set_index("Signal Month")
    out = {v: {"checked": 0, "exact": 0, "miss": []} for v in FAA_VARIANTS}
    for p in m.index:
        sm = str(p)
        if sm < backfill_from or p > last_off or sm not in df.index:
            continue
        i = m.index.get_loc(p)
        base = {"HAA": sleeve_haa(m, i), "BAA": sleeve_baa(m, i), "ADM": sleeve_adm(m, i),
                "LAA": sleeve_laa(m, i, unrate)[0]}
        if any(v is None for v in base.values()):
            continue
        f2w = f2r_weights(f2r, m, i)[0]
        tfw = tfaa_weights(tfaa or {}, m, i)[0] if CORE_DEFINITION == "v2_0" else None
        refw = _author_core(ref, sm)
        if refw is None:                                  # duplicate author rows that disagree
            continue
        for v in FAA_VARIANTS:
            faa = sleeve_faa(m, i, v)
            if faa is None:
                continue
            sl = dict(base, FAA=faa)
            core = core_from(sl, f2w, tfw)
            ok = core_vs_author(core, refw, base["LAA"], f2w) <= 1e-6
            out[v]["checked"] += 1
            out[v]["exact"] += int(ok)
            if not ok:
                out[v]["miss"].append(sm)
    for v in out:
        print(f"[diag] FAA {v}: {out[v]['exact']}/{out[v]['checked']} exact")
    return out


def _author_core_rows(ref, sm: str) -> pd.DataFrame | None:
    if not ref or "Core Portfolio" not in ref:
        return None
    df = ref["Core Portfolio"]
    cols = UNIVERSE + (AUTHOR_V3_EXTRA if author_is_v3(ref) else [])
    return df[(df["Status"] != "PREVIEW") & (df["Signal Month"].astype(str) == sm)][cols].astype(float)


def v3_bridge(core: pd.Series, laa: pd.Series | None, f2r: pd.Series | None,
              author: pd.Series) -> tuple[float, dict | None]:
    """How far the author's V3 Core row is from our V2 Core under the identified V3 relation.
    Returns (deviation, implied DF allocation).  deviation <= 1e-6 means: every non-DF asset matches,
    and what is left on TLT/GLD/DBC(PDBC)/USDU/SPY is exactly one valid DF allocation (15% x
    40/30/20/10 by rank, assets failing the cash filter moved to SPY).  inf = not reconcilable."""
    if laa is None or f2r is None:
        return float("inf"), None
    ours = [core.reindex(UNIVERSE), laa.reindex(UNIVERSE).fillna(0.0), f2r.reindex(UNIVERSE).fillna(0.0)]
    if not all(np.isfinite(x.astype(float).to_numpy()).all() for x in ours):
        return float("inf"), None                         # a NaN of ours never reads as 0
    idx = UNIVERSE + AUTHOR_V3_EXTRA
    a = author.reindex(idx).astype(float)
    if not np.isfinite(a.to_numpy()).all():
        return float("inf"), None
    anchor = V3_ANCHORS["LAA"] * laa.reindex(UNIVERSE).fillna(0.0) \
        + V3_ANCHORS["F2R"] * f2r.reindex(UNIVERSE).fillna(0.0)
    pred = (V3_SCALE * (core.reindex(UNIVERSE).astype(float) - anchor) + anchor).reindex(idx).fillna(0.0)
    x = a - pred
    df_cols = list(DF_ASSETS) + [DF_FALLBACK]
    off = float(x.drop(df_cols).abs().max())
    units = x[df_cols] / V3_DF_WEIGHT * 10                  # DF weights in tenths (4,3,2,1 or 0)
    snap = units.round()
    dev = max(off, float(((units - snap) * V3_DF_WEIGHT / 10).abs().max()))
    ranks = sorted(int(snap[k]) for k in DF_ASSETS if snap[k] != 0)
    valid = (all(snap[k] >= 0 for k in df_cols) and len(set(ranks)) == len(ranks)
             and set(ranks) <= {round(10 * w) for w in DF_RANK_WEIGHTS} and int(snap.sum()) == 10
             and np.isfinite(dev))
    df = {k: round(float(snap[k]) / 10, 1) for k in df_cols if snap[k] > 0}
    return (dev if valid else float("inf")), (df if valid else None)


def _finite_or_none(x: float) -> float | None:
    return x if math.isfinite(x) else None             # JSON has no Infinity


def core_vs_author(core: pd.Series, acore: pd.Series, laa: pd.Series | None = None,
                   f2r: pd.Series | None = None) -> float:
    """Max deviation of our Core from the author's row: plain max |diff| for a V2-form row, the V3
    bridge for a V3-form row (needs our LAA sleeve and F2R target).  Never NaN: a NaN in our Core or
    the author's row gives inf (a missing LAA/F2R entry is 0 = not held)."""
    if all(a in acore.index for a in AUTHOR_V3_EXTRA):
        return v3_bridge(core, laa, f2r, acore)[0]
    x = (core.reindex(UNIVERSE).astype(float) - acore.reindex(UNIVERSE).astype(float)).to_numpy()
    return float(np.abs(x).max()) if np.isfinite(x).all() else float("inf")


def fetch_v3_extra_prices(start: str = PRICE_START) -> pd.DataFrame | None:
    """Daily adjusted closes of PDBC and USDU for the V3 shadow.  Never raises: None = unavailable."""
    if V3_SHADOW != "on":
        return None
    try:
        import yfinance as yf
        raw = yf.download(V3_SHADOW_TICKERS, start=start, auto_adjust=True, progress=False,
                          threads=False, group_by="column")
        px = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw
        px = px[V3_SHADOW_TICKERS].sort_index()
        px.index = pd.to_datetime(px.index).tz_localize(None)
        px = px.dropna(how="all")
        return px if len(px) >= 300 else None
    except Exception as e:  # noqa: BLE001
        print(f"[v3-shadow] PDBC/USDU download failed: {e}")
        return None


def df_frame(m: pd.DataFrame, extra: pd.DataFrame) -> pd.DataFrame:
    """Month-end closes of the DF assets in engine labels (DBC column = PDBC prices) plus BIL/SPY."""
    e = month_end_frame(extra)
    out = pd.DataFrame({"TLT": m["TLT"], "GLD": m["GLD"], DF_CASH: m[DF_CASH], DF_FALLBACK: m[DF_FALLBACK]})
    out["DBC"] = e["PDBC"].reindex(out.index)
    out["USDU"] = e["USDU"].reindex(out.index)
    return out


def sleeve_df(dm: pd.DataFrame, i: int) -> pd.Series | None:
    """Defense First allocation (engine labels) at row i of df_frame(); None if any input is missing."""
    if i < max(DF_LOOKBACKS):
        return None
    cols = list(DF_ASSETS) + [DF_CASH]
    now = dm.iloc[i][cols].astype(float)
    score = sum(now / dm.iloc[i - k][cols].astype(float) - 1 for k in DF_LOOKBACKS) / len(DF_LOOKBACKS)
    if not np.isfinite(score.to_numpy()).all():
        return None
    w = pd.Series(0.0, index=list(DF_ASSETS) + [DF_FALLBACK])
    order = score[list(DF_ASSETS)].sort_values(ascending=False, kind="stable").index
    for a, wt in zip(order, DF_RANK_WEIGHTS):
        w[a if score[a] > score[DF_CASH] else DF_FALLBACK] += wt
    return w


def v3_core_from(core: pd.Series, laa: pd.Series, f2r: pd.Series, df: pd.Series) -> pd.Series:
    """The V3 Core (engine labels + USDU) from our V2 Core, LAA sleeve, F2R target and DF sleeve."""
    idx = UNIVERSE + AUTHOR_V3_EXTRA
    anchor = V3_ANCHORS["LAA"] * laa.reindex(UNIVERSE).fillna(0.0) \
        + V3_ANCHORS["F2R"] * f2r.reindex(UNIVERSE).fillna(0.0)
    base = (V3_SCALE * (core.reindex(UNIVERSE).astype(float) - anchor) + anchor).reindex(idx).fillna(0.0)
    return base + V3_DF_WEIGHT * df.reindex(idx).fillna(0.0)


def v3_shadow(m, unrate, f2r, tfaa, ref, backfill_from: str, last_off, extra) -> dict:
    """Information only: recompute the V3 Core for every complete month, compare with the author's
    V3 rows (when the workbook is V3) and show the latest one.  Never raises and never feeds a lock,
    a target, a flag or the author-Core checks."""
    try:
        if extra is None:
            return {"available": False, "reason": "PDBC/USDU prices unavailable"}
        dm = df_frame(m, extra)
        is_v3 = bool(ref) and author_is_v3(ref)
        diffs, mism, latest = [], [], None
        for p in m.index:
            sm = str(p)
            if sm < backfill_from or p > last_off:
                continue
            i = m.index.get_loc(p)
            dfw = sleeve_df(dm, i)
            if dfw is None:
                continue
            try:
                _, sl, _ = adaa_weights(m, i, unrate)
            except RuntimeError:
                continue
            f2w, _ = f2r_weights(f2r, m, i)
            tfw, _ = tfaa_weights(tfaa or {}, m, i)
            core = core_from(sl, f2w, tfw, "v2_0")
            v3 = v3_core_from(core, sl["LAA"], f2w, dfw)
            latest = (sm, v3, core, dfw)
            if is_v3:
                a = _author_core(ref, sm)
                if a is None:
                    continue
                d = float((v3 - a.reindex(v3.index).astype(float)).abs().max())
                d = d if math.isfinite(d) else float("inf")
                diffs.append(d)
                if d > 1e-6:
                    mism.append({"signal_month": sm, "max_abs_diff": _finite_or_none(d)})
        if latest is None:
            return {"available": False, "reason": "no complete month"}
        sm, v3, core, dfw = latest
        finite = [x for x in diffs if math.isfinite(x)]
        return {"available": True, "basis": "V2 sleeves + Defense First from prices (information only)",
                "author_model": AUTHOR_V3_IDENTITY if is_v3 else "v2_form",
                "months_checked": len(diffs), "exact_matches": int(sum(x <= 1e-6 for x in diffs)),
                "max_abs_diff": max(finite) if finite else None, "mismatches": mism[-12:],
                "latest": {"signal_month": sm,
                           "core_v3": {k: round(float(v), 10) for k, v in v3.items() if abs(v) > 1e-12},
                           "df": {k: round(float(v), 10) for k, v in dfw.items() if v > 0},
                           "one_way_vs_v2": round(float((v3 - core.reindex(v3.index).fillna(0.0))
                                                         .abs().sum() / 2), 10)}}
    except Exception as e:  # noqa: BLE001  (a shadow error must never stop the engine)
        return {"available": False, "reason": f"error: {type(e).__name__}: {e}"[:300]}


def _author_core_conflict(ref, sm: str) -> bool:
    """True if the author's workbook has more than one non-preview Core row for sm and they differ."""
    rows = _author_core_rows(ref, sm)
    return rows is not None and len(rows) > 1 and float((rows - rows.iloc[0]).abs().max().max()) > 1e-12


def _author_core(ref, sm: str) -> pd.Series | None:
    """The author's Core row for sm; None if missing or if duplicate rows disagree."""
    rows = _author_core_rows(ref, sm)
    if rows is None or rows.empty or _author_core_conflict(ref, sm):
        return None
    return rows.iloc[0]


def lock_deadlines(sm: str) -> tuple[datetime, datetime]:
    """(final_check, hard_deadline) in UTC for signal month sm, both on LOCK_DEADLINE_DAY of the
    holding month: from final_check an incomplete month is BLOCKED; after hard_deadline even
    complete data is never locked automatically."""
    h = pd.Period(sm, "M") + 1
    final = datetime(h.year, h.month, LOCK_DEADLINE_DAY, LOCK_FINAL_CHECK_UTC_HOUR, 0, tzinfo=timezone.utc)
    hard = datetime(h.year, h.month, LOCK_DEADLINE_DAY, 23, 59, 59, tzinfo=timezone.utc)
    return final, hard


def load_events() -> list[dict]:
    if EVENTS_JSON.exists():
        return json.loads(EVENTS_JSON.read_text(encoding="utf-8"))
    return []


def load_releases() -> list[dict]:
    if RELEASES_JSON.exists():
        return json.loads(RELEASES_JSON.read_text(encoding="utf-8"))
    return []


def load_release_auth() -> dict | None:
    try:
        return json.loads(RELEASE_AUTH_PATH.read_text(encoding="utf-8")) if RELEASE_AUTH_PATH.exists() else None
    except ValueError:
        return None


def release_auth_problems(auth: dict | None, month: str) -> list[str]:
    """Who asked and who approved, as gathered from the GitHub API by tools/release_auth.py.
    Missing or unreadable authorization rejects the release (fail closed)."""
    if not auth:
        return ["release authorization not available (run from the update-portfolio workflow on main)"]
    probs = []
    if auth.get("release_month") != month:
        probs.append(f"authorization is for {auth.get('release_month')!r}, not {month}")
    if auth.get("ref") != "refs/heads/main":
        probs.append(f"must run from main, ran from {auth.get('ref')}")
    if auth.get("actor_permission") != "admin":
        probs.append(f"requester {auth.get('actor')} has {auth.get('actor_permission')!r} permission, admin required")
    env = auth.get("environment") or {}
    if not env.get("required_reviewers"):
        probs.append(f"environment {RELEASE_ENVIRONMENT} has no required reviewers configured")
    approved = [a for a in auth.get("approvals") or []
                if a.get("state") == "approved" and RELEASE_ENVIRONMENT in (a.get("environments") or [])]
    if not approved:
        probs.append(f"no approval recorded for environment {RELEASE_ENVIRONMENT} in this run")
    elif env.get("prevent_self_review") and approval_type(auth) != "independent":
        probs.append("prevent_self_review is on but the only approval is the requester's own")
    return probs


def approval_type(auth: dict | None) -> str | None:
    """'independent' if someone other than the requester approved, 'self-confirmation' if only the
    requester did (the normal case in a one-person repository: a deliberate second step, not a
    second person), None without an approval."""
    users = {a.get("user") for a in (auth or {}).get("approvals") or []
             if a.get("state") == "approved" and RELEASE_ENVIRONMENT in (a.get("environments") or [])}
    if not users:
        return None
    return "independent" if users - {(auth or {}).get("actor")} else "self-confirmation"


def release_input_problems(daily, now_utc: datetime, unrate_src: str, f2r_state, ref,
                           lock_before: list[dict], parity: dict | None = None,
                           tfaa_state: dict | None = None) -> list[str]:
    """Checks a manual release needs on top of official F2R (+TFAA) + matching author Core: the
    approval reason, every public input fetched live, fresh prices (integrity was already checked
    in fetch_prices) and the author's published Core history reproduced by this engine (current
    definition, `parity` = validate_definition(); before v2_0 this compared the locked Core)."""
    probs = release_auth_problems(load_release_auth(), MANUAL_RELEASE_MONTH)
    if not MANUAL_RELEASE_REASON:
        probs.append("approval reason missing (workflow input release_reason)")
    if OPERATOR_HALT:
        probs.append("operator halt is active (PDS_HALT)")
    if f2r_state is None:
        probs.append("F2R endpoint unavailable")
    if CORE_DEFINITION == "v2_0" and tfaa_state is None:
        probs.append("TFAA page unavailable")
    if not ref:
        probs.append("author workbook unavailable")
    if unrate_src == "CACHE":
        probs.append("UNRATE from cache (FRED and BLS both failed)")
    age = (now_utc.date() - daily.index[-1].date()).days
    if age > RELEASE_MAX_PRICE_AGE_DAYS:
        probs.append(f"prices stale: last close {daily.index[-1].date()} ({age} days old)")
    if ref:
        v = parity if parity is not None else validate_against_reference(lock_before, ref)
        if v.get("months_checked") and v["exact_matches"] != v["months_checked"]:
            probs.append(f"author Core history mismatch: {v['exact_matches']}/{v['months_checked']} months")
    return probs


def _event(events: list[dict], sm: str, kind: str, now_utc: datetime, detail: str, once: bool = True):
    if once and any(e["signal_month"] == sm and e["event"] == kind for e in events):
        return
    events.append({"signal_month": sm, "event": kind, "at_utc": now_utc.isoformat(timespec="seconds"),
                   "detail": detail})


def rebalance_action(live, official: dict) -> dict:
    """What the operator should do now.  FOLLOW_OFFICIAL: the newest month is locked; WAIT: inside
    days 1-10, official data incomplete, do not trade; HALTED: deadline passed incomplete, keep the
    current holdings and stop automatic rebalancing until a manual release."""
    off = official["signal_month"]
    if live is not None and live[0] == "OPERATOR_HALT":
        sm = live[1]
        return {"code": "HALTED", "month": sm, "in_force": off, "reason": "operator halt (PDS_HALT)",
                "message": f"⛔ 운영자 중지(PDS_HALT): 신규 잠금·자동 리밸런싱 없음. 현재 보유 자산을 그대로 "
                           f"유지하세요(마지막 공식 {off}). 저장소 변수 PDS_HALT를 지우면 다음 실행부터 정상 동작."}
    if live is None:
        return {"code": "FOLLOW_OFFICIAL", "month": off, "in_force": off, "reason": None,
                "message": f"공식 목표 {off}→{official['holding_month']} 유효. 신규 잠금 대상 월 없음."}
    code, d, why, final_check = live
    sm = d["signal_month"]
    out = {"code": code, "month": sm, "in_force": off, "reason": why,
           "final_check_utc": final_check.isoformat(timespec="minutes")}
    if code == "FOLLOW_OFFICIAL":
        out["message"] = f"{sm} 공식 목표 확정({d['holding_month']} 보유). 이 목표로만 리밸런싱."
    elif code == "WAIT":
        out["message"] = (f"{sm} 잠금 대기: {why}. 매월 {LOCK_DEADLINE_DAY}일까지 매일 재확인. "
                          f"리밸런싱하지 말고 현재 보유를 유지하세요(직전 공식 {off}).")
    else:
        out["message"] = (f"⛔ {sm} 자동 리밸런싱 중지: {why}. 현재 보유 자산을 그대로 유지하세요. "
                          f"직접 확인한 뒤 release_month={sm}, release_reason을 넣어 실행해야만 해제되며, "
                          f"공식 F2R·TFAA(v2.0)·원작자 Core 일치·입력 데이터 정상일 때만 잠깁니다.")
    return out


def target_turnover(new: dict, prev: dict | None) -> float | None:
    """One-way target-to-target turnover between two weight dicts (None without a previous target)."""
    if not prev:
        return None
    keys = set(new) | set(prev)
    return sum(abs(float(new.get(k, 0)) - float(prev.get(k, 0))) for k in keys) / 2


def lock_sanity(d: dict, prev: dict | None) -> tuple[list[str], list[str]]:
    """(hard, soft) problems of a record about to be locked, checked in its saved (JSON) form.
    hard: malformed weights -> never locked (also not by a manual release).
    soft: turnover vs the previous official above MAX_LOCK_TURNOVER -> held for a human look."""
    hard: list[str] = []
    for k in ("core", "adaptive"):
        w = d.get(k) or {}
        bad = [a for a in w if a not in UNIVERSE]
        vals = [float(v) for v in w.values()]
        if not w or bad or any(not math.isfinite(v) for v in vals):
            hard.append(f"{k} weights malformed ({bad[:3] or 'empty or non-finite'})")
            continue
        if min(vals) < -TOL:
            hard.append(f"{k} has a negative weight {min(vals):.6f}")
        if abs(sum(vals) - 1.0) > LOCK_WEIGHT_TOL:
            hard.append(f"{k} weights sum to {sum(vals):.10f}, not 100%")
    if not hard:
        rb = float(d["risk_budget"])
        exp = {a: float(d["core"].get(a, 0)) * rb for a in UNIVERSE}
        exp["BIL"] += 1.0 - rb
        gap = max(abs(exp[a] - float(d["adaptive"].get(a, 0))) for a in UNIVERSE)
        if gap > LOCK_WEIGHT_TOL:
            hard.append(f"adaptive != core x RB {rb:.4f} + BIL (max gap {gap:.2e})")
    soft: list[str] = []
    t = None if hard or not prev else target_turnover(d["adaptive"], prev.get("adaptive"))
    if t is not None and t > MAX_LOCK_TURNOVER:
        soft.append(f"turnover {t:.1%} vs {prev['signal_month']} above the {MAX_LOCK_TURNOVER:.0%} sanity limit")
    return hard, soft


def official_hold_reason(d: dict, ref, sm: str, live: bool, laa: pd.Series | None = None,
                         f2r: pd.Series | None = None) -> str | None:
    """Why this month may not be locked yet (None = complete and verified)."""
    if OFFICIAL_REQUIRES_F2R_PUBLISHED and d["sources"]["f2r"] != "F2R_PUBLISHED":
        return f"F2R official not published ({d['sources']['f2r']})"
    if CORE_DEFINITION == "v2_0" and OFFICIAL_REQUIRES_TFAA_PUBLISHED and \
            d["sources"].get("tfaa") != "TFAA_PUBLISHED":
        return f"TFAA official not published ({d['sources'].get('tfaa')})"
    if not live:
        return None
    if _author_core_conflict(ref, sm):
        return "author's Core rows for this month disagree"
    acore = _author_core(ref, sm)
    if acore is None:
        return "author's Core for this month not published" if OFFICIAL_REQUIRES_AUTHOR_CORE else None
    diff = core_vs_author(series_from(d["core"]), acore, laa, f2r)
    if diff > 1e-6:
        if author_is_v3(ref):
            return (f"Core differs from the author's published Core ({AUTHOR_V3_IDENTITY}, V3 bridge) "
                    f"by {diff:.4f}" if math.isfinite(diff) else
                    f"Core differs from the author's published Core ({AUTHOR_V3_IDENTITY}): "
                    f"not reconcilable through the V3 bridge")
        return f"Core differs from the author's published Core by {diff:.4f}"
    return None


def halt_report(lock: list[dict], events: list[dict], now_utc: datetime) -> dict:
    """What happened just before / around an operator halt, so the owner can see whether a run that
    started before PDS_HALT was set still locked something (variables are read once per run)."""
    try:
        prev = json.loads(STATUS_JSON.read_text(encoding="utf-8")) if STATUS_JSON.exists() else {}
    except ValueError:
        prev = {}
    recent = [r for r in prev.get("recent") or [] if isinstance(r, dict)]
    since = now_utc - timedelta(hours=72)
    locks = [{"signal_month": d["signal_month"], "locked_at_utc": d.get("locked_at_utc"), "origin": d.get("origin")}
             for d in lock if d.get("locked_at_utc") and datetime.fromisoformat(d["locked_at_utc"]) >= since]
    last_lock = next((e for e in reversed(events) if e.get("event") == "LOCKED"), None)
    return {"previous_run": recent[-1] if recent else None, "locks_last_72h": locks, "last_lock_event": last_lock}


def run_engine(backfill_from: str, now_utc: datetime, mode: str | None = None) -> tuple[dict, dict]:
    """Compute everything in memory.  Returns (payload, files) where files maps a path to the
    object to write; main() writes them only after this function has returned without error."""
    mode = mode or ADAPTIVE_MODE
    if mode not in ADAPTIVE_MODES:
        raise RuntimeError(f"unknown ADAPTIVE_MODE {mode!r}")
    daily = fetch_prices()                                  # integrity-checked, retried, fail closed
    unrate, unrate_src = fetch_unrate()
    print(f"[data] prices {daily.index[0].date()}..{daily.index[-1].date()}, UNRATE via {unrate_src} "
          f"(last {unrate.dropna().index.max()})")
    if CORE_DEFINITION not in CORE_DEFINITIONS:
        raise RuntimeError(f"unknown CORE_DEFINITION {CORE_DEFINITION!r}")
    f2r_state = fetch_f2r_state()
    f2r = f2r_book(f2r_state)
    tfaa_state = fetch_tfaa_state() if CORE_DEFINITION == "v2_0" else None
    tfaa, tfaa_bad = tfaa_book(tfaa_state)
    ref = fetch_reference_workbook()
    ref_adapt = reference_adaptive(ref)
    m = month_end_frame(daily)
    last_off, prev_p = split_clock(daily, now_utc)
    parity = validate_definition(m, unrate, f2r, tfaa, ref, backfill_from, last_off)

    lock_before = load_lock()
    lock = {d["signal_month"]: d for d in lock_before}
    oev_before = load_events()
    oev = json.loads(json.dumps(oev_before))
    flags: list[str] = [] if unrate_src != "CACHE" else ["UNRATE_FROM_CACHE"]
    if f2r_state is None:
        flags.append("F2R_UNAVAILABLE")
    if CORE_DEFINITION == "v2_0" and tfaa_state is None:
        flags.append("TFAA_UNAVAILABLE")
    if tfaa_bad:
        flags.append(f"TFAA_REJECTED_ENTRIES: {', '.join(tfaa_bad[:6])}")
    earliest = lock_before[0]["signal_month"] if lock_before else None
    latest = lock_before[-1]["signal_month"] if lock_before else None
    rel_before = load_releases()
    releases = json.loads(json.dumps(rel_before))
    release = MANUAL_RELEASE_MONTH or None
    rel = None                                          # this run's manual-release record
    if release:
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", release):
            raise RuntimeError(f"MANUAL_RELEASE_MONTH must be YYYY-MM, got {release!r}")
        parity_hist = validate_definition(m, unrate, f2r, tfaa, ref, backfill_from, last_off,
                                          through=latest or "0000-00")
        probs = release_input_problems(daily, now_utc, unrate_src, f2r_state, ref, lock_before,
                                       parity=parity_hist, tfaa_state=tfaa_state)
        if latest and release <= latest:
            probs.insert(0, f"not newer than the latest official {latest}")
        run_url = (f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/"
                   f"{os.environ['GITHUB_RUN_ID']}") if os.environ.get("GITHUB_RUN_ID") else None
        auth = load_release_auth() or {}
        rel = {"signal_month": release, "requested_at_utc": now_utc.isoformat(timespec="seconds"),
               "actor": os.environ.get("GITHUB_ACTOR") or "local", "run_url": run_url,
               "reason": MANUAL_RELEASE_REASON, "outcome": None, "problems": probs,
               "authorization": {"actor_permission": auth.get("actor_permission"), "ref": auth.get("ref"),
                                 "approval_type": approval_type(auth),
                                 "approvals": [{k: a.get(k) for k in ("user", "state", "comment", "at_utc")}
                                               for a in auth.get("approvals") or []],
                                 "environment": auth.get("environment")},
               "checks": {"price_integrity": "passed", "prices_last_close": str(daily.index[-1].date()),
                          "unrate_source": unrate_src, "f2r_endpoint": f2r_state is not None,
                          "author_workbook": bool(ref), "author_core_history": None,
                          "core_definition": CORE_DEFINITION}}
        if CORE_DEFINITION == "v2_0":
            rel["checks"]["tfaa_endpoint"] = tfaa_state is not None
        if ref:
            rel["checks"]["author_core_history"] = (f"{parity_hist.get('exact_matches')}/"
                                                    f"{parity_hist.get('months_checked')}")
        if probs:
            release = None
    months = [p for p in m.index if str(p) >= backfill_from and p <= last_off]
    live = None                                         # outcome of the newest live month
    gaps: list[str] = []
    if OPERATOR_HALT:
        months = []                                     # nothing is locked while the operator halt is on
        live = ("OPERATOR_HALT", str(last_off))
        flags.append("OPERATOR_HALT: PDS_HALT is set; no new lock, no file under docs/data except run_status.json")
        _event(oev, str(last_off), "OPERATOR_HALT", now_utc, "PDS_HALT set; no new locks")
    for p in months:
        sm = str(p)
        if sm in lock:
            continue                                    # official decisions are immutable
        final_check, hard_deadline = lock_deadlines(sm)
        if latest is None:                              # bootstrap: reconstruct the history
            kind = "LIVE" if (p == last_off and now_utc <= hard_deadline) else "BACKFILL"
        elif sm < earliest:
            kind = "BACKFILL"                           # extending the history backwards
        elif sm < latest:
            gaps.append(sm)                             # blocked and never released: stays unlocked
            continue
        else:
            kind = "LIVE"
        i = m.index.get_loc(p)
        asof = daily.index[daily.index.to_period("M") == p][-1]
        try:
            d = decide("OFFICIAL", m, i, daily, unrate, f2r, ref_adapt, asof, kind=kind, mode=mode,
                       tfaa=tfaa).to_json()
        except RuntimeError as e:
            if kind == "LIVE":
                raise                                   # live month must succeed (fail closed)
            print(f"[skip] backfill {sm}: {e}")
            continue
        bridge_laa = sleeve_laa(m, i, unrate)[0]
        bridge_f2r = f2r_weights(f2r, m, i)[0]
        hold = official_hold_reason(d, ref, sm, live=(kind == "LIVE"), laa=bridge_laa, f2r=bridge_f2r)
        if hold and hold.startswith("Core differs"):
            _event(oev, sm, "CORE_MISMATCH", now_utc, hold)
        sanity_soft: list[str] = []
        if kind == "LIVE":                              # pre-lock sanity (history is never re-judged)
            hard, sanity_soft = lock_sanity(d, lock.get(latest) if latest else None)
            if hard:                                    # appended: the original cause stays visible
                hold = "; ".join(filter(None, [hold, "pre-lock sanity: " + "; ".join(hard)]))
            if not hold and sanity_soft and release != sm:
                hold = "pre-lock sanity: " + "; ".join(sanity_soft)
                _event(oev, sm, "SANITY_HOLD", now_utc, hold)
        if rel is not None and rel["signal_month"] == sm:
            acore = _author_core(ref, sm)
            rel["checks"].update({"f2r_source": d["sources"]["f2r"], "tfaa_source": d["sources"].get("tfaa"),
                                  "author_core_published": acore is not None,
                                  "author_core_max_abs_diff": None if acore is None else
                                  _finite_or_none(core_vs_author(series_from(d["core"]), acore,
                                                                 bridge_laa, bridge_f2r))})
        if kind == "BACKFILL":
            if hold:
                flags.append(f"BACKFILL_SKIPPED {sm}: {hold}")
                continue
        else:
            released = release == sm
            if hold and released:
                rel["problems"].append(hold)
                released = False
            if hold and now_utc < final_check:
                d["status"] = "PENDING"
                live = ("WAIT", d, hold, final_check)
                flags.append(f"OFFICIAL_PENDING {sm}: {hold}; previous official stays in force "
                             f"(final check {final_check:%Y-%m-%d %H:%M} UTC)")
                _event(oev, sm, "PENDING", now_utc, hold)
                continue
            if hold or (now_utc > hard_deadline and not released):
                why = hold or "official data complete only after the lock deadline"
                d["status"] = "BLOCKED"
                live = ("HALTED", d, why, final_check)
                flags.append(f"REBALANCE_HALTED {sm}: {why}. Keep current holdings; no automatic lock after "
                             f"day {LOCK_DEADLINE_DAY}. Manual release (workflow input release_month={sm}) "
                             f"locks it only once official F2R (and TFAA, v2.0) and the author's Core are complete and match.")
                _event(oev, sm, "BLOCKED", now_utc, why)
                continue
        d["locked_at_utc"] = now_utc.isoformat(timespec="seconds")
        if kind == "BACKFILL":
            d["origin"] = "BACKFILL_RECOMPUTED"
        elif release == sm:
            d["origin"] = "MANUAL_RELEASE"
            d["manual_release"] = {k: rel[k] for k in ("requested_at_utc", "actor", "run_url", "reason")}
            d["manual_release"]["approved_by"] = [a["user"] for a in rel["authorization"]["approvals"]
                                                  if a.get("state") == "approved"]
            d["manual_release"]["approval_type"] = rel["authorization"]["approval_type"]
            rel["outcome"] = "LOCKED"
            if sanity_soft:                             # what this reviewed release accepted
                rel["checks"]["sanity_override"] = sanity_soft
                d["manual_release"]["sanity_override"] = sanity_soft
            rel["locked"] = {"state": d["state"], "risk_budget": d["risk_budget"],
                             "adaptive_source": d["sources"]["adaptive"]}
            kind_ko = {"independent": "독립 승인", "self-confirmation": "본인 재확인(1인 승인)"}.get(
                rel["authorization"]["approval_type"], "?")
            _event(oev, sm, "MANUAL_RELEASE", now_utc,
                   f"by {rel['actor']}, {kind_ko} {d['manual_release']['approved_by']}: {rel['reason']}; "
                   f"official F2R{'/TFAA' if CORE_DEFINITION == 'v2_0' else ''} and author Core verified"
                   + (f"; sanity hold accepted: {'; '.join(sanity_soft)}" if sanity_soft else ""), once=False)
        else:
            d["origin"] = "LIVE"
        if kind == "LIVE":
            live = ("FOLLOW_OFFICIAL", d, None, final_check)
            _event(oev, sm, "LOCKED", now_utc, f"{d['origin']} {d['state']} RB {d['risk_budget']:.4f} "
                   f"({d['sources']['adaptive']})")
        lock[sm] = d
        print(f"[lock] {sm}: state={d['state']} rb={d['risk_budget']:.4f} adaptive={d['sources']['adaptive']} "
              f"f2r={d['sources']['f2r']} origin={d['origin']}")
    if rel is not None:
        if rel["outcome"] is None:
            if not rel["problems"]:
                rel["problems"].append("signal month not complete yet, or not a month awaiting its lock")
            rel["outcome"] = "REJECTED"
            why = "; ".join(rel["problems"])
            flags.append(f"MANUAL_RELEASE_REJECTED {rel['signal_month']}: {why}")
            _event(oev, rel["signal_month"], "MANUAL_RELEASE_REJECTED", now_utc,
                   f"by {rel['actor']}: {why}", once=False)
        releases.append(rel)
    history = [lock[k] for k in sorted(lock)]
    if not history:
        raise RuntimeError("no official decision available")
    n_new = assert_lock_append_only(lock_before, history)
    if oev[:len(oev_before)] != oev_before:
        raise RuntimeError("official_events.json is append-only")
    if releases[:len(rel_before)] != rel_before:
        raise RuntimeError("manual_releases.json is append-only")

    preview = None
    if live is not None and live[0] in ("WAIT", "HALTED"):
        preview = live[1]                               # the month awaiting/blocked: 'do not execute'
    elif prev_p is not None and prev_p in m.index:
        i = m.index.get_loc(prev_p)
        try:
            preview = decide("PREVIEW", m, i, daily, unrate, f2r, ref_adapt, daily.index[-1],
                             kind="PREVIEW", mode=mode, tfaa=tfaa).to_json()
        except RuntimeError as e:
            flags.append(f"PREVIEW_UNAVAILABLE: {e}")
    # Input notes of one block (which estimate it rests on).  They stay in `flags` as before and are
    # also scoped, so the dashboard shows a preview's notes on the Preview tab only.
    scoped = {"official": [], "preview": [], "run": []}
    block_flags = set()
    for scope, d in [("official", history[-1])] + ([("preview", preview)] if preview else []):
        codes = []
        if d["sources"]["f2r"] != "F2R_PUBLISHED":
            codes.append(d["sources"]["f2r"])
        if d["sources"].get("tfaa") not in (None, "TFAA_PUBLISHED"):
            codes.append(d["sources"]["tfaa"])
        if d["sources"]["adaptive"].startswith("PROXY"):
            codes.append("ADAPTIVE_PROXY")
        if d["sources"]["unrate_carried"]:
            codes.append("UNRATE_CARRIED")
        for c in codes:
            flags.append(f"{d['signal_month']}: {c}")
            block_flags.add(f"{d['signal_month']}: {c}")
            scoped[scope].append(c)

    ledger, events = update_ref_ledger(load_ref_ledger(), ref, now_utc)
    flags += [e for e in events if not e.startswith("REFERENCE_NEW")]
    off = history[-1]
    rv = reference_view(ledger, off["signal_month"])
    if rv and not off["sources"]["adaptive"].startswith("REFERENCE") and \
            (rv["state"] != off["state"] or abs(rv["risk_budget"] - off["risk_budget"]) > 1e-9):
        flags.append(f"{off['signal_month']}: AUTHOR_REFERENCE {rv['state']} RB {rv['risk_budget']:.2f} "
                     f"(published after lock, not applied)")
    reference = {
        "note": "Author-published Adaptive values for reference only. They are applied to a month only if "
                "already published when that month was locked (see official.sources.adaptive).",
        "official": rv,
        "applied_to_official": off["sources"]["adaptive"].startswith("REFERENCE"),
        "preview": reference_view(ledger, preview["signal_month"], preview=True)
        if preview and preview["status"] == "PREVIEW" else None,
        "pending": reference_view(ledger, preview["signal_month"])
        if preview and preview["status"] in ("PENDING", "BLOCKED") else None,
        "ledger_rows": len(ledger.get("rows", {})), "last_fetch_ok": ledger.get("last_fetch_ok"),
        "events": events,
    }
    validation = dict(parity)
    lv = validate_against_reference(history, ref, f2r)   # information: locks are never recomputed
    validation["locked_vs_author"] = {k: lv.get(k) for k in ("months_checked", "exact_matches", "max_abs_diff")}
    validation["faa_variant"] = FAA_VARIANT
    validation["faa_variant_match"] = diagnose_faa_variants(m, unrate, f2r, ref, backfill_from, last_off,
                                                            tfaa=tfaa)
    validation["new_official_locks"] = n_new
    validation["v3_shadow"] = v3_shadow(m, unrate, f2r, tfaa, ref, backfill_from, last_off,
                                        fetch_v3_extra_prices())   # information only
    scoped["run"] = [f for f in flags if f not in block_flags]   # run-level: apply to both tabs
    payload = build_payload(history, preview, validation, "engine", str(daily.index[-1].date()), flags,
                            reference=reference)
    payload["flags_scoped"] = scoped
    payload["config"]["adaptive_mode"] = mode
    payload["action"] = rebalance_action(live, history[-1])
    payload["unlocked_gaps"] = gaps
    payload["official_events"] = oev[-12:]
    payload["notify"] = oev[len(oev_before):]           # state changes of this run -> Telegram
    payload["manual_release"] = rel
    payload["config"]["operator_halt"] = OPERATOR_HALT
    if OPERATOR_HALT:                                   # strictly read-only: nothing under docs/data changes
        payload["halt_report"] = halt_report(lock_before, oev_before, now_utc)
        return payload, {}
    if mode in LOCKING_MODES:
        files = {LOCK_JSON: history, REF_LEDGER_JSON: ledger, EVENTS_JSON: oev, RELEASES_JSON: releases,
                 LATEST_JSON: payload}
    else:                                               # diagnostic: never touch operational files
        files = {DIAG_DIR / f"portfolio_{mode}.json": payload}
    return payload, files


def write_run_result(payload: dict, files: dict, now_utc: datetime) -> None:
    """This run's outcome for the workflow (status file, Telegram); lives outside docs/data."""
    o = payload.get("official") or {}
    save_json(RUN_RESULT_PATH, {
        "generated_at_utc": now_utc.isoformat(timespec="seconds"), "mode": payload.get("mode"),
        "adaptive_mode": (payload.get("config") or {}).get("adaptive_mode"),
        "operator_halt": bool((payload.get("config") or {}).get("operator_halt")),
        "action": payload.get("action"), "notify": payload.get("notify") or [],
        "flags": [f for f in payload.get("flags") or [] if f == "TFAA_UNAVAILABLE"],
        "tfaa_checked": payload.get("mode") == "engine" and (payload.get("config") or {}).get("core_definition") == "v2_0",
        "new_locks": (payload.get("validation") or {}).get("new_official_locks"),
        "files_written": sorted(Path(p).name for p in files),
        "official": {k: o.get(k) for k in ("signal_month", "holding_month", "state", "risk_budget")},
        "halt_report": payload.get("halt_report"), "manual_release": payload.get("manual_release")})


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["engine", "reference"], default="engine")
    ap.add_argument("--backfill-from", default="2017-03")
    ap.add_argument("--reference-file", help="local copy of the reference workbook (offline)")
    args = ap.parse_args(argv)
    now = datetime.now(timezone.utc)
    if args.mode == "reference":
        ref = (pd.read_excel(args.reference_file, sheet_name=None) if args.reference_file
               else fetch_reference_workbook())
        payload = run_reference(ref)
        files = {DIAG_DIR / "portfolio_reference_mirror.json": payload}   # mirror is never operational
    else:
        payload, files = run_engine(args.backfill_from, now)
    for path, obj in files.items():                     # only reached if every check passed
        save_json(path, obj)
    write_run_result(payload, files, now)
    o = payload["official"]
    print(f"OK {payload['mode']} ({payload['config']['adaptive_mode']}): official {o['signal_month']}->"
          f"{o['holding_month']} {o['state']} RB={o['risk_budget']:.2%}; wrote {[p.name for p in files]}; "
          f"flags={payload['flags']}")
    if payload.get("action"):
        print(f"ACTION {payload['action']['code']} {payload['action']['month']}: {payload['action']['message']}")
    v = payload["validation"]
    if v.get("months_checked"):
        print(f"validation: {v['exact_matches']}/{v['months_checked']} months exact, max diff "
              f"{'n/a' if v.get('max_abs_diff') is None else format(v['max_abs_diff'], '.2e')}")


if __name__ == "__main__":
    sys.exit(main())
