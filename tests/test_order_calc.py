"""주문표 계산기(docs/order_calc.js, D-P2) — 계좌별 주문 규칙(handbook ② 5.1절)대로 수량을 내는지 본다.

계산은 브라우저 JS라서 node로 실행한다(test_reference_only.test_dashboard_flag_view_per_tab과 같은 방식).
CI(ubuntu-latest)에는 node가 있다. node가 없는 로컬에서만 skip된다.
"""
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CALC = ROOT / "docs" / "order_calc.js"
LATEST = ROOT / "docs" / "data" / "portfolio_latest.json"


def _node():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node unavailable")
    return node


def run(expr, **data):
    """Evaluate `expr` (JS) with C = OrderCalc and the given data bound as JS constants; return its JSON value."""
    script = "const C = require(" + json.dumps(str(CALC)) + ");\n"
    for k, v in data.items():
        script += f"const {k} = " + json.dumps(v, ensure_ascii=False) + ";\n"
    script += "console.log(JSON.stringify((() => { " + expr + " })()));"
    r = subprocess.run([_node(), "-e", script], capture_output=True, text=True, check=True, encoding="utf-8")
    return json.loads(r.stdout)


def plan(inp):
    return run("return C.plan(I);", I=inp)


def orders(p, step):
    return [(o["code"], o.get("qty"), o.get("ratio")) for o in p["steps"][step]["orders"]]


def row(p, code):
    return next(r for r in p["rows"] if r["code"] == code)


# ── 공통: 입력 검사(fail-safe) ──────────────────────────────────────────────
def test_bad_weight_sum_blocks_the_plan():
    p = plan({"account": "us", "cash": 0, "targets": [{"code": "SPY", "weight": 0.6}, {"code": "BIL", "weight": 0.3}],
              "holdings": [{"code": "SPY", "qty": 1, "price": 500}, {"code": "BIL", "qty": 0, "price": 91}]})
    assert not p["ok"] and p["steps"] == []
    assert any("100%가 아닙니다" in e for e in p["errors"])


@pytest.mark.parametrize("h, msg", [
    ({"code": "SPY", "qty": 3}, "가격을 넣어"),                       # price missing for a held/target row
    ({"code": "SPY", "qty": 2.5, "price": 500}, "정수"),               # fractional quantity
    ({"code": "SPY", "qty": -1, "price": 500}, "정수"),
])
def test_missing_or_bad_inputs_block_the_plan(h, msg):
    p = plan({"account": "us", "cash": 100, "targets": [{"code": "SPY", "weight": 0.5}, {"code": "BIL", "weight": 0.5}],
              "holdings": [h, {"code": "BIL", "qty": 0, "price": 91}]})
    assert not p["ok"] and p["steps"] == []
    assert any(msg in e for e in p["errors"])


def test_irp_extra_holding_needs_a_class():
    p = plan({"account": "samsung", "cash": 0,
              "targets": [{"code": "329750", "weight": 1, "cls": "SAFE"}],
              "holdings": [{"code": "329750", "qty": 1, "price": 10000}, {"code": "999999", "qty": 1, "price": 10000}]})
    assert not p["ok"] and any("위험/안전" in e for e in p["errors"])


# ── 한국투자증권 미국 직투 ──────────────────────────────────────────────────
def test_us_sells_first_then_buys_then_bil_with_fee_buffer():
    p = plan({"account": "us", "cash": 100,
              "targets": [{"code": "SPY", "weight": 0.4}, {"code": "IEF", "weight": 0.2}, {"code": "BIL", "weight": 0.4}],
              "holdings": [{"code": "SPY", "qty": 10, "price": 500}, {"code": "QQQ", "qty": 5, "price": 400},
                           {"code": "IEF", "qty": 0, "price": 95}, {"code": "BIL", "qty": 0, "price": 91.5}]})
    assert p["ok"], p["errors"]
    total = 10 * 500 + 5 * 400 + 100
    assert p["total"] == total
    # SPY keep = floor(0.4*7100/500) = 5 → sell 5; QQQ is no longer a target → sell all
    assert orders(p, 0) == [("SPY", 5, None), ("QQQ", 5, None)]          # larger amount first
    assert orders(p, 1) == [("IEF", 14, None)]                          # floor(1420/95)
    left = 100 + 5 * 500 + 5 * 400 - 14 * 95
    assert orders(p, 2) == [("BIL", int((left - 30) // 91.5), None)]   # leftover − $30 → BIL
    assert 30 - 1e-9 <= p["cashLeft"] < 30 + 91.5
    assert [s["title"][0] for s in p["steps"]] == ["①", "②", "③"]


def test_sell_keeps_floor_of_target_shares():
    """매도 수량 = 보유 − 남길 수량, 남길 수량 = 내림(목표금액 ÷ 가격) (2026-12 농협 입력 실수 대응)."""
    p = plan({"account": "us", "cash": 0,
              "targets": [{"code": "SPY", "weight": 0.37}, {"code": "BIL", "weight": 0.63}],
              "holdings": [{"code": "SPY", "qty": 20, "price": 100}, {"code": "BIL", "qty": 0, "price": 90}]})
    r = row(p, "SPY")
    assert r["keep"] == 7 and r["sell"] == 13 and r["keep"] + r["sell"] == r["qty"]   # 0.37*2000/100 = 7.4 → 7


def test_skip_band_leaves_small_differences_but_not_dropped_tickers():
    inp = {"account": "us", "cash": 0, "skipBand": 0.01,
           "targets": [{"code": "SPY", "weight": 0.505}, {"code": "BIL", "weight": 0.495}],
           "holdings": [{"code": "SPY", "qty": 50, "price": 100}, {"code": "BIL", "qty": 50, "price": 99},
                        {"code": "EEM", "qty": 1, "price": 1}]}
    p = plan(inp)
    assert row(p, "SPY")["skipped"] and row(p, "SPY")["sell"] == 0 and row(p, "SPY")["buy"] == 0
    assert row(p, "EEM")["sell"] == 1                                    # weight 0 → always sold
    inp["skipBand"] = 0
    assert not row(plan(inp), "SPY")["skipped"]


# ── 삼성증권 IRP ────────────────────────────────────────────────────────────
SAMSUNG_T = [{"code": "329750", "weight": 0.40, "cls": "SAFE"}, {"code": "0091C0", "weight": 0.10, "cls": "SAFE"},
             {"code": "360750", "weight": 0.30, "cls": "RISK"}, {"code": "411060", "weight": 0.20, "cls": "RISK"}]


def test_samsung_order_is_risk_sell_safe_buy_risk_buy_then_329750():
    p = plan({"account": "samsung", "cash": 0, "targets": SAMSUNG_T,
              "holdings": [{"code": "360750", "qty": 500, "price": 20000}, {"code": "069500", "qty": 100, "price": 30000, "cls": "RISK"},
                           {"code": "329750", "qty": 100, "price": 11000}, {"code": "0091C0", "qty": 0, "price": 10000},
                           {"code": "411060", "qty": 0, "price": 25000}]})
    assert p["ok"], p["errors"]
    titles = [s["title"] for s in p["steps"]]
    assert titles[0].startswith("① 위험자산 매도") and titles[-1].startswith("④ 남은 돈 329750")
    assert {o[0] for o in orders(p, 0)} == {"360750", "069500"}
    i_safe = next(i for i, t in enumerate(titles) if t.startswith("② 안전자산 매수"))
    i_risk = next(i for i, t in enumerate(titles) if t.startswith("③ 위험자산 매수"))
    assert [o[0] for o in orders(p, i_safe)] == ["0091C0"]
    assert [o[0] for o in orders(p, i_risk)] == ["411060"]
    assert [o[0] for o in orders(p, len(titles) - 1)] == ["329750"]
    assert max(p["riskPath"][1:]) <= 0.70
    assert p["cashLeft"] >= 0 and p["cashLeft"] < 11000                 # leftover smaller than one 329750 share


def test_samsung_blocks_a_plan_that_breaks_the_70pct_limit():
    t = [{"code": "329750", "weight": 0.2, "cls": "SAFE"}, {"code": "360750", "weight": 0.8, "cls": "RISK"}]
    p = plan({"account": "samsung", "cash": 1_000_000, "targets": t,
              "holdings": [{"code": "329750", "qty": 0, "price": 11000}, {"code": "360750", "qty": 0, "price": 20000}]})
    assert not p["ok"] and any("70%" in e for e in p["errors"])


# ── 농협은행 IRP: 교체매수 ──────────────────────────────────────────────────
NH_T = [{"code": "329750", "weight": 0.5, "cls": "SAFE"}, {"code": "360750", "weight": 0.3, "cls": "RISK"},
        {"code": "411060", "weight": 0.2, "cls": "RISK"}]


def test_nh_single_swap_ratios_sum_to_100_and_cash_is_not_sold():
    p = plan({"account": "nh", "cash": 0, "targets": NH_T,
              "holdings": [{"code": "360750", "qty": 600, "price": 20000}, {"code": "069500", "qty": 50, "price": 30000, "cls": "RISK"},
                           {"code": "329750", "qty": 300, "price": 11000}, {"code": "411060", "qty": 10, "price": 25000}]})
    assert p["ok"], p["errors"]
    sw = p["nh"]["swap"]
    assert not p["nh"]["staged"]
    assert {o["code"] for o in sw["sells"]} == {"360750", "069500"}
    assert sum(o["ratio"] for o in sw["buys"]) == 100
    assert all(isinstance(o["ratio"], int) for o in sw["buys"])
    assert sw["proceeds"] == sum(o["qty"] * o["price"] for o in sw["sells"])
    assert {o["code"] for o in sw["buys"]} == {"329750", "411060"}
    assert all(o["amount"] >= o["min130"] for o in sw["buys"])
    assert max(p["riskPath"][1:]) <= 0.70


def test_nh_buy_below_130pct_of_prev_close_is_merged_into_the_largest():
    t = [{"code": "329750", "weight": 0.6, "cls": "SAFE"}, {"code": "360750", "weight": 0.395, "cls": "RISK"},
         {"code": "411060", "weight": 0.005, "cls": "RISK"}]
    p = plan({"account": "nh", "cash": 0, "targets": t,
              "holdings": [{"code": "360750", "qty": 100, "price": 20000}, {"code": "329750", "qty": 0, "price": 11000},
                           {"code": "411060", "qty": 0, "price": 25000, "prevClose": 25000}]})
    assert p["ok"], p["errors"]
    sw = p["nh"]["swap"]
    assert sw["dropped"] == ["411060"]                                   # 0.5% of 2,000,000 = 10,000 < 1.3×25,000
    assert [(o["code"], o["ratio"]) for o in sw["buys"]] == [("329750", 100)]
    assert any("130%" in w for w in p["warnings"])


def test_nh_more_than_five_splits_into_risk_sell_to_safe_buy_first():
    t = [{"code": "329750", "weight": 0.40, "cls": "SAFE"}, {"code": "0091C0", "weight": 0.20, "cls": "SAFE"},
         {"code": "360750", "weight": 0.10, "cls": "RISK"}, {"code": "411060", "weight": 0.10, "cls": "RISK"},
         {"code": "379810", "weight": 0.10, "cls": "RISK"}, {"code": "352560", "weight": 0.10, "cls": "RISK"}]
    held = [{"code": c, "qty": 10, "price": 10000, "cls": "RISK"} for c in ("A1", "A2", "A3", "A4", "A5", "A6")]
    held += [{"code": c, "qty": 0, "price": 10000} for c in ("329750", "0091C0", "360750", "411060", "379810", "352560")]
    p = plan({"account": "nh", "cash": 0, "targets": t, "holdings": held})
    assert p["ok"], p["errors"]
    assert p["nh"]["staged"] and "다시 넣고" in p["nh"]["stageNote"]
    sw = p["nh"]["swap"]
    assert len(sw["sells"]) == 5 and all(o["cls"] == "RISK" for o in sw["sells"])
    assert {o["code"] for o in sw["buys"]} == {"329750", "0091C0"} and all(o["cls"] == "SAFE" for o in sw["buys"])
    # proceeds 500,000 > safe shortfall 360,000: 0091C0 gets exactly its shortfall, the excess parks in 329750
    assert [(o["code"], o["ratio"]) for o in sw["buys"]] == [("329750", 76), ("0091C0", 24)]


def test_nh_cash_is_split_separately_by_target_weight():
    p = plan({"account": "nh", "cash": 1_000_000, "targets": NH_T,
              "holdings": [{"code": "329750", "qty": 0, "price": 11000}, {"code": "360750", "qty": 0, "price": 20000},
                           {"code": "411060", "qty": 0, "price": 25000}]})
    assert p["ok"], p["errors"]
    assert p["nh"]["swap"]["sells"] == []
    cb = p["nh"]["cashBuy"]
    assert [(o["code"], o["ratio"]) for o in cb["buys"]] == [("329750", 50), ("360750", 30), ("411060", 20)]


# ── 공통 성질: 실제 공식 목표 + 무작위 보유 ─────────────────────────────────
def _latest():
    return json.loads(LATEST.read_text(encoding="utf-8"))


@pytest.mark.parametrize("acct", ["us", "samsung", "nh"])
def test_random_holdings_reach_the_official_target(acct):
    D = _latest()
    targets = run("return C.targetsFrom(D, A);", D=D, A=acct)
    assert targets and abs(sum(t["weight"] for t in targets) - 1) < 1e-6
    rng = random.Random(20261219)
    ok = 0
    for _ in range(25):
        usd = acct == "us"
        holdings = [{"code": t["code"], "qty": rng.choice([0, 0, rng.randint(1, 400)]),
                     "price": round(rng.uniform(20, 600), 2) if usd else rng.randint(5000, 60000)} for t in targets]
        cash = round(rng.uniform(0, 5000), 2) if usd else rng.choice([0, rng.randint(0, 3_000_000)])
        if not any(h["qty"] for h in holdings) and cash == 0:
            continue
        p = plan({"account": acct, "cash": cash, "targets": targets, "holdings": holdings})
        assert p["ok"], p["errors"]
        ok += 1
        total = p["total"]
        for r in p["rows"]:
            assert r["sell"] >= 0 and r["buy"] >= 0 and r["sell"] <= r["qty"]
            assert not (r["sell"] and r["buy"])                          # never both sides for one ticker
        if acct == "nh":
            assert len(p["nh"]["swap"]["sells"]) <= 5 and len(p["nh"]["swap"]["buys"]) <= 5
            if p["nh"]["swap"]["buys"]:
                assert sum(o["ratio"] for o in p["nh"]["swap"]["buys"]) == 100
            continue
        sink = run("return C.SINK[A];", A=acct)
        assert p["cashLeft"] >= -0.005
        for r in p["rows"]:
            if r["code"] == sink or r["weight"] == 0:
                continue
            # every non-sink target lands within one share (plus a cent) of its target value
            assert abs(r["finalQty"] * r["price"] - r["targetValue"]) <= r["price"] + 0.01
    assert ok >= 15


# ── 화면 연결: 공식 목표만, 배너 상태에서는 만들지 않는다 ─────────────────
def test_gate_allows_only_a_valid_official_target():
    D = _latest()
    base = run("return C.gate(D, null);", D=D)
    assert base["ok"] == (D["action"]["code"] == "FOLLOW_OFFICIAL"
                          and D["validation"]["exact_matches"] == D["validation"]["months_checked"])
    cases = run("""
      const ok = JSON.parse(JSON.stringify(D)); ok.action = {code: "FOLLOW_OFFICIAL"};
      ok.official.status = "OFFICIAL"; ok.validation = {months_checked: 3, exact_matches: 3};
      const w = JSON.parse(JSON.stringify(ok)); w.action = {code: "WAIT"};
      const h = JSON.parse(JSON.stringify(ok)); h.action = {code: "HALTED"};
      const m = JSON.parse(JSON.stringify(ok)); m.validation = {months_checked: 3, exact_matches: 2};
      const n = JSON.parse(JSON.stringify(ok)); n.validation = {};
      return {ok: C.gate(ok, null).ok, wait: C.gate(w, null).ok, halted: C.gate(h, null).ok,
              mismatch: C.gate(m, null).ok, noval: C.gate(n, null).ok,
              operator: C.gate(ok, {operator_halt: true}).ok};
    """, D=D)
    assert cases == {"ok": True, "wait": False, "halted": False, "mismatch": False, "noval": False, "operator": False}


def test_targets_come_from_official_adaptive_only():
    D = _latest()
    got = run("""
      const X = JSON.parse(JSON.stringify(D));
      X.preview = {us: [{ticker: "ZZZ", adaptive: 1}]};          // preview must be ignored
      return {us: C.targetsFrom(X, "us"), nh: C.targetsFrom(X, "nh")};
    """, D=D)
    assert [t["code"] for t in got["us"]] == [r["ticker"] for r in D["official"]["us"]]
    assert [t["weight"] for t in got["us"]] == [r["adaptive"] for r in D["official"]["us"]]
    nh = D["official"]["irp_accounts"]["nh"]["adaptive"]["rows"]
    assert [(t["code"], t["weight"], t["cls"]) for t in got["nh"]] == [(r["code"], r["weight"], r["class"]) for r in nh]


def test_dashboard_loads_the_calculator_and_keeps_inputs_in_the_browser():
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert '<script src="order_calc.js"></script>' in html
    assert "OrderCalc.gate(D, S)" in html and "OrderCalc.targetsFrom(D, " in html
    calc = CALC.read_text(encoding="utf-8")
    for banned in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket"):
        assert banned not in calc                                        # the calculator never sends anything
    section = html.split("// <order-calc>")[1].split("// </order-calc>")[0]
    for banned in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket"):
        assert banned not in section


def test_plan_text_lists_hold_sell_keep_separately():
    p = plan({"account": "nh", "cash": 0, "targets": NH_T,
              "holdings": [{"code": "360750", "qty": 600, "price": 20000, "name": "TIGER 미국S&P500"},
                           {"code": "329750", "qty": 300, "price": 11000}, {"code": "411060", "qty": 10, "price": 25000}]})
    txt = run("return C.planText(P, {title: '농협은행 IRP'});", P=p)
    assert "종목 | 보유 | 매도 | 남김 | 매수(예상)" in txt
    assert "총 매도예정금액" in txt
    r = row(p, "360750")
    assert f"360750 TIGER 미국S&P500 | 600 | {r['sell']} | {600 - r['sell']} |" in txt
    bad = run("return C.planText(C.plan({account: 'us', targets: [], holdings: []}), {});")
    assert "주문하지 마세요" in bad


def test_int_percents_always_sum_to_100():
    rng = random.Random(7)
    for _ in range(50):
        parts = [rng.random() for _ in range(rng.randint(1, 5))]
        pct = run("return C.intPercents(P);", P=parts)
        assert sum(pct) == 100 and all(x >= 0 for x in pct)
