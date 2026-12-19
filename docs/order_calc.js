/* PDS-Lite 주문표 계산기 (D-P2, 2026-12-05 승인) — 계산 로직만 담는다.
 *
 * 하는 일: 공식 목표 비중(Adaptive)과 사람이 넣은 보유 수량·가격·현금으로 계좌별 매도·남김·매수 수량을 계산한다.
 * 하지 않는 일: 주문 전송, 서버 저장, 목표 비중 계산(목표는 docs/data/portfolio_latest.json의 공식값을 그대로 쓴다).
 *
 * 규칙의 출처: handbook ② 5.1절, Concept 5.2절(2026-12 첫 실계좌 전환에서 확정한 계좌별 주문 방법).
 *   - 수량 = 내림(목표금액 ÷ 가격). 매도는 "남길 수량 = 내림(목표금액 ÷ 가격)", 매도 수량 = 보유 − 남김.
 *   - 한국투자증권 미국 직투: ① 매도 전부 ② 매수(비중 큰 순) ③ 남은 돈으로 BIL(수수료 여유 $30).
 *   - 삼성증권 IRP: ① 위험자산 매도 ② 안전자산 매수 ③ 위험자산 매수 ④ 남은 돈 329750.
 *   - 농협은행 IRP: 교체매수. 매도 최대 5종(좌수) → 매수 최대 5종(비율 합 100%). 대기자금은 매도 목록에서 뺀다.
 *     매수 몫은 종목마다 전일 종가의 130% 이상. 5종을 넘으면 ① 위험자산 매도 → 안전자산 매수부터 하고,
 *     체결 뒤 보유를 다시 넣어 ②를 계산한다.
 *
 * 브라우저(window.OrderCalc)와 node(module.exports) 양쪽에서 쓴다. 테스트: tests/test_order_calc.py.
 */
(function (root) {
  "use strict";

  var SINK = { us: "BIL", samsung: "329750", nh: "329750" };
  var NH_MAX = 5;            // 농협 교체매수 한 건의 매도·매수 종목 수 한도
  var NH_MIN_RATIO = 1.3;    // 매수 몫 ≥ 전일 종가 × 130%
  var IRP_LIMIT = 0.70;      // 퇴직연금 위험자산 한도
  var EPS = 1e-9;

  function num(x) { return typeof x === "number" ? x : parseFloat(String(x == null ? "" : x).replace(/,/g, "")); }
  function isPos(x) { return isFinite(x) && x > 0; }
  function normCode(c) { return String(c == null ? "" : c).trim().toUpperCase(); }

  // 정수 퍼센트로 나누기(합 100). 최대 나머지 방식. 같은 나머지면 앞쪽(큰 몫) 우선.
  function intPercents(parts) {
    var tot = 0, i;
    for (i = 0; i < parts.length; i++) tot += parts[i];
    if (!(tot > 0)) return parts.map(function () { return 0; });
    var raw = parts.map(function (p) { return 100 * p / tot; });
    var base = raw.map(Math.floor);
    var left = 100 - base.reduce(function (a, b) { return a + b; }, 0);
    var order = raw.map(function (r, k) { return k; })
      .sort(function (a, b) { return (raw[b] - base[b]) - (raw[a] - base[a]) || parts[b] - parts[a] || a - b; });
    for (i = 0; i < left; i++) base[order[i % order.length]] += 1;
    return base;
  }

  // 보유·목표를 한 표로 합친다. 목표에 없는 보유 종목은 목표 0(전량 매도).
  function mergeRows(targets, holdings) {
    var rows = [], idx = {};
    targets.forEach(function (t) {
      t = { code: normCode(t.code), name: t.name, cls: t.cls, weight: t.weight };
      idx[t.code] = rows.length;
      rows.push({ code: t.code, name: t.name || t.code, cls: t.cls || null, weight: num(t.weight) || 0,
                  qty: 0, price: NaN, prevClose: NaN });
    });
    holdings.forEach(function (h) {
      if (!h || !normCode(h.code)) return;
      var code = normCode(h.code), k = idx[code];
      if (k != null && h.extra) { rows[k].dupExtra = true; return; }      // 추가 행에 목표 종목을 또 넣음 → 오류
      if (k == null) {
        idx[code] = k = rows.length;
        rows.push({ code: code, name: h.name || h.code, cls: h.cls || null, weight: 0,
                    qty: 0, price: NaN, prevClose: NaN, extra: true });
      }
      var r = rows[k];
      if (h.name && r.name === r.code) r.name = h.name;
      var q = num(h.qty);
      r.qty += isFinite(q) ? q : NaN;
      if (isFinite(num(h.price))) r.price = num(h.price);
      if (isFinite(num(h.prevClose))) r.prevClose = num(h.prevClose);
    });
    return rows;
  }

  function validate(input, rows, errors) {
    var wsum = 0;
    rows.forEach(function (r) {
      wsum += r.weight;
      if (!(r.weight >= 0)) errors.push(r.code + ": 목표 비중이 이상합니다");
      if (!isFinite(r.qty) || r.qty < 0 || Math.floor(r.qty) !== r.qty)
        errors.push(r.code + ": 보유 수량은 0 이상의 정수여야 합니다");
      if ((r.weight > 0 || r.qty > 0) && !isPos(r.price))
        errors.push(r.code + ": 가격을 넣어 주세요(주문 화면 현재가)");
      if (r.dupExtra) errors.push(r.code + ": 이미 목표 목록에 있는 종목입니다. 추가 행을 지우고 위쪽 행에 넣어 주세요");
      if (r.extra && input.account !== "us" && r.cls !== "RISK" && r.cls !== "SAFE")
        errors.push(r.code + ": 위험/안전 구분을 골라 주세요");
    });
    if (Math.abs(wsum - 1) > 1e-6) errors.push("목표 비중 합이 100%가 아닙니다(" + (100 * wsum).toFixed(4) + "%) — 계산하지 않습니다");
    var cash = num(input.cash || 0);
    if (!isFinite(cash) || cash < 0) errors.push("현금(주문가능금액)은 0 이상이어야 합니다");
  }

  // 목표 대비 매도·남김·매수(가매수) 수량. base = 비중의 기준 금액.
  function sizeRows(rows, base, band, sink) {
    rows.forEach(function (r) {
      r.curValue = r.qty * (isPos(r.price) ? r.price : 0);
      r.curWeight = base > 0 ? r.curValue / base : 0;
      r.targetValue = base * r.weight;
      r.sell = 0; r.buy = 0; r.keep = r.qty; r.skipped = false; r.need = 0;
      if (r.weight === 0) { r.sell = r.qty; r.keep = 0; return; }          // 목표에서 빠진 종목은 전량 매도
      if (band > 0 && Math.abs(r.curWeight - r.weight) < band - EPS && r.code !== sink) { r.skipped = true; return; }
      if (r.curValue > r.targetValue + EPS) {
        r.keep = Math.floor(r.targetValue / r.price + EPS);
        r.sell = r.qty - r.keep;
      } else {
        r.need = r.targetValue - r.curValue;
        r.buy = Math.floor(r.need / r.price + EPS);
      }
    });
  }

  function order(side, r, qty) {
    return { side: side, code: r.code, name: r.name, cls: r.cls, qty: qty, price: r.price, amount: qty * r.price };
  }

  function byAmountDesc(a, b) { return b.amount - a.amount || (a.code < b.code ? -1 : 1); }

  // ── 한국투자증권 미국 직투 · 삼성증권 IRP: 종목별 지정 수량 ─────────────────
  function planDirect(input, rows, out) {
    var acct = input.account, sink = SINK[acct];
    var cash = num(input.cash || 0);
    var buffer = acct === "us" ? (input.feeBuffer == null ? 30 : num(input.feeBuffer)) : (num(input.feeBuffer) || 0);
    var total = cash;
    rows.forEach(function (r) { total += r.qty * (isPos(r.price) ? r.price : 0); });
    out.total = total;
    if (!(total > 0)) { out.errors.push("평가액이 0입니다"); return; }
    sizeRows(rows, total, num(input.skipBand) || 0, sink);

    var sinkRow = null;
    rows.forEach(function (r) { if (r.code === sink) sinkRow = r; });

    var sells = [], buys = [];
    var left = cash;
    rows.forEach(function (r) {
      if (r.sell > 0) { sells.push(order("매도", r, r.sell)); left += r.sell * r.price; }
    });
    rows.forEach(function (r) {
      if (r === sinkRow) return;
      if (r.buy > 0) { buys.push(order("매수", r, r.buy)); left -= r.buy * r.price; }
    });
    var sinkBuy = null;
    if (sinkRow && sinkRow.weight > 0 && sinkRow.sell === 0) {
      // 남은 돈은 모두 BIL/329750으로(목표를 조금 넘을 수 있다: 반올림 잔돈·건너뛴 종목 몫)
      sinkRow.buy = Math.max(0, Math.floor((left - buffer) / sinkRow.price + EPS));
      if (sinkRow.buy > 0) { sinkBuy = order("매수", sinkRow, sinkRow.buy); left -= sinkRow.buy * sinkRow.price; }
    } else if (sinkRow) {
      sinkRow.buy = 0;
    }
    if (left < -0.005) out.errors.push("현금이 모자랍니다(가격·수량을 다시 확인해 주세요)");
    out.cashLeft = left;

    sells.sort(byAmountDesc); buys.sort(byAmountDesc);
    if (acct === "us") {
      out.steps.push({ title: "① 매도 전부", orders: sells });
      out.steps.push({ title: "② 주문가능금액(USD) 확인 → 매수(비중 큰 순)", orders: buys });
      out.steps.push({ title: "③ 남은 돈으로 BIL (수수료 여유 $" + buffer + ")", orders: sinkBuy ? [sinkBuy] : [] });
    } else {
      out.steps.push({ title: "① 위험자산 매도", orders: sells.filter(function (o) { return o.cls === "RISK"; }) });
      var safeSells = sells.filter(function (o) { return o.cls !== "RISK"; });
      if (safeSells.length) out.steps.push({ title: "①-2 안전자산 매도", orders: safeSells });
      out.steps.push({ title: "② 안전자산 매수", orders: buys.filter(function (o) { return o.cls === "SAFE"; }) });
      out.steps.push({ title: "③ 위험자산 매수", orders: buys.filter(function (o) { return o.cls !== "SAFE"; }) });
      out.steps.push({ title: "④ 남은 돈 329750", orders: sinkBuy ? [sinkBuy] : [] });
      // 순서대로 체결할 때 단계마다 위험자산 비중(현금 포함 평가액 기준, 가격 고정 가정)
      var risk = 0;
      rows.forEach(function (r) { if (r.cls === "RISK") risk += r.curValue; });
      var path = [risk / total];
      out.steps.forEach(function (s) {
        s.orders.forEach(function (o) { if (o.cls === "RISK") risk += (o.side === "매수" ? 1 : -1) * o.amount; });
        path.push(risk / total);
      });
      out.riskPath = path;
      var mx = Math.max.apply(null, path.slice(1));
      if (mx > IRP_LIMIT + EPS) out.errors.push("주문 중 위험자산 비중이 70%를 넘습니다(" + (100 * mx).toFixed(1) + "%) — 주문하지 마세요");
    }
    rows.forEach(function (r) { r.finalQty = r.qty - r.sell + r.buy; r.finalWeight = r.finalQty * (r.price || 0) / total; });
  }

  // ── 농협은행 IRP: 교체매수(좌수 매도 → 비율 매수) ──────────────────────────
  function ratioBuys(cands, pool, label, out) {
    // cands: [{row, need}] → 비율(정수 %, 합 100)과 금액. 130% 미달 종목은 빼고 가장 큰 몫으로 몰아준다.
    // 한 건에 5종까지만 넣을 수 있으므로, 넘으면 가장 작은 몫부터 가장 큰 몫에 합친다(접수하는 비율 합이 늘 100).
    var list = cands.filter(function (c) { return c.need > EPS; }).map(function (c) { return { row: c.row, need: c.need }; });
    var dropped = [];
    while (list.length > NH_MAX) {
      var lo = 0, hi = 0, q;
      for (q = 1; q < list.length; q++) { if (list[q].need < list[lo].need) lo = q; if (list[q].need > list[hi].need) hi = q; }
      list[hi].need += list[lo].need;
      dropped.push(list[lo].row.code);
      out.warnings.push(label + ": 5종 한도 때문에 " + list[lo].row.code + " 몫을 " + list[hi].row.code + "에 합쳤습니다");
      list.splice(lo, 1);
    }
    for (;;) {
      if (!list.length || !(pool > 0)) return { buys: [], dropped: dropped };
      var pct = intPercents(list.map(function (c) { return c.need; }));
      var bad = -1, k;
      for (k = 0; k < list.length; k++) {
        var r = list[k].row, ref = isPos(r.prevClose) ? r.prevClose : r.price;
        if (pool * pct[k] / 100 < NH_MIN_RATIO * ref - EPS) { if (bad < 0 || list[k].need < list[bad].need) bad = k; }
      }
      if (bad < 0) {
        return {
          dropped: dropped,
          buys: list.map(function (c, j) {
            var r = c.row, amt = pool * pct[j] / 100, ref = isPos(r.prevClose) ? r.prevClose : r.price;
            return { side: "매수", code: r.code, name: r.name, cls: r.cls, ratio: pct[j], amount: amt,
                     price: r.price, estQty: Math.floor(amt / r.price + EPS), min130: NH_MIN_RATIO * ref,
                     refIsPrevClose: isPos(r.prevClose) };
          })
        };
      }
      if (list.length === 1) {
        dropped.push(list[0].row.code);
        out.warnings.push(label + ": " + list[0].row.code + " 매수 몫이 전일 종가의 130%에 못 미쳐 매수할 수 없습니다");
        return { buys: [], dropped: dropped };
      }
      // 가장 큰 몫(목록 맨 앞이 아닐 수 있다)에 합친다
      var big = 0;
      for (k = 1; k < list.length; k++) if (list[k].need > list[big].need) big = k;
      if (big === bad) big = bad === 0 ? 1 : 0;
      list[big] = { row: list[big].row, need: list[big].need + list[bad].need };
      dropped.push(list[bad].row.code);
      out.warnings.push(label + ": " + list[bad].row.code + " 매수 몫이 전일 종가의 130%에 못 미쳐 " + list[big].row.code + "에 합쳤습니다");
      list.splice(bad, 1);
    }
  }

  function planNH(input, rows, out) {
    var cash = num(input.cash || 0);
    var sec = 0;
    rows.forEach(function (r) { sec += r.qty * (isPos(r.price) ? r.price : 0); });
    out.total = sec + cash;
    out.securities = sec;
    // 교체매수는 보유 ETF끼리만 한다(대기자금은 매도 목록에서 뺀다). 그래서 보유 ETF 평가액 기준으로 목표를 맞추고,
    // 대기자금은 같은 목표 비중으로 따로 나눈다. 둘을 합하면 계좌 전체가 목표 비중이 된다.
    if (sec > 0) sizeRows(rows, sec, num(input.skipBand) || 0, SINK.nh);
    else rows.forEach(function (r) { r.sell = 0; r.buy = 0; r.keep = r.qty; r.need = 0; r.curValue = 0; r.curWeight = 0; r.targetValue = 0; });

    var sells = rows.filter(function (r) { return r.sell > 0; }).map(function (r) { return order("매도", r, r.sell); });
    var buyRows = rows.filter(function (r) { return r.need > EPS && !r.skipped && r.weight > 0; });
    sells.sort(byAmountDesc);

    var staged = sells.length > NH_MAX || buyRows.length > NH_MAX;
    var swapSells = sells, swapBuyRows = buyRows, stageNote = null;
    if (staged) {
      var riskSells = sells.filter(function (o) { return o.cls === "RISK"; });
      if (riskSells.length) {
        swapSells = riskSells.slice(0, NH_MAX);
        swapBuyRows = buyRows.filter(function (r) { return r.cls === "SAFE"; });
        stageNote = "매도·매수가 5종을 넘어 교체를 2건으로 나눕니다. 지금은 ① 위험자산 매도 → 안전자산 매수만 접수하세요. " +
                    "① 매수가 체결된 뒤(다음 영업일) 보유 수량을 다시 넣고 계산하면 ②가 나옵니다.";
      } else {
        swapSells = sells.slice(0, NH_MAX);
        stageNote = "매도·매수가 5종을 넘습니다. 큰 순서로 5종씩 먼저 접수하고, 체결 뒤 보유를 다시 넣어 나머지를 계산하세요.";
      }
      swapBuyRows = swapBuyRows.slice().sort(function (a, b) { return b.need - a.need; }).slice(0, NH_MAX);
    }
    var proceeds = swapSells.reduce(function (a, o) { return a + o.amount; }, 0);
    var swapBuys = { buys: [], dropped: [] };
    if (swapSells.length) {
      var needs = swapBuyRows.map(function (r) { return { row: r, need: r.need }; });
      if (staged || !needs.length) {
        // ①에서 위험자산 매도대금이 안전자산 부족분보다 크면, 남는 몫은 329750에 잠시 둔다(②에서 329750만 팔면 되도록).
        var sumNeed = needs.reduce(function (a, c) { return a + c.need; }, 0), excess = proceeds - sumNeed;
        if (excess > EPS) {
          var sinkRowNH = null;
          rows.forEach(function (r) { if (r.code === SINK.nh && r.weight > 0) sinkRowNH = r; });
          if (sinkRowNH) {
            var hit = needs.filter(function (c) { return c.row === sinkRowNH; })[0];
            if (hit) hit.need += excess;
            else needs.push({ row: sinkRowNH, need: excess });      // 6종이 되면 ratioBuys가 작은 몫을 합친다
          }
        }
      }
      swapBuys = ratioBuys(needs, proceeds, "교체매수", out);
      if (!swapBuys.buys.length) out.errors.push("교체매수: 매수할 종목이 없습니다 — 매도만 접수하지 마세요");
    }
    out.nh = {
      staged: staged, stageNote: stageNote,
      swap: { sells: swapSells, proceeds: proceeds, buys: swapBuys.buys, dropped: swapBuys.dropped },
      cashBuy: null
    };
    if (cash > 0) {
      var tgt = rows.filter(function (r) { return r.weight > 0; }).map(function (r) { return { row: r, need: r.weight }; });
      var cb = ratioBuys(tgt, cash, "대기자금 매수", out);
      out.nh.cashBuy = { amount: cash, buys: cb.buys, dropped: cb.dropped };
    }

    out.steps.push({ title: staged ? "① 교체매수 1건째: 매도(좌수)" : "교체매수: 매도(좌수)", orders: swapSells, nhSell: true });
    out.steps.push({ title: "교체매수: 매수(비율, 매도예정금액 기준)", orders: swapBuys.buys });
    if (out.nh.cashBuy) out.steps.push({ title: "대기자금 매수(교체와 별도)", orders: out.nh.cashBuy.buys });

    // 예상 최종 보유(가격 고정 가정, 2건으로 나눈 경우 ①만 반영)
    var est = {};
    rows.forEach(function (r) { est[r.code] = r.qty; });
    swapSells.forEach(function (o) { est[o.code] -= o.qty; });
    swapBuys.buys.forEach(function (o) { est[o.code] += o.estQty; });
    if (out.nh.cashBuy) out.nh.cashBuy.buys.forEach(function (o) { est[o.code] += o.estQty; });
    var risk = 0;
    rows.forEach(function (r) {
      r.finalQty = est[r.code];
      r.finalWeight = out.total > 0 ? r.finalQty * (r.price || 0) / out.total : 0;
      if (r.cls === "RISK") risk += r.finalWeight;
    });
    out.riskPath = [rows.reduce(function (a, r) { return a + (r.cls === "RISK" ? r.curValue : 0); }, 0) / (out.total || 1), risk];
    if (risk > IRP_LIMIT + EPS) out.errors.push("주문 뒤 위험자산 비중이 70%를 넘습니다(" + (100 * risk).toFixed(1) + "%) — 주문하지 마세요");
  }

  function plan(input) {
    var out = { account: input.account, ok: false, errors: [], warnings: [], steps: [], rows: [], total: 0 };
    if (!SINK[input.account]) { out.errors.push("알 수 없는 계좌: " + input.account); return out; }
    var rows = mergeRows(input.targets || [], input.holdings || []);
    out.rows = rows;
    validate(input, rows, out.errors);
    if (out.errors.length) return out;
    if (input.account === "nh") planNH(input, rows, out); else planDirect(input, rows, out);
    if (input.account !== "us") {
      rows.forEach(function (r) {
        if (r.qty > 0 && isPos(r.prevClose) && Math.abs(r.prevClose / r.price - 1) > 0.15)
          out.warnings.push(r.code + ": 전일 종가와 현재가 차이가 15%를 넘습니다. 숫자를 다시 확인해 주세요");
      });
    }
    out.ok = out.errors.length === 0;
    return out;
  }

  // 비공개 문서에 붙여 넣을 주문표 텍스트(보유 / 매도 / 남김을 따로 적는다 — 2026-12 농협 입력 실수 대응)
  function planText(p, meta) {
    var L = [], krw = p.account !== "us";
    var money = function (x) { return krw ? Math.round(x).toLocaleString("ko-KR") + "원" : "$" + (Math.round(x * 100) / 100).toLocaleString("en-US"); };
    L.push("[PDS-Lite 주문표] " + (meta && meta.title || p.account) + (meta && meta.months ? " · " + meta.months : ""));
    if (!p.ok) { L.push("계산 오류 — 주문하지 마세요:"); p.errors.forEach(function (e) { L.push("- " + e); }); return L.join("\n"); }
    L.push("종목 | 보유 | 매도 | 남김 | 매수(예상)");
    p.rows.forEach(function (r) {
      if (!r.qty && !r.finalQty) return;
      L.push(r.code + " " + r.name + " | " + r.qty + " | " + r.sell + " | " + (r.qty - r.sell) + " | " + (r.finalQty - (r.qty - r.sell)));
    });
    if (p.nh && p.nh.stageNote) L.push("※ " + p.nh.stageNote);
    p.steps.forEach(function (s) {
      if (!s.orders.length) return;
      L.push(""); L.push(s.title);
      s.orders.forEach(function (o) {
        if (o.ratio != null) L.push("- " + o.code + " " + o.name + ": " + o.ratio + "% (약 " + money(o.amount) + ", 약 " + o.estQty + "주)");
        else L.push("- " + o.side + " " + o.code + " " + o.name + ": " + o.qty + "주 (약 " + money(o.amount) + ")");
      });
      if (s.nhSell) L.push("  → 화면의 총 매도예정금액이 약 " + money(p.nh.swap.proceeds) + "인지 확인");
    });
    if (p.warnings.length) { L.push(""); p.warnings.forEach(function (w) { L.push("⚠ " + w); }); }
    return L.join("\n");
  }

  // 주문표를 만들어도 되는 상태인가(fail-safe). 실행 기준은 Official뿐이고, 배너가 뜨는 상태에서는 만들지 않는다.
  function gate(D, S) {
    if (!D || !D.official) return { ok: false, reason: "데이터가 없습니다" };
    if (!S) return { ok: false, reason: "실행 상태(run_status.json)를 불러오지 못했습니다. 새로고침해 보고, 계속되면 주문하지 마세요" };
    if (S.operator_halt) return { ok: false, reason: "운영자 중지(PDS_HALT) 중입니다. 현재 보유를 유지하세요" };
    var A = D.action;
    if (!A || A.code !== "FOLLOW_OFFICIAL") return { ok: false, reason: "공식 목표가 유효한 상태가 아닙니다(" + (A ? A.code : "action 없음") + "). 현재 보유를 유지하세요" };
    if (D.official.status !== "OFFICIAL") return { ok: false, reason: "Official 목표 상태가 OFFICIAL이 아닙니다" };
    var v = D.validation || {};
    if (!(v.months_checked > 0) || v.exact_matches !== v.months_checked)
      return { ok: false, reason: "원작자 Core 대조가 전부 일치하지 않습니다(handbook ② 9.1절). 주문하지 마세요" };
    return { ok: true, reason: null };
  }

  // 공식 목표(Adaptive)만 쓴다. Preview·Core 토글과 무관하다.
  function targetsFrom(D, acct) {
    var o = D && D.official;
    if (!o) return null;
    if (acct === "us") return (o.us || []).map(function (r) { return { code: r.ticker, name: r.name, weight: r.adaptive, cls: null }; });
    var ia = o.irp_accounts ? o.irp_accounts[acct] : (acct === "samsung" ? o.irp : null);
    if (!ia || !ia.adaptive) return null;
    return ia.adaptive.rows.map(function (r) { return { code: r.code, name: r.name, weight: r.weight, cls: r["class"] }; });
  }

  var api = { plan: plan, planText: planText, intPercents: intPercents, gate: gate, targetsFrom: targetsFrom, SINK: SINK };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.OrderCalc = api;
})(this);
