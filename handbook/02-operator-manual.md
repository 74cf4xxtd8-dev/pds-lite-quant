# ② PDS-Lite 사용자·운영자 매뉴얼

- 기준: main `e6b1822`(PR #4 병합, 2026-11-27). 운영 데이터(`docs/data`)는 `4c747f3`과 같다.
- 근거 표기와 용어는 [handbook/README.md](README.md), 동작 원리는 [① 설계서](01-system-design.md)를 따른다.
- 이 매뉴얼의 설정 화면 경로는 GitHub 웹 기준이다. GitHub 화면 문구는 바뀔 수 있다.

---

## 0. 먼저 알아둘 세 가지

1. **실제 리밸런싱은 Official(공식 목표)만 기준으로 한다.** 공식 목표는 원작자 공식 자료가 공개되고 원작자 Core와 일치가 확인된 달만 잠긴다. 화면 상단에 ⏳ 또는 ⛔ 배너가 있으면 새 공식 목표가 없다는 뜻이다. 이때는 **아무것도 사고팔지 않고 지금 보유를 유지한다.**
2. **Preview는 공식 목표가 아니다. 매매에 쓰지 않는다.** Preview는 월중 추정이거나, 잠금 대기·보류 중인 달의 계산값이다. 공식 목표와 크게 다를 수 있다(예: 2026-11-25 Preview의 BIL 55% vs Official 16.9%).
3. **이 시스템은 주문을 내지 않는다.** 목표 비중을 보여 줄 뿐이다. 주문은 직접 증권사 앱에서 한다. 주문 시점·수량·호가는 사용자의 판단이다.

추가로 꼭 알아둘 것: **RB 100%는 방어 모드가 아니다.** "NORMAL · RB 100%"는 Adaptive = Core 그대로라는 뜻이다. 화면에 BIL이 크게 보여도 그것은 Core 규칙이 고른 것이다(RB 때문이 아님). DEFENSIVE(▼, RB < 100%)일 때만 Core를 줄이고 나머지를 BIL로 둔다.

**한 달 흐름 요약**: 월말 다음 날 아침 ⏳ 대기 → (보통 월말 2일 뒤 공개) → ✅ 공식 확정 알림·화면 → 그 목표로 리밸런싱 → 다음 달 말까지 보유. 11일 아침까지 확정이 안 되면 ⛔ 보류: 보유 유지, 필요하면 수동 해제(8장).

---

## 1. 대시보드 사용법

### 1.1 열기
- 주소: `https://74cf4xxtd8-dev.github.io/pds-lite-quant/`
- 휴대폰 브라우저에서 열고 "홈 화면에 추가"하면 앱처럼 쓸 수 있다.
- 다크 모드는 휴대폰 설정을 따른다.
- 데이터가 갱신된 뒤 화면에 반영되기까지 몇 분 걸릴 수 있다. 새로고침으로 다시 읽는다.

### 1.2 화면 구성 (위에서 아래로) [코드: `docs/index.html`]

| 영역 | 보이는 것 | 읽는 법 |
|---|---|---|
| 머리글 | "갱신 YYYY-MM-DD HH:MM KST · 시장 기준 YYYY-MM-DD", 오른쪽 배지 "자체 연산" | 갱신 = 화면 데이터를 만든 시각. 시장 기준 = 마지막 미국 종가 날짜 |
| 상단 배너 | 평소에는 없음. ⏳(잠금 대기) 또는 ⛔(보류·운영자 중지) | 배너가 있으면 **리밸런싱하지 않는다**(1.3절) |
| 상태 카드 | "공식 목표 (Official)" 또는 Preview 라벨, "신호 YYYY-MM → 보유 YYYY-MM", 상태 배지(● NORMAL / ▼ DEFENSIVE), RB %, 설명 줄, 자산군 막대·범례 | 1.4절 |
| ⚠ 확인 필요 | 노란 상자. 운영상 확인할 경고 | 1.5절 |
| ℹ 추정 근거 | 회색 상자. Preview 탭에서만. 추정에 쓴 입력 설명 | 정상 안내(경고 아님) |
| Official / Preview 전환 | 두 버튼 | 아래 표 전체가 고른 쪽으로 바뀐다 |
| 탭 | 미국 직투 / 국내 IRP / 추이 / 주문표 | 1.7~1.9절, 1.11절 |
| 하단 | 원작자 Core 대조 결과(현재 정의), 계산식, 면책 문구 | "원작자 공개 Core와 대조 (현재 정의 v2_0): N/N개월 일치"가 정상(2026-12 기준 115/115부터 매달 1씩 늘어남) |

### 1.3 상단 배너
| 배너 | 뜻 | 할 일 |
|---|---|---|
| 없음 | 공식 목표 유효(`FOLLOW_OFFICIAL`) | 공식 목표가 새로 확정된 달이면 그 목표로 리밸런싱, 아니면 보유 유지 |
| "⏳ YYYY-MM 잠금 대기: … 리밸런싱하지 말고 현재 보유를 유지하세요" | 신호월은 끝났지만 공식 자료가 아직 없음(`WAIT`) | 보유 유지. 매일 아침 자동 재확인 |
| "⛔ YYYY-MM 자동 리밸런싱 중지: … 현재 보유 자산을 그대로 유지하세요" | 10일 마감까지 공식 자료 미확보(`HALTED`, 보류) | 보유 유지. 8장 수동 해제 검토 |
| "⛔ 운영자 중지(PDS_HALT): …" | 운영자가 중지를 걸었음 | 보유 유지. 7장 |

### 1.4 상태 카드
- **라벨**: Official 탭은 "공식 목표 (Official)". Preview 탭은 다음 셋 중 하나다.
  - "월중 추정 (Preview · 실행 금지)"
  - "잠금 대기 (공식 데이터 미확보 · 실행 금지)"
  - "잠금 보류 (10일 마감 경과 · 실행 금지)"
- **신호 → 보유**: 신호월은 그 달 말 종가로 계산한 달, 보유월은 그 목표를 들고 있는 달이다.
- **배지·RB**: ● NORMAL + 100%가 기본이다. ▼ DEFENSIVE면 RB가 100% 미만이다.
- **설명 줄**
  - NORMAL이면 "Adaptive = Core 그대로.", DEFENSIVE면 "Core 비중 × RB, 나머지는 BIL."
  - 상태 출처가 원작자 값이면 "상태 출처: 원작자 공개 워크북", 자체 대체 규칙이면 "상태 출처: 자체 대체 규칙(원작자 RL 아님)"이 붙는다. 기본값(RB = 1)이면 출처 문구가 없다.
  - 회전율·예상 비용은 직전 목표 대비 편도 회전율과 Σ|변화| × 10bp다. 월중 가격 변동·스프레드·환전·세금이 빠져 실제보다 낮다.
- **자산군 막대**: 주식·채권·실물/기타·현금(BIL) 비중. 막대는 추이 탭에서 고른 기준(Adaptive/Core)을 따른다.

### 1.5 경고(⚠)와 안내(ℹ)
- ⚠ 상자: 실행 단위 경고(대기·보류·중지·자료 수신 실패·원작자 값 변경 등)는 두 탭 모두에 나온다. Official 자신의 입력 메모(예: F2R이 공식이 아님)는 Official 탭에 경고로 나온다. 공식 목표는 F2R 공식값으로만 잠기므로 이 경고가 Official에 나오면 이상 신호다.
- ℹ 상자(Preview 탭만): Preview 자신의 입력 메모. 예: "F2R 공식 Top-4 미공개 → 원작자 Preview 순위로 추정. 월중 추정이라 정상이며…". 정상 안내다.
- 코드별 뜻은 2.6절.

### 1.6 Official / Preview
- Official: 지금 유효한 공식 목표. 매매 기준.
- Preview: 진행 중인 달의 월중 추정. 잠금 대기·보류 중에는 대기·보류 중인 그 달의 계산값이 들어간다. **실행 금지.** 전월比는 현재 Official 대비 차이다.
- Preview가 없으면 Preview 버튼이 비활성화된다.

### 1.7 미국 직투 탭
- 칸: 종목(티커·이름), Core, Adaptive, 전월比(%p, 직전 공식 목표 대비).
- **매매 기준은 Adaptive 칸이다.** RB = 100%면 Core와 같다.
- "총 평가액 USD"를 넣으면 종목별 목표 금액(평가액 × Adaptive 비중, 달러 정수 반올림)이 표시된다. 수량은 목표 금액 ÷ 현재가로 직접 계산한다.
- 이 탭 아래의 "월말 신호 후 첫 미국 거래일 종가 근처 체결 가정" 문구는 원작자 백테스트 가정이다. 이 시스템의 실제 운영에서는 **공식 확정 뒤에** 리밸런싱한다(③ 7장 차이 목록).

### 1.8 국내 IRP 탭
- 맨 위 **계좌 선택**: "삼성증권 IRP" / "농협은행 IRP". 두 계좌는 살 수 있는 ETF가 달라서 대응표가 다르다. 리밸런싱할 계좌를 먼저 고른다.
  - 농협은 VGK→379790, TLT→453850, LQD→468630, VNQ→352560으로 바뀌고, HYG는 468630(안전자산)으로 간다. 나머지는 같다.
  - 예전 데이터(계좌별 표가 생기기 전 JSON)를 보는 동안에는 삼성만 표시되고, 농협은 "대응표가 없습니다" 안내가 나온다. 다음 자동 갱신 뒤 정상 표시된다.
- 미국 ETF 목표를 국내 상장 ETF로 바꾼 표다. 같은 국내 ETF로 가는 비중은 합쳐져 있다(예: SPY + IWM → TIGER 미국S&P500).
- 위쪽 두 칸:
  - "위험자산 (상한 70%)": 상한 적용 뒤 위험자산 합계. 목표는 68% 이하다.
  - "상한 초과→안전자산 이동": 68%를 넘은 만큼 329750(TIGER 미국달러단기채권액티브)으로 옮긴 비중.
- "(계좌명) 평가액 KRW"를 넣으면 종목별 금액(천 원 단위)이 표시된다. **금액은 계좌별로 따로 저장**된다. 계좌를 바꾸면 그 계좌에 마지막으로 넣은 금액이 다시 나온다. 계좌 분리 전에 넣어 둔 금액은 삼성증권 IRP 금액으로 이어진다.
- "대체 매핑 메모"를 펼치면 고른 계좌의 대체 사유(예: 원자재 → 금현물, TIPS → 미국10년국채, 농협: "농협 대체: 하이일드 ETF 없음")가 나온다.
- 주의
  - 대체 매핑과 위험/안전 구분은 PDS-Lite가 정한 것이다. 원작자 전략에는 IRP가 없다. 표의 종목은 계좌별 확인 목록(사용자 확인·농협 상품 목록)에 있는 것만 쓰며, 확인 안 된 종목이 섞이면 갱신이 멈춘다(① 3.7절). 규정상 위험/안전 분류는 주문 전 증권사·은행 화면에서 확인한다 [미확인].
  - 이 탭의 Core/Adaptive 기준은 **추이 탭의 Adaptive/Core 토글**을 따른다. 평소에는 Adaptive로 둔다. RB = 100%면 같은 값이다.

### 1.9 추이 탭
- 기준(Adaptive/Core)과 기간(1Y/3Y/5Y/전체)을 고른다.
- "자산군 비중(보유월 기준)" 누적 그래프, Risk Budget 그래프(DEFENSIVE 달에 점), "표로 보기".
- **해석 주의**: 이 이력 116개월은 모두 사후 재구성(RECONSTRUCTED)이다. RB 이력에는 PDS-Lite 자체 대체 규칙 결과(2017-03~2021-03, DEFENSIVE 2020-03·04)와 원작자 공개값(2021-04 이후)이 섞여 있다. 실시간 성과 기록으로 읽으면 안 된다(① 6.2절).

### 1.10 금액 입력의 저장
USD·KRW 입력값은 그 휴대폰 브라우저에만 저장된다(localStorage). KRW는 IRP 계좌별로 따로 저장된다(삼성 `krwAmt`, 농협 `krwAmt_nh`). 주문표 탭의 보유 수량·가격·현금은 계좌별로 `oc_us`, `oc_samsung`, `oc_nh`에 저장된다. 브라우저가 저장을 막으면(사생활 보호 모드 등) 입력은 되지만 다시 열면 지워진다. 서버나 저장소로 보내지 않는다. 다른 기기에서는 다시 입력해야 한다.

### 1.11 주문표 탭 [코드: `docs/order_calc.js`, `docs/index.html`의 `<order-calc>` 구간]
보유 수량과 가격을 넣으면 계좌별 매도·남김·매수 수량(농협은 매수 비율)을 계산한다(D-P2). **계산 보조일 뿐 주문은 사람이 화면에서 직접 한다.**
- **목표는 항상 Official의 Adaptive**다. Official/Preview 전환, 추이 탭의 Adaptive/Core 토글과 상관없다. 화면 위에 "공식 목표(Adaptive) 신호 YYYY-MM → 보유 YYYY-MM"이 나온다. 새 달 목표인지 먼저 확인한다.
- **이럴 때는 주문표를 만들지 않는다**(입력 칸이 숨고 ⛔ 안내가 나온다): 상단 배너 상태(`WAIT`·`HALTED`), 운영자 중지(PDS_HALT), 실행 상태(`run_status.json`)를 못 읽음(중지 여부를 알 수 없으므로), Official 상태가 `OFFICIAL`이 아님, 원작자 Core 대조가 N/N이 아님.
- 맨 위에서 계좌를 고른다: 한국투자 미국 / 삼성 IRP / 농협 IRP. 종목마다 **보유 수량**과 **가격(주문 화면 현재가)**을 넣는다. 목표에 없는 보유 종목은 "+ 목표에 없는 보유 종목 추가"로 넣는다(목표 0% → 전량 매도. IRP는 위험/안전을 고른다). 코드는 대문자로 맞춰 읽고, 위쪽 목표 목록에 이미 있는 종목을 추가하면 오류로 막는다. 추가한 행은 "지우기"로 뺀다.
- 현금 칸: 미국은 주문가능금액(USD), 삼성은 예수금, 농협은 대기자금(현금성자산).
- 계산 규칙(5.1절과 같다)
  - 매도: 남길 수량 = 내림(목표금액 ÷ 가격), 매도 수량 = 보유 − 남김. 목표 0%면 전량 매도.
  - 매수: 내림(부족 금액 ÷ 가격). 마지막에 남은 돈은 미국은 BIL(수수료 여유 $30), 삼성은 329750으로 산다. 그래서 BIL·329750은 목표보다 조금 많을 수 있다.
  - "±1%p 이내 생략"을 켜면 목표와 차이가 1%p 미만인 종목은 매매하지 않는다(목표 0% 종목과 BIL·329750은 예외).
  - 삼성: 순서대로(위험 매도 → 안전 매수 → 위험 매수 → 329750) 체결할 때 단계마다 위험자산 비중을 계산해 70%를 넘으면 계산 오류로 막는다. 현금을 평가액에 넣은 추정이라 증권사 계산과 다를 수 있다 [미확인].
  - 농협(교체매수): 보유 ETF끼리 목표 비중을 맞추는 교체 1건(매도 좌수, 매수 비율 정수 % 합 100)과, 대기자금을 목표 비중대로 나눈 "대기자금 매수"를 따로 보여 준다. 둘을 합하면 계좌 전체가 목표 비중이 된다. 대기자금 매수도 5종을 넘으면 가장 작은 몫부터 가장 큰 몫에 합쳐 5종·합 100%로 만든다(⚠ 안내). 대기자금 매수를 은행 화면에서 어떻게 넣는지는 [미확인]이다.
  - 농협 130% 규칙: 매수 몫이 전일 종가 × 130%보다 작은 종목은 빼고 가장 큰 매수 몫에 합친다(⚠ 안내). 전일 종가 칸을 비우면 현재가로 대신 검사한다.
  - 농협 ±1%p 생략으로 매수 후보가 모두 빠지면 매도대금은 329750으로 보낸다.
  - 농협 5종 한도: 매도나 매수가 5종을 넘으면 ① 위험자산 매도 → 안전자산 매수만 계산한다. 남는 매도대금은 329750에 잠시 둔다. ①의 매수가 체결된 뒤 보유 수량을 다시 넣으면 ②가 나온다.
- 숫자가 빠졌거나 이상하면(가격 없음, 수량이 정수가 아님, 목표 합이 100%가 아님, 현금 부족) 계산하지 않고 "주문하지 마세요"를 보인다.
- "주문표 복사"는 종목마다 **보유 / 매도 / 남김 / 매수**를 따로 적은 글을 복사한다. 비공개 문서에만 붙여 넣는다. 제출 전 증권사·은행 화면의 예상금액(농협은 총 매도예정금액)과 맞춰 본다.

---

## 2. 지표·상태값 사전

### 2.1 action 코드 (`portfolio_latest.json` → `action`, `run_status.json` → `action`)
| 코드 | 뜻 | 화면 |
|---|---|---|
| `FOLLOW_OFFICIAL` | 공식 목표 유효. 이번 실행에서 새로 잠갔거나 잠글 달이 없음 | 배너 없음 |
| `WAIT` | 신호월 종료, 공식 자료 대기(10일 마감 전) | ⏳ 배너 |
| `HALTED` | 10일 마감 보류 **또는** 운영자 중지. `reason`이 "operator halt (PDS_HALT)"면 중지 | ⛔ 배너 |

`in_force`는 지금 유효한 공식 신호월, `month`는 판정 대상 달, `final_check_utc`는 그 달의 마지막 확인 시각(10일 22:00 UTC)이다.

### 2.2 블록 status
`OFFICIAL`(잠긴 공식) · `PENDING`(잠금 대기) · `BLOCKED`(잠금 보류) · `PREVIEW`(월중 추정)

### 2.3 state와 RB
| state | RB | 뜻 |
|---|---|---|
| NORMAL | 100% | Adaptive = Core. 방어 아님 |
| DEFENSIVE | 55% ~ 100% 미만 | Core × RB + BIL × (1 − RB) |

### 2.4 Adaptive 출처 (`sources.adaptive`)
| 값 | 뜻 |
|---|---|
| `REFERENCE_OFFICIAL_AT_LOCK` 등 `REFERENCE_<상태>_AT_LOCK` | 잠글 때 이미 공개된 원작자 값을 검사 후 적용(현재 규칙) |
| `CORE_DEFAULT_REFERENCE_NOT_PUBLISHED` | 잠글 때 원작자 값이 아직 없어 RB = 1 |
| `CORE_DEFAULT_REFERENCE_REJECTED` | 원작자 값이 검사를 통과하지 못해 RB = 1 |
| `CORE_DEFAULT_BACKFILL` | 과거 재구성 달, RB = 1 |
| `CORE_DEFAULT_PREVIEW` | Preview, RB = 1 |
| `CORE_ONLY` | `core_only` 모드, RB = 1 |
| `REFERENCE_HISTORY`, `REFERENCE_FORWARD_MONITOR`, `REFERENCE_OFFICIAL` | **v1.0이 잠근 기존 116개월의 표기.** 원작자 공개값 |
| `PROXY_VOL_TREND` | **v1.0이 잠근 기존 116개월의 표기**(2017-03~2021-03), 또는 진단 모드. PDS-Lite 자체 대체 규칙 |

### 2.5 F2R 출처 (`sources.f2r`)
`F2R_PUBLISHED`(원작자 공식 Top-4. 잠금은 이것만) · `F2R_PREVIEW`(원작자 월중 Preview) · `F2R_PROXY_MOMENTUM`(원작자 값 없음, 자체 모멘텀 대체)

### 2.6 경고 코드 (`flags`)
| 코드 | 뜻 | 대응 |
|---|---|---|
| `OFFICIAL_PENDING <월>: <사유>` | 잠금 대기 | 보유 유지 |
| `REBALANCE_HALTED <월>: <사유>` | 10일 마감 보류 | 보유 유지, 8장 |
| `OPERATOR_HALT: …` | 운영자 중지 | 7장 |
| `MANUAL_RELEASE_REJECTED <월>: <사유>` | 수동 해제 거부 | 사유 확인 |
| `UNRATE_FROM_CACHE` | 실업률을 FRED·BLS에서 못 받아 캐시 사용 | 다음 실행에서 대개 해소. 수동 해제는 거부됨 |
| `F2R_UNAVAILABLE` | 원작자 F2R JSON 수신 실패 | 잠금 불가. 계속되면 원작자 주소·형식 변경 의심 |
| `TFAA_UNAVAILABLE` | 원작자 TFAA 대시보드 페이지 수신·해석 실패(v2.0) | 잠금 불가. 계속되면 원작자 페이지 주소·형식(`const D=`, 스키마) 변경 의심 → 코드 수정 PR 필요. 실패가 45시간 이상 이어지면 Telegram에 `TFAA_UNAVAILABLE_PERSISTENT` 알림이 1회 오고, 복구되면 회복 알림이 온다. 예약 실행 때만 확인하므로(28~10일 매일, 그 밖에는 금요일) 월중에는 알림이 최대 일주일 늦을 수 있다 |
| `TFAA_REJECTED_ENTRIES: …` | TFAA 목표 일부가 형식 검사(합 1, 음수 없음, 유니버스 안)에 실패 | 그 달은 잠금 불가. 원작자 자료 확인 |
| `REFERENCE_UNAVAILABLE` | 원작자 워크북 수신 실패 | 잠금 불가(원작자 Core 없음) |
| `REFERENCE_REVISED <월|상태> -> …` | 원작자가 이미 공개한 Adaptive 값을 수정 | 참고. 잠금은 그대로 |
| `<월>: AUTHOR_REFERENCE <상태> RB … (published after lock, not applied)` | 잠근 뒤 공개된 원작자 값이 잠금과 다름 | 참고. 잠금은 그대로 |
| `<월>: F2R_PREVIEW` / `F2R_PROXY_MOMENTUM` | 그 블록의 F2R이 공식이 아님 | Preview면 정상(ℹ). Official이면 이상 |
| `<월>: TFAA_PREVIEW` / `TFAA_UNAVAILABLE_BIL` | 그 블록의 TFAA가 공식이 아님(원작자 Preview, 또는 공개값이 없어 TFAA 몫 15%를 BIL로 임시 표시) | Preview면 정상(ℹ). Official이면 이상 |
| `<월>: UNRATE_CARRIED` | 실업률 최신 달 미발표, 직전 값 사용 | 참고 |
| `<월>: ADAPTIVE_PROXY` | 자체 대체 규칙 사용(진단 모드) | 운영 모드에서는 나오지 않아야 함 |
| `BACKFILL_SKIPPED <월>: …` | 백필 중 F2R 공식이 없는 달을 건너뜀 | 최초 설치 때만 |
| `PREVIEW_UNAVAILABLE: …` | Preview 계산 실패 | 참고(공식 목표와 무관) |

### 2.7 감사 사건 (`official_events.json`, Telegram)
| 사건 | 언제 | 알림 |
|---|---|---|
| `PENDING` | 신호월 잠금 대기 시작(월 1회) | ⏳ |
| `CORE_MISMATCH` | 자체 Core가 원작자 Core와 1e-6 넘게 다름(월 1회) | ⚠️ |
| `LOCKED` | 공식 확정 | ✅ |
| `BLOCKED` | 10일 마감 보류(월 1회) | ⛔ |
| `SANITY_HOLD` | 잠금 전 점검 보류: 직전 공식 대비 편도 회전율 85% 초과(월 1회, ① 5.2절 6번) | 🛑 |
| `MANUAL_RELEASE` / `MANUAL_RELEASE_REJECTED` | 수동 해제 잠금 / 거부(요청마다) | 🔓 / ✋ |
| `OPERATOR_HALT` | 중지 시작. **파일에는 남지 않고** `run_status.json`의 `notify`·`recent`에만 | ⛔ |

### 2.8 잠금 기록 분류
- `origin`: `LIVE`(예약 실행이 실시간 잠금), `BACKFILL_RECOMPUTED`(과거 재구성), `MANUAL_RELEASE`(수동 해제).
- `record_class`(화면 JSON `history`): `LIVE`(origin LIVE + 컷오프 14일 이내 잠금), `RECONSTRUCTED`(그 외). 대시보드에는 표시되지 않는다.

---

## 3. 자동 실행 일정

| 실행 | UTC | KST |
|---|---|---|
| 월말 확인 | 매월 28~31일 22:40 | 29일~다음 달 1일 07:40 |
| 1~10일 매일 확인 | 매월 1~10일 22:40 | 2~11일 07:40 (11일 07:40이 **마지막 확인**) |
| 주간 Preview 갱신 | 금요일 22:40 | 토요일 07:40 |
| 권한 점검(ops-audit) | 11일 03:17 | 11일 12:17 |
| 코드 변경 시 | main에 `run_pipeline.py`·`update.yml`·`requirements.txt`가 바뀌면 즉시 1회 | – |

- 예약 실행은 GitHub 사정으로 몇 분~수십 분 늦게 시작될 수 있다 [미확인: 실제 지연 폭].
- 1~10일은 보유월 기준이다. 예: 11월 신호월이면 12월 1~10일(UTC).

### 3.1 12월 예시 (2026-11 신호월) [추정 포함]
| 시각(KST) | 예상 상황 |
|---|---|
| 11/29~11/30 07:40 | 11월이 아직 안 끝남. Official 10월 유지, Preview 11월 갱신 |
| **12/1(화) 07:40** | 11월 종료(11/30 마지막 거래일). F2R 공식 미공개 → ⏳ 잠금 대기 시작 알림 1회, 배너 ⏳ |
| 12/2~ | 매일 아침 재확인. 대기가 이어지는 동안 알림 없음 |
| 원작자 공개 다음 날 아침 | ✅ 11월 공식 확정 알림. 9·10월 사례로는 월말 2일 뒤 공개 → **12/3 07:40 KST 전후 확정 예상** [추정] |
| 확정 이후 | 새 Official(11월→12월 보유)로 리밸런싱 |
| **12/11(금) 07:40** | 마지막 확인. 이때까지 미확정이면 ⛔ 보류 알림 1회. 보유 유지 |
| 12/11 12:17 | ops-audit 자동 실행 |

### 3.2 첫 실제 운영 검증(12/1~12/11)에서 볼 것
- [ ] 12/1 아침 ⏳ 알림이 한 번만 왔는가(Telegram 설정 후). 배너와 Preview 라벨 "잠금 대기"가 보이는가.
- [ ] 대기 중 매일 실행이 성공하고 추가 알림이 없는가(`run_status.json` `recent`).
- [ ] 확정 아침 ✅ 알림, `official_history.json`에 2026-11이 `origin: LIVE`로 추가됐는가. 기존 116개월은 그대로인가.
- [ ] 화면 하단 원작자 Core 대조가 N/N(현재 정의 v2_0)인가.
- [ ] 확정된 달의 `sources.adaptive`가 무엇인가(`CORE_DEFAULT_REFERENCE_NOT_PUBLISHED`이면 RB 100% = Core 그대로).
- [ ] 확정 뒤 `record_class`가 LIVE인가(컷오프 14일 이내 잠금).
- [ ] 원작자 F2R·Core 공개 시각과 확정 시각의 차이(다음 달 운영 판단에 사용).

---

## 4. 상태별 대응

| 상황 | 어떻게 알 수 있나 | 할 일 | 하지 말 것 |
|---|---|---|---|
| 정상, 새 확정 없음 | 배너 없음, Official 그대로 | 보유 유지 | – |
| **공식 확정** | ✅ 알림, 배너 없음, Official 신호월이 새 달 | 5장 절차로 리밸런싱 | Preview 값 사용 |
| 잠금 대기 | ⏳ 알림(시작 때 1회), ⏳ 배너 | 보유 유지, 기다림 | Preview나 다음 달 추정으로 미리 매매 |
| 원작자 Core 불일치 | ⚠️ 알림, `CORE_MISMATCH` 사건 | 보유 유지. 원인 확인(9.1절). 계속되면 10일 보류로 간다 | 잠금을 강제하려고 설정 변경 |
| 10일 보류 | ⛔ 알림·배너, `BLOCKED` | 보유 유지. 원작자 자료가 늦게라도 공개됐는지 확인 → 8장 수동 해제 검토. 다음 달 공식 목표가 잠기면 리밸런싱 재개 | 직접 계산한 값으로 매매 |
| 잠금 전 점검 보류 | 🛑 알림, `SANITY_HOLD` 사건, ⏳ 배너 | 보유 유지. PDS 세션에 원인 확인 요청(원작자 공개값과 시세가 실제로 그렇게 바뀌었는지). 정상 변화로 확인되면 8장 수동 해제 | 점검을 피하려고 설정·코드 변경 |
| 수동 해제 거부 | ✋ 알림, `manual_releases.json` `problems` | 사유를 고칠 수 있으면 고친 뒤 다시 요청, 아니면 보유 유지 | – |
| 실행 실패 | "실행 실패: … 직전 Official 유지" 알림, GitHub 실패 메일, `run_status.json` `ok: false` | 직전 Official 유지. 9.1절 | – |
| 커밋 실패 | "커밋 실패: 이번 실행 결과(잠금 포함)가 저장되지 않았습니다" | 결과는 저장되지 않았다. 1~10일이면 다음 실행이 다시 판단한다. 급하면 Run workflow로 재실행 | 알림의 "이번 판단"을 근거로 매매 |
| 알림 전달 실패 | 실행이 실패로 표시(GitHub 메일), `run_status.json` `delivery.status: failed` | 6.4절. 다음 성공 실행이 "(재전송)"으로 보낸다 | – |
| 운영자 중지 중 | ⛔ 운영자 중지 배너·알림 | 보유 유지, 7장 | – |

---

## 5. 월간 리밸런싱 절차

1. ✅ 공식 확정 알림을 받거나, 화면 상단에 배너가 없고 Official의 신호월이 막 끝난 달인지 확인한다.
2. 화면 하단의 원작자 Core 대조가 "N/N개월 일치"인지 확인한다(불일치가 있으면 멈추고 9.1절).
3. 주문표 탭(1.11절)에서 계좌를 고르고 보유 수량·주문 화면 현재가·현금을 넣어 계좌별 주문표를 만든다. "주문표 복사"로 비공개 문서에 붙여 둔다.
   - 주문표 탭을 쓰지 않을 때: Official 탭 → 미국 직투에 총 평가액(USD), 국내 IRP(추이 탭 기준이 Adaptive인지 확인)에 IRP 평가액(KRW)을 넣고 목표 금액을 확인해 손으로 계산한다.
4. 주문표의 수량·비율을 증권사·은행 화면의 예상금액과 맞춰 본다.
5. 증권사 앱에서 **직접** 주문한다. 소액 차이는 거래비용을 고려해 생략할 수 있다(사용자 판단, 주문표의 "±1%p 이내 생략").
6. 다음 공식 확정까지 보유한다. 월중에 Preview가 바뀌어도 매매하지 않는다.

### 5.1 계좌별 주문 방법 (2026-12 첫 실계좌 전환에서 확인)

**공통**
- 수량은 내림(목표금액 ÷ **주문 화면 현재가**)으로 정한다. 웹 시세는 늦거나 다를 수 있다.
- 주문표는 비공개 문서에 쓴다. 종목마다 **보유 / 매도 / 남김**을 따로 적는다.
  - 2026-12 농협에서 남길 좌수를 매도 좌수로 넣은 일이 있었다. 접수 전에 매도예정금액으로 발견했다.
- 계좌 금액은 이 저장소에 쓰지 않는다.

| 계좌 | 순서 | 주의 |
|---|---|---|
| 한국투자증권 미국 직투 | ① 매도 전부 ② 주문가능금액(USD) 확인 ③ 매수(비중 큰 순) ④ 남은 돈으로 BIL(수수료 여유 약 $30) | 미국 정규장(서머타임이 아닐 때 23:30 KST 개장). 해외주식 손익 상계는 같은 해 매도분끼리 |
| 삼성증권 IRP | ① 위험자산 매도 ② 안전자산 매수 ③ 위험자산 매수 ④ 남은 돈 329750 | 위험자산 70% 한도를 주문 시점에 검사한다. 매도대금이 주문가능금액에 바로 안 잡히면 잡히는 날 매수 |
| 농협은행 IRP | **교체매수**: 매도 종목 선택(최대 5) → 좌수 입력 → 총 매도예정금액 확인 → 매수 종목 선택(최대 5) → 총 매도예정금액 대비 **비율**(합 100%) | 아래 참고 |

**농협 교체매수 주의**
- **대기자금(농협현금성자산)은 매도 목록에서 뺀다.** 넣으면 매수 몫이 종목마다 쪼개져 "주문금액은 전일종가 130% 이상 금액만 가능" 오류가 났다(2026-12-03).
- 퇴직연금 ETF 매수는 종목마다 전일 종가의 130% 이상이어야 한다.
- ETF끼리 교체하면 매도는 당일, 매수는 다음 영업일에 체결된다.
- 매도·매수가 5종을 넘으면 교체를 2건으로 나눈다.
  - ① 위험자산 매도 → 안전자산 매수
  - ② ①의 매수 체결 뒤, 안전자산 매도 → 위험자산 매수
  - 이 순서면 은행이 위험자산 한도를 어느 방식으로 검사하든 걸리지 않는다.
- 좌수 = 보유 − 남길 좌수. 남길 좌수 = 내림(남길 금액 ÷ 현재가). 화면의 매도예정금액이 주문표의 매도 금액과 맞는지 보고 제출한다.

---

## 6. Telegram 알림 설정과 확인

### 6.1 무엇이 오나
상태가 바뀔 때만 보낸다: ⏳ 잠금 대기 시작(월 1회), ⚠️ 원작자 Core 불일치, ✅ 공식 확정, ⛔ 10일 보류, 🔓/✋ 수동 해제·거부, ⛔ 운영자 중지(중지 시작 때), 실행·커밋 실패. 🛑 잠금 전 점검 보류. 1~10일의 반복 확인, 상태 변화 없는 실행은 상태 알림을 보내지 않는다. 메시지 끝에 대시보드 주소가 붙는다.

**생존 신고**: 예약 실행마다(KST 기준 매월 29일~다음 달 11일, 그리고 토요일 07:40경) 위 알림이 없었던 날에는 "🟢 생존 신고 … 다음 신고 MM-DD(요일) 07:40경" 한 줄이 온다. **예정된 날 10:00 KST까지 아무 메시지도 없으면 배치가 돌지 않은 것으로 본다**(GitHub 예약은 한 시간 넘게 늦을 때가 있어 그 전에는 지연일 수 있다) → Actions → update-portfolio에서 그날 실행이 있는지 보고, 없으면 PDS 세션에 알린다. 🔴 줄은 실행은 됐지만 실패했고 실패 알림도 전달되지 않았다는 뜻, 🟡 줄은 실행은 정상인데 상태 알림이 전달되지 않았다는 뜻이다(다음 실행이 재전송).

### 6.2 설정 (최초 1회)
1. Telegram에서 `@BotFather` → `/newbot` → 이름 지정 → **봇 토큰**을 받는다. 토큰은 비밀번호처럼 다룬다.
2. 만든 봇과 대화를 열어 아무 메시지나 보낸다(봇이 먼저 말을 걸 수 없기 때문).
3. 브라우저에서 `https://api.telegram.org/bot<토큰>/getUpdates`를 열어 `"chat":{"id": …}` 숫자를 찾는다. 이것이 **채팅 ID**다.
4. GitHub 저장소 → Settings → Secrets and variables → Actions → **Secrets** 탭 → New repository secret:
   - `TELEGRAM_TOKEN` = 봇 토큰
   - `TELEGRAM_CHAT_ID` = 채팅 ID

1~3은 Telegram 일반 절차이고 이 저장소에서 검증한 것이 아니다 [미확인]. 시크릿 이름은 코드와 같아야 한다 [코드: `update.yml`].

### 6.3 알림 시험 (운영자 중지를 이용한 방법)
상태 변화가 없으면 알림이 오지 않으므로, 운영 데이터를 바꾸지 않는 운영자 중지로 시험한다. **잠금 대기가 시작되기 전(12/1 07:40 KST 이전)**, 예약 시각(07:40 KST)을 피해서 한다.
1. Settings → Secrets and variables → Actions → **Variables** 탭 → New repository variable: `PDS_HALT` = `1`.
2. Actions → update-portfolio → Run workflow → 브랜치 `main`, 입력은 기본값 그대로 → 실행.
3. 확인
   - Telegram에 "⛔ 운영자 중지(PDS_HALT) 확인: …"과 직전 실행·최근 72시간 잠금·다른 실행 0건이 온다.
   - 실행이 초록색(성공)이다. 'Telegram alert (state changes…)' 단계가 실행됐다.
   - 그 실행의 'Telegram alert' 단계 로그 마지막 줄에 `{"kind": "state", "status": "sent", …}`가 있다(아티팩트 `pds-lite-run-<ID>`의 `docs/data/run_status.json`에도 있음). **저장소의 `run_status.json`에는 성공 기록이 커밋되지 않는다.**
   - 대시보드에 ⛔ 운영자 중지 배너가 보인다.
4. Variables에서 `PDS_HALT`를 **삭제**한다.
5. 다시 Run workflow(기본값). `FOLLOW_OFFICIAL`로 끝나고 배너가 사라진다. 이 실행은 상태 변화가 없어 알림이 없다.

### 6.4 알림이 안 올 때
| 증상 | 원인과 조치 |
|---|---|
| Telegram 단계가 회색(skipped) | 시크릿 `TELEGRAM_TOKEN`이 비어 있음. 이름·값 확인. 이 경우 `delivery` 기록도 남지 않는다 |
| Telegram 단계가 빨간색, 실행 실패 | `run_status.json` `delivery.error` 확인(실패 기록은 추가 커밋됨, 다음 실행 전까지). 예: `HTTP 401` = 토큰 오류, `HTTP 400 … chat not found` = 채팅 ID 오류 또는 봇과 대화를 시작하지 않음. 고치면 다음 성공 실행이 "(재전송)"으로 보낸다 |
| 단계 로그·아티팩트에 `skipped_no_telegram_secret` | 토큰은 있고 `TELEGRAM_CHAT_ID`가 비어 있음(커밋되지 않음) |
| 단계는 성공인데 메시지 없음 | 알릴 사건이 없었음(`notify` 빈 목록). 정상 |

- Telegram이 안 와도 실패는 GitHub 실패 메일로 알 수 있다. 계정 Settings → Notifications → Actions에서 실패한 워크플로 메일을 켠다.
- `run_status.json` `recent[].notified`는 알림 대상 목록이지 전달 증거가 아니다. 전달 여부는 그 실행의 Telegram 단계 로그나 아티팩트의 `delivery`로 본다.

---

## 7. PDS_HALT(운영자 중지) 사용법

### 7.1 언제 쓰나
- 잠금이나 공식 목표가 예상과 다르거나 데이터가 이상해 보일 때.
- 롤백·장애 대응의 첫 단계(9.2절).
- 알림 시험(6.3절).

### 7.2 중지하면 일어나는 일 [코드]
- 어떤 달도 새로 잠기지 않는다. 수동 해제도 거부된다.
- `docs/data`에서 `run_status.json`만 바뀐다. 잠금·목표 비중·참고 원장·감사 기록·실업률 캐시는 그대로다.
- 화면에 ⛔ 운영자 중지 배너. 중지가 시작될 때 Telegram ⛔ 1회.
- 화면의 공식 목표와 "갱신" 시각은 중지 직전 상태로 멈춘다.

### 7.3 거는 절차 (실행 중인 작업 처리 포함)
변수는 실행이 시작될 때 한 번 읽힌다. 그래서 변수를 넣기 전에 이미 대기·실행 중이던 실행은 중지를 모른 채 잠글 수 있다. 다음 순서로 한다.
1. Settings → Secrets and variables → Actions → Variables → `PDS_HALT` = `1`.
2. Actions → update-portfolio에서 노란 점(대기·실행 중) 실행을 확인한다. 막고 싶으면 그 실행의 **Cancel workflow**. 커밋은 마지막 push 한 번뿐이라, push 전에 취소되면 아무것도 남지 않는다. 그대로 두면 3의 실행이 그것이 끝날 때까지 기다린다.
3. Run workflow(입력 기본값)로 한 번 실행한다. 이 실행은 앞선 실행이 모두 끝난 뒤 시작하고 `PDS_HALT`를 읽어 HALTED로 끝난다.
4. ⛔ 알림이나 `run_status.json` → `halt_report`에서 다음을 확인한다.
   - 직전 실행의 시각과 신규 잠금 수, 최근 72시간 잠금
   - "대기·실행 중인 다른 실행" 0건
   - 중지 설정 뒤에 끝난 실행이 잠금을 만들었다면, 그 목표를 실행할지 직접 판단한다. 잠금은 되돌리지 않는다.
5. 중지 중에는 보유를 그대로 둔다.

### 7.4 해제
Variables에서 `PDS_HALT`를 삭제하거나 `0`으로 바꾼다. 다음 실행부터 정상 동작한다. 바로 확인하려면 Run workflow를 한 번 실행한다. `false`, `no`, `off`, 빈 값도 해제로 본다. 그 밖의 값(오타 포함)은 중지로 본다.

---

## 8. 수동 해제와 승인

### 8.1 언제 쓰나
**10일 보류(⛔ BLOCKED)된 달**을, 원작자 공식 자료가 마감 뒤에라도 공개된 것을 확인하고 잠그고 싶을 때만 쓴다. 평소에는 쓰지 않는다.
- **다음 달이 먼저 잠기면 보류된 달은 영원히 해제할 수 없다**(빈 달). 해제하려면 다음 달 공식 목표가 잠기기 전에 해야 한다.
- 해제하지 않아도 된다. 그 달은 보유 유지로 지나가고, 다음 달 공식 목표부터 정상 운영된다.

### 8.2 사전 설정 (최초 1회, 소유자)
Settings → Environments → New environment `pds-manual-release`
- Required reviewers: 소유자 계정. Prevent self-review: 혼자 쓸 때는 **끔**(켜면 아무도 승인 못 함).
- Deployment branches and tags: Selected branches → `main`.
- "Allow administrators to bypass configured protection rules": **끔**.

환경이 없거나 검토자가 없으면 수동 해제는 항상 거부된다(안전 쪽). 1인 저장소에서 승인은 **본인 재확인**이지 독립 2인 승인이 아니다. 기록에 `approval_type: self-confirmation`으로 남는다. 별도 검토자를 두는 방법은 README "GitHub 권한·설정"을 따른다.

### 8.3 해제 전 확인
- `run_status.json`의 `action.reason`이나 화면 경고 `REBALANCE_HALTED <월>: <사유>`를 본다.
  - 사유가 **"official data complete only after the lock deadline"**이면 지금은 공식 자료가 갖춰졌다는 뜻이다(해제 가능성 있음).
  - 사유가 "F2R official not published …", "author's Core … not published", "Core differs …"이면 아직 자료가 없거나 맞지 않는다. 해제해도 거부된다.
- 이 사유는 마지막 실행 시점 기준이다. 필요하면 먼저 Run workflow(입력 기본값)로 한 번 실행해 최신 사유를 본다.

### 8.4 절차
1. Actions → update-portfolio → Run workflow
   - Use workflow from: `main`
   - `release_month`: 보류된 신호월(예: `2026-11`)
   - `release_reason`: 확인한 내용(예: "원작자 F2R 공식 Top-4와 Core 12/12 공개 확인, 사유 complete only after the lock deadline")
   - 나머지 기본값(mode `engine`, adaptive_mode `reference_only`, commit 체크)
2. 실행 화면에 "Waiting for review"가 뜨면 **Review deployments** → `pds-manual-release` 선택 → 코멘트 → **Approve and deploy**. 거부하면 아무것도 실행되지 않는다(데이터 무변경).
3. 승인 뒤 파이프라인이 승인 정보와 데이터를 다시 검사한다(① 6.5절 표).
4. 결과
   - **LOCKED**: 🔓 알림. `official_history.json`에 그 달이 `origin: MANUAL_RELEASE`로 추가되고, `manual_releases.json` `outcome: LOCKED`, 배너가 사라진다. 새 Official로 5장 절차를 따른다.
   - **REJECTED**: ✋ 알림. `manual_releases.json` `problems`에 사유가 남는다. 고칠 수 있는 사유면 고친 뒤 다시 요청한다(요청마다 기록이 남고 지워지지 않는다).
5. 수동 해제로 잠긴 달은 `RECONSTRUCTED`로 분류되어 실시간 기록과 구분된다.

---

## 9. 장애 대응과 롤백

### 9.1 장애 유형별 대응
| 장애 | 확인 위치 | 대응 |
|---|---|---|
| 가격 무결성 실패(결측·±25% 급변·고착), 수집 실패 | 실행 로그, `run_status.json` `log_tail` | 대개 일시적. 다음 예약 실행이 다시 시도. 1~10일이라 급하면 Run workflow. 계속되면 로그의 종목·날짜 확인 |
| 실업률 FRED 실패 | 로그 `[warn] UNRATE via FRED failed` | BLS로 자동 대체. 둘 다 실패하면 캐시(`UNRATE_FROM_CACHE`) |
| 원작자 F2R·워크북 수신 실패 | `F2R_UNAVAILABLE`, `REFERENCE_UNAVAILABLE` | 잠금이 안 되고 대기 → 10일 보류로 갈 수 있음. 원작자 공개 주소·형식이 바뀌었는지 확인. 코드 수정은 별도 PR(③ 5장) |
| 원작자 Core 불일치 | ⚠️ 알림, `CORE_MISMATCH` 사건, 화면 하단 불일치 | 잠그지 않음(정상 동작). 원작자 워크북의 그 달 Core와 `portfolio_latest.json` `preview`(대기 중인 달)를 비교. Yahoo 가격 차이 또는 원작자 정의 변경일 수 있음. 판단이 어려우면 PDS_HALT |
| 커밋·push 실패 | "커밋 실패" 알림, 실행 실패 | 결과 미저장. 아티팩트 `pds-lite-run-<ID>`에 이번 결과가 있음. 다음 실행이 다시 판단. 다른 커밋과 동시에 push한 경우가 흔함 |
| 10일 실행 실패 | 실패 알림 | 10일 23:59:59 UTC(11일 08:59 KST) 전에 Run workflow로 다시 실행하면 정상 판정(자료가 갖춰졌으면 잠금)된다. 그 뒤에는 자동 잠금이 없고, 다음 예약 실행(금요일 또는 28일)에서 BLOCKED로 기록된다. 그 사이 보유 유지 |
| 화면이 안 열림·"데이터를 불러오지 못했습니다" | Actions의 pages-build-deployment, 저장소 `docs/data` | 공식 목표는 저장소 `docs/data/portfolio_latest.json`과 `official_history.json`에 그대로 있다 |
| 예약 실행이 멈춤 | Actions 탭에 최근 실행 없음, GitHub 메일 | 60일 무활동 등으로 꺼졌으면 Actions → update-portfolio → Enable workflow |
| **잠금이 이상해 보임** | 화면, `official_history.json` | 매매하지 않는다 → PDS_HALT(7장) → 기록 보존 → 보고. 파이프라인은 잠금을 고치지 않는다. 되돌려야 하면 **12장 복구 절차**로만 한다(③ 6장) |

### 9.2 롤백 절차 (코드를 이전 버전으로 되돌릴 때)
구버전(v1.0)은 `PDS_HALT`를 모르고, 보류로 비워 둔 달을 백필로 자동으로 채운다. 그대로 되돌리면 승인하지 않은 목표가 생길 수 있으므로 순서를 지킨다.
1. **운영자 중지**: 7.3절 1~4를 끝내 HALTED와 다른 실행 0건을 확인한다. 보유는 그대로.
2. **워크플로 끄기**: Actions → update-portfolio → ⋯ → Disable workflow. 되돌리기 커밋의 push 트리거와 예약 실행이 구버전을 돌리지 못하게 막는다. 구버전은 `PDS_HALT`를 무시하므로 이 단계가 핵심이다.
3. **사전 점검**: Actions → rollback-check → Run workflow → `target_ref` = 되돌릴 커밋 SHA. 오늘 데이터로 그 코드를 현재 데이터 사본에 돌려 새로 잠길 달, 빈 달 채우기, 기존 달 변경을 보고한다(저장소에 쓰지 않음). 결론이 "수동 검토 필요"(종료 코드 2)면 멈춘다.
4. 점검 결과를 받아들일 수 있을 때만 `git revert` → PR → 병합(워크플로가 꺼져 있어 자동 실행 없음).
5. 워크플로를 다시 켤 때는 예약 시각(22:40 UTC = 07:40 KST; 매월 28~31일, 1~10일, 금요일)을 피해 켜고, 곧바로 Run workflow를 `commit` 해제(false)로 한 번 실행해 결과를 본다. 구버전은 `PDS_HALT`를 모르므로 켜는 순간부터 예약 실행이 실제로 잠그고 커밋한다.
6. 점검에서 빈 달 채우기가 나오면 워크플로를 끈 채 보유를 유지하고 그 달 처리를 따로 결정한다.
7. 새 코드로 다시 돌아올 때 `PDS_HALT`를 지운다.

로컬 점검: `python tools/rollback_check.py --ref <커밋>` (종료 코드 0 통과, 2 수동 검토, 1 점검 실패).

### 9.3 Fail-closed가 지켜 주는 것과 아닌 것
- 지켜 주는 것: 잘못된 데이터·계산으로 공식 목표가 바뀌는 것, 기존 잠금이 바뀌는 것.
- 지켜 주지 못하는 것: 원작자 공식값 자체의 오류(원작자와 같으면 잠긴다), 사람이 승인한 수동 해제의 판단 오류, 저장소 쓰기 권한자의 직접 수정.

---

## 10. 정기 점검과 설정

### 10.1 매월
| 시점(KST) | 할 일 |
|---|---|
| 월말 다음 날 아침 | ⏳ 대기 시작 확인 |
| 확정 아침 | ✅ 확인 → 리밸런싱 |
| 확정 당일 | 월간 외부 백업과 매니페스트 1줄(12.2절) |
| 11일 아침 | 확정 안 됐으면 ⛔ 보류 → 보유 유지, 8장 검토 |
| 11일 점심 이후 | Actions → ops-audit 최신 실행 → 작업 요약의 ✅/⚠️/❔ 확인 |
| 아무 때나 | Settings → Applications에서 이 저장소에 쓰기 권한이 있는 앱 점검 |

### 10.2 최초 설정 체크리스트 (소유자)
2026-11-26 기준 상태다. 이후 변경은 [미확인]이므로 설정 후 `ops-audit`로 확인한다.

| # | 설정 | 위치 | 2026-11-26 |
|---|---|---|---|
| 1 | Telegram 시크릿 2개 + 시험(6장) | Settings → Secrets and variables → Actions | 미설정 |
| 2 | Actions 실패 이메일 | 계정 Settings → Notifications → Actions | 미확인 |
| 3 | Ruleset `main-protect`: Active, 기본 브랜치, Restrict deletions + Block force pushes, 우회 없음. PR 필수·상태 검사 필수는 켜지 않음(봇 커밋이 막힘) | Settings → Rules → Rulesets | 미설정 |
| 4 | 환경 `pds-manual-release`(8.2절) | Settings → Environments | 미설정 |
| 5 | Actions 기본 권한 "Read repository contents", PR 생성·승인 허용 끔, 허용 액션 제한, 포크 PR 승인 필요 | Settings → Actions → General | 미확인 |
| 6 | 임시 브랜치 삭제: `probe-token-permissions`, `reference-only-failsafe`, `fix-flag-scope`, `fix-lock-test-generalize`. G-07: main에 병합된 것은 에이전트 정리(③), `probe-token-permissions`는 소유자 결정(②) | Branches | 남아 있음 |
| 7 | `ops-audit` 수동 실행 → 모두 ✅ 확인 | Actions → ops-audit | – |
| 8 | 계정 2단계 인증, classic PAT 사용 안 함 | 계정 설정 | 미확인 |

5번 뒤에는 다음 운영 실행에서 봇 커밋이 정상인지 확인한다(① 9.5절 미확인 항목).

README 설치 3단계의 "Workflow permissions: Read and write"는 이 체크리스트와 다르다. 이 체크리스트(읽기 전용)를 따른다(③ 7장).

---

## 11. 기록 찾는 곳

| 알고 싶은 것 | 위치 |
|---|---|
| 지금 유효한 공식 목표 | 화면 Official, `docs/data/portfolio_latest.json` → `official` |
| 확정된 모든 달 | `docs/data/official_history.json` |
| 대기·불일치·보류·확정·해제 이력 | `docs/data/official_events.json` |
| 수동 해제 요청과 승인자 | `docs/data/manual_releases.json` |
| 최근 60회 실행 결과, 알림 대상, 중지 보고 | `docs/data/run_status.json`(`recent`, `notify`, `halt_report`) |
| 알림 전달 결과 | 실패: `run_status.json` `delivery`(추가 커밋, 다음 실행 전까지). 성공·건너뜀: 그 실행의 Telegram 단계 로그와 아티팩트 |
| 원작자 Adaptive 값과 공개·수정 이력 | `docs/data/reference_adaptive.json` |
| 한 실행의 전체 기록(로그·결과·승인 정보) | Actions → 해당 실행 → Artifacts `pds-lite-run-<실행 ID>`(90일) |
| 실행 요약(원작자 대조, action, DEFENSIVE 달) | Actions → 해당 실행 → Summary |
| 권한 점검 결과 | Actions → ops-audit → Summary |
| 과거 어느 시점의 데이터 | git 이력(`docs/data` 봇 커밋 `data: <시각>`) |
| 잠금 파일 외부 백업과 매니페스트 | GitHub 밖 보관 위치(12.2절) |
| 잠금 복구 기록 | `docs/data/lock_restores.json`, `official_events.json`의 `LOCK_RESTORED`(복구가 있었을 때만, 12.7절) |

---

## 12. 잠금 파일 백업과 복구

`docs/data/official_history.json`(공식 잠금)은 이 시스템에서 다시 만들 수 없는 유일한 기록이다. 이 장은 매월 외부 백업과, 잠금 파일이 손상·변경됐을 때의 **복구 절차**를 정한다. 복구는 일반 변경과 다른 별도 절차이며, 일반 PR에는 적용하지 않는다. 이 장의 복구 PR 규칙은 `tools/lock_guard.py`(CI `lock-guard`)가 그대로 검사하므로, 코드와 다르게 쓰지 않는다.

### 12.1 왜 별도 절차가 필요한가
- 현재 코드로 처음부터 다시 계산해도 지금의 이력과 같은 결과가 나오지 않는다(① 6.2절). **재계산은 복구가 아니다.**
- 파이프라인의 추가 전용 검사는 **한 실행 안에서** 기존 잠금이 바뀌는 것만 막는다. 사람이 커밋으로 바꾼 파일은 다음 실행이 새 기준으로 읽는다 [코드].
- PR이 `docs/data`를 바꾸면 CI `lock-guard`가 **실패(빨간 표시)로 알린다**(일반 PR은 변경이 한 줄이라도 실패). 다만 2026-12-16 현재 main 규칙(ruleset `main-protect`)은 삭제·강제 push만 막고 **필수 상태 검사가 없어서**, 빨간 PR도 병합 버튼으로 병합된다 [데이터: Rulesets API]. 병합을 막는 것은 사람의 확인이다(필수 검사 지정은 ② 저장소 설정, 소유자 판단). 검사가 아예 보지 못하는 것은 **이 검사를 거치지 않는 경로**다. 저장소 설정(브랜치 보호·권한)이 풀려 main에 직접 push되는 경우, 검사 자체를 끄는 변경 등이다. 이런 변경은 `ops-audit`가 "사람 커밋" 항목으로 알린다 [코드].
- 원본은 git 이력뿐이다. 이력이 덮어써지거나 저장소를 잃으면 외부 백업만 남는다.

### 12.2 월간 외부 백업

**언제**: ✅ 공식 확정 또는 🔓 수동 해제 알림을 받은 날. 알림 끝에 백업 체크리스트(대상 파일, 개월 수, 마지막 신호월, 전체 SHA-256, 데이터 커밋, 내려받기 링크)가 붙는다. 알림이 없었다면 매월 11일(마감 확인 뒤). 운영자 중지·복구 직후에도 1회.

**시스템이 해 주는 것과 못 하는 것**: `tools/lock_manifest.py`가 개월 수·범위·SHA-256·git blob을 계산해 알림, `run_status.json`의 `lock_manifest`, 작업 요약 "📦 잠금 백업", 월간 `ops-audit`에 보여 준다. **시스템은 외부 백업을 볼 수 없다.** `backup_due`는 "이번 실행이 새 잠금을 저장했다"는 뜻이지 백업 완료가 아니다. 외부 매니페스트 마지막 줄의 SHA-256이 현재 값과 다르면 백업이 필요하다.

**Telegram 자동 전송 (외부 보관의 기본 방법)**: 새 잠금이 저장돼 ✅·🔓 알림이 나가면, 바로 이어서 아래 4개 파일이 **같은 Telegram 대화에 문서로 자동 전송**된다 [코드: `tools/send_alert.py`]. 파일 이름은 `<파일>_<마지막 신호월>_<데이터 커밋 7자리>.json`, 설명에 개월 수·범위·그 파일의 SHA-256이 붙는다. 이 대화 기록이 외부 보관본이자 매니페스트다.
- 전송 응답이 정상이고 **Telegram이 저장했다고 답한 크기가 보낸 바이트 수와 같을 때만** 성공으로 본다. 하나라도 실패하면 알림을 "전달 실패"로 기록한다(`run_status.json`의 `delivery.error`가 `backup documents:`로 시작). 알림 글은 이미 받았어도 **다음 성공 실행이 그 새 잠금 알림과 파일 4개를 다시 보낸다**(그래서 글이 한 번 더 올 수 있다). 시간 초과는 파일당 25초, 한 파일에 2번 시도한다. 오류 기록에는 봇 토큰이 들어가지 않게 가린다(6.4절은 글 알림이 안 올 때의 안내다).
- 잠금 파일이 손상돼 읽을 수 없으면 보내지 않는다(백업하지 말고 12.3절).
- **대화를 지우지 않는다.** 이 대화를 지우거나 Telegram 계정을 잃으면 백업도 사라진다. 시스템은 Telegram이 파일을 계속 보관하는지는 확인할 수 없다.
- **지금 보내기(첫 백업, 복구 직후)**: Actions → `lock-backup` → Run workflow. 같은 4개 파일을 즉시 보낸다. 저장소에 아무것도 쓰지 않는다. 수동 실행이므로 ② 승인 대상이다.
- Telegram 설정이 없으면 이 방법은 동작하지 않는다(6.2절). 그때는 아래 수동 방법을 쓴다.

**무엇을**
| 파일 | 백업 | 이유 |
|---|---|---|
| `docs/data/official_history.json` | **필수** | 공식 잠금. 다시 만들 수 없음 |
| `docs/data/official_events.json` | 권장 | 감사 기록(추가 전용) |
| `docs/data/manual_releases.json` | 권장 | 수동 해제 기록(추가 전용) |
| `docs/data/reference_adaptive.json` | 권장 | 원작자 Adaptive 공개 시각 기록. 원작자가 값을 고치면 되찾을 수 없음 |
| `portfolio_latest.json`, `run_status.json`, `unrate_cache.csv` | 불필요 | 다음 실행이 다시 만든다 |

**어떻게 (수동 방법: Telegram을 쓰지 않을 때, 또는 두 번째 사본을 만들 때)**
1. 알림의 내려받기 링크(또는 GitHub → `docs/data/official_history.json` → History → 가장 위 `data: …` 커밋)로 그 커밋의 파일을 받는다.
   - 휴대폰: `https://raw.githubusercontent.com/74cf4xxtd8-dev/pds-lite-quant/<커밋>/docs/data/official_history.json`을 열어 저장한다(다른 파일은 경로만 바꿈).
   - PC: `git show <커밋>:docs/data/official_history.json > official_history_<마지막 신호월>_<커밋 7자리>.json`
2. GitHub 밖(개인 클라우드, 외장 저장장치 등)에 보관한다. 지난달 파일도 지우지 않는다.
3. SHA-256을 계산해 알림의 값과 같은지 본다. macOS `shasum -a 256 <파일>`, Linux `sha256sum <파일>`, Windows `certutil -hashfile <파일> SHA256`.
4. 직전 백업과 비교한다(12.5절 점검 스크립트). **빠진 달·내용이 다른 달이 없어야 하고**, 새로 있는 달은 이번에 잠긴 달뿐이어야 한다.
5. 백업 매니페스트(외부에 두는 표)에 한 줄 추가한다.

**백업 매니페스트 형식** (외부 보관, 한 줄 = 한 번의 백업)

| 백업일(KST) | 계기 | 개월 수 | 첫 신호월 | 마지막 신호월 | SHA-256 | git blob | 데이터 커밋 | 보관 파일 | 직전 대비 |
|---|---|---|---|---|---|---|---|---|---|
| (과거 기준) 2026-11-26 | 기준(초기) | 116 | 2017-03 | 2026-10 | `1750dd4adcc74ce5832193a8a87da73c1ab401d36b242dea3b4fe5a3510e709e` | `241dd18f8a453355d66fbbf7d42d624fa3aba667` | `88decb7` | official_history_2026-10_88decb7.json | – |
| (현재 기준) 2026-12-03 확정분 | ✅ 2026-11 신호월 확정 | 117 | 2017-03 | 2026-11 | `bb7004b15aeeb4bc1708fa4a16ae8123db09b2449ffdbcff2dde447bb46f7dda` | `a7da0e31e5c5eebbf38038b9fdec7cd3a14d5a0e` | `22ef014` | official_history_2026-11_22ef014.json | 2026-11 한 달 추가, 앞 116개월 바이트 동일 |

두 줄 모두 2026-12-15 main(`7c33c30`)에서 확인한 실제 값이다 [데이터]. 현재 기준 줄의 파일은 `22ef014`(봇 커밋)에서 생긴 뒤 바뀌지 않았고, 앞 116개월은 `88decb7` 버전과 바이트 단위로 같다. git blob은 `git hash-object <파일>` 값이며 GitHub API의 파일 SHA와 같다. **이 표는 형식 예시이며, 소유자의 실제 외부 매니페스트가 시작됐는지는 이 저장소에서 확인할 수 없다** [미확인].

### 12.3 복구가 필요한 상황
| 신호 | 확인 |
|---|---|
| 실행 실패 로그에 `official lock is append-only`, `duplicate signal months`, `not in signal-month order`, JSON 오류 | `run_status.json` `log_tail`, 실행 로그 |
| 화면 하단 원작자 Core 대조 개월 수가 매니페스트의 개월 수와 다르거나 불일치가 생김 | 화면, `validation` |
| 잠금 파일의 SHA-256이 매니페스트의 마지막 값과 다르고, 그 사이 정상 잠금(✅/🔓) 기록이 없음 | `python tools/lock_manifest.py`, 12.5절 스크립트 |
| 잠금 파일을 바꾼 커밋의 작성자가 `github-actions[bot]`이 아님 | `git log --format='%h %an %ad %s' -- docs/data/official_history.json`, `ops-audit`의 사람 커밋 항목 |
| 저장소 이력이 덮어써짐·삭제됨 | GitHub 화면, `ops-audit` |

위 신호가 없는데 "결정이 마음에 들지 않아서" 잠금을 바꾸는 것은 복구가 아니다. 잠긴 결정은 바꾸지 않는다(③ 6장).

### 12.4 복구 절차

복구는 **복구 ID**(`RESTORE-YYYYMMDD-N`) 하나로 처음부터 끝까지 추적한다. 복구 PR은 실자금 목표에 닿는 운영 데이터를 바꾸므로 CLAUDE.md 결재 범위 ②(소유자 승인)다. 에이전트는 PR 준비·검증까지 하고, 승인·병합은 소유자가 한다.

| 단계 | 할 일 |
|---|---|
| R0 중지 | `PDS_HALT=1`(Settings → Variables), 7.3절 절차로 다른 실행 0건 확인. 매매하지 않는다. 필요하면 update-portfolio 워크플로도 끈다(Disable). **`lock-guard`는 이 변수가 켜져 있어야 통과한다** |
| R1 원인 기록 | 언제 무엇이 바뀌었는지(나쁜 커밋, 손상 내용, 발견 경로)를 적는다 |
| R2 복구원 선택 | 이상이 생기기 직전의 **가장 최근 정상 버전**의 커밋(40자 SHA). 그 파일을 마지막으로 쓴 커밋의 작성자가 `github-actions[bot]`이고, 대상 브랜치 이력에 있어야 한다. 그 SHA-256이 매니페스트 어느 줄과 같은지 대조한다(없으면 그 사실과 사유를 기록) |
| R3 비교 | 복구 전 파일(현재 main)과 복구본을 12.5절 스크립트로 비교해 결과를 저장한다 |
| R4 복구 브랜치 | `restore/<복구 ID>` 브랜치에서 `git checkout <정상 커밋> -- docs/data/official_history.json`. 감사·해제·참고 원장이 같이 손상됐으면 같은 방식으로 함께 복구(복구 가능 파일은 `official_history.json`, `official_events.json`, `manual_releases.json`, `reference_adaptive.json`뿐) |
| R5 복구 기록 | `docs/data/lock_restores.json`에 복구 기록 1건 추가(파이프라인과 같은 JSON 형식, 12.7절), `docs/data/official_events.json` 끝에 `LOCK_RESTORED` 사건 1건 추가 |
| R6 검증 | 12.5절 V1~V8을 통과하고 결과를 PR 본문에 남긴다 |
| R7 복구 PR·승인 | 12.6절 규칙의 Draft PR. 아래 CI 승인 단계(보호 환경 `pds-lock-restore`)에서 소유자가 승인 → 병합 |
| R8 재개 | `PDS_HALT` 삭제(워크플로를 껐으면 켬) → Run workflow를 기본값으로 1회 실행 → 원작자 Core 대조 N/N(N = 복구본 개월 수), 신규 잠금 예상대로, action 확인 → 정상 운영 |
| R9 백업 | 복구된 파일로 외부 백업과 매니페스트 1줄(계기: "복구 후", 복구 ID) 추가 |

복구본 선택 원칙: 이상이 생긴 뒤에 **정상적으로 잠긴 달**(✅/🔓 알림과 감사 기록이 있는 달)이 있다면, 그 달을 잃지 않는 버전을 고른다. 그런 버전이 없으면 그 달은 "복구 불가"로 기록하고 빈 달로 둔다. **재계산으로 채우지 않는다.**

**git 이력이 없을 때(외부 백업으로만 복구) — 12.4-B**: `lock-guard`는 복구원 종류가 `git`이 아니면 실패한다("외부 백업 복구는 CI가 검증할 수 없다") [코드]. 이때 `lock-guard`는 이 항목에서 **바로 검사를 끝낸다** [코드: `_restore`의 `kind` 검사 뒤 `return`]. 그 뒤의 검사(복구본 구조, 기록의 전후 SHA-256, `LOCK_RESTORED` 1건, `PDS_HALT` 중인지, 보호 환경 승인자·복구 ID 코멘트)는 **하나도 돌지 않는다.** 그래서 아래 절차는 사람이 모든 대조를 직접 하고 기록으로 남긴다(B5-확인 목록). 코드로 이 경로를 검증하는 방법은 12.10절에 제안으로만 있고 구현돼 있지 않다.

먼저 어느 경우인지 가른다.

| 상황 | 외부 백업 위치 | 할 일 |
|---|---|---|
| ① 저장소는 있고 이력만 덮어써졌거나 잠금 파일이 손상됨. 정상 버전을 쓴 봇 커밋을 이력(또는 GitHub의 이전 상태)에서 못 찾음 | Telegram 대화(12.2절 자동 전송본) | 아래 B1~B7 |
| ② 저장소를 잃음(삭제·계정 문제) | 같음 | 아래 **B-②** 순서. 새 저장소에는 복구 PR을 받을 main·CI가 아직 없으므로 B5~B6(복구 브랜치·PR) 대신 첫 커밋에 복구본을 넣는다 |

공통 전제: **복구본 파일은 Telegram에서 받은 파일 그대로**여야 한다(편집·재저장·줄바꿈 변환 금지). 파일 이름과 설명(개월 수, 마지막 신호월, 데이터 커밋, SHA-256)이 함께 있는 전송본 중에서 고른다.

**정상 전송본 고르는 기준**: "**그보다 먼저 온 모든 전송본의 파일 내용이 이 파일의 앞부분과 바이트 일치하는**(12.5절 스크립트의 '앞부분 바이트 일치 True', '빠진 달 []', '내용이 다른 달 []') 가장 최근 전송본". 해시끼리는 앞부분을 비교할 수 없으므로 반드시 파일 내용으로 비교한다. 이 기준이 필요한 이유: 잠금 파일이 손상된 뒤에도 읽히기만 하면 다음 새 잠금 때 손상본이 그대로 전송된다 [코드: `send_backup_documents`]. 그런 전송본은 이전 전송본과 앞부분이 어긋나므로 이 기준에서 걸러진다. 어긋나기 시작한 전송본 직전 것을 쓰고, 그 뒤 정상적으로 잠긴 달이 있었다면 그 달은 "복구 불가"로 기록한다.

| 단계 | 할 일 |
|---|---|
| B1 중지 | R0과 같다. `PDS_HALT=1`, 다른 실행 0건, 필요하면 update-portfolio를 Disable. 저장소를 새로 만든 경우에는 **Secrets·Variables를 넣기 전에** `PDS_HALT=1`부터 넣는다(켜진 채로 실행되지 않게) |
| B2 복구본 선택 | Telegram 대화에서 `official_history_<마지막 신호월>_<커밋>.json`을 받는다. 매뉴얼 12.2절 매니페스트나 알림 글의 SHA-256과 **파일의 실제 SHA-256**(12.2절 계산법)이 같은지 본다. 다르면 쓰지 않는다(전송·저장 중 변경). 같은 시점의 `official_events.json`, `manual_releases.json`, `reference_adaptive.json`도 같은 방식으로 받는다 |
| B3 구조 검증 | 12.5절 스크립트로 읽힘·정렬·중복 없음·비중 합 1, 개월 수와 마지막 신호월이 전송 설명과 같은지 확인한다. 기준 파일(현재 손상본)이 있으면 같은 스크립트로 전후 비교를 저장한다 |
| B4 교차 확인 | 가능하면 **두 번째 출처와 대조**한다: 직전 달 전송본(앞부분 바이트 일치), 소유자 PC의 이전 사본, 원작자 공개값과의 대조. 실데이터 시험 `test_live_committed_lock_equals_author_v15_publication`(잠긴 v1.5 116개월 = 원작자 v1.5 공개물)과 원작자 Core 대조가 복구 PR의 CI live 잡에서 그대로 돈다(B6의 PR 화면에서 결과 확인). 두 출처가 어긋나면 중단하고 소유자에게 알린다 |
| B5 복구 브랜치 | `restore/<복구 ID>`에서 받은 파일로 해당 `docs/data` 파일을 교체한다. `docs/data/lock_restores.json`에 복구 기록 1건(`source.kind`는 `external`, 파일 이름·SHA-256·전송 시각·대조한 출처 포함)과 `official_events.json`에 `LOCK_RESTORED` 1건을 추가한다(12.7절 형식, 해시는 직접 계산). 이어서 아래 **B5-확인 목록**을 사람이 모두 확인하고 결과를 PR 본문에 적는다 |
| B6 승인 | **`lock-guard`는 `external`에서 실패하므로 이 PR은 자동 검사가 빨갛게 나온다.** 필수 상태 검사가 없는 현재 설정에서는 빨간 채로도 병합 버튼이 눌린다(12.1절). 그러므로 막는 것은 사람이다: **소유자의 명시 승인**(②) 없이는 병합하지 않는다. PR 본문에 "lock-guard 실패는 외부 복구 때문(예상됨), 사유, B2·B3·B4 결과, B5-확인 목록 결과"를 그대로 적고, 소유자는 그 PR에 복구 ID가 든 승인 코멘트를 남긴 뒤 병합한다. 보호 환경 `pds-lock-restore` 승인은 이 경로에서 `lock-guard`가 확인하지 않으므로 그것만으로는 승인 근거가 되지 않는다. 만약 그 사이 `tests`가 필수 검사로 지정돼 있다면, 병합하려면 그 설정을 잠시 바꿔야 하며 이것도 ② 승인이다(병합 뒤 즉시 되돌리고 기록) |
| B7 재개 | R8, R9와 같다(`PDS_HALT` 해제 → 1회 실행 → 원작자 Core 대조 N/N → 복구 후 백업) |

**B5-확인 목록** (`lock-guard`가 대신 보지 않으므로 사람이 전부 확인)
1. `PDS_HALT`가 켜져 있고 다른 실행이 0건이다(V8).
2. 12.5절 스크립트로 복구본 구조: 읽힘·정렬·중복 없음·비중 합 1(V5), 개월 수·마지막 신호월이 전송 설명과 같음(V4).
3. 복구본 SHA-256 = 전송 설명의 SHA-256 = 복구 기록 `after`·`external_backup.sha256`(V3).
4. 복구 기록의 `before` SHA-256 = 복구 전(손상본) 파일의 실제 값.
5. `lock_restores.json`·`official_events.json`이 파이프라인 형식이다: `python3 -c "import json,sys;p=sys.argv[1];b=open(p,'rb').read();print(b==json.dumps(json.loads(b),ensure_ascii=False,indent=1).encode('utf-8'))" <파일>`이 `True`.
6. `official_events.json`은 기존 사건 그대로 + 끝에 `LOCK_RESTORED` 1건(`signal_month` = 복구본 마지막 신호월, `detail`에 복구 ID).
7. PR의 변경 파일이 복구 대상 + `lock_restores.json` + `official_events.json`뿐이다.

**B-② 저장소를 잃었을 때의 순서**
1. 새 저장소를 만들고(비공개로 시작해도 된다), 코드를 되살린다(소유자 PC 사본 등). 이 단계에서는 Actions를 **끈 채로** 둔다(Settings → Actions → Disable).
2. Variables에 `PDS_HALT=1`을 **가장 먼저** 넣는다. 그다음 나머지 Secrets·Variables·Environments(`pds-manual-release`·`pds-lock-restore`)·Pages·권한을 10.2절 체크리스트로 설정한다.
3. B2~B4로 고른 전송본 4개를 그대로 `docs/data/`에 넣고, `lock_restores.json`(`source.kind` `external`)과 `LOCK_RESTORED` 사건을 추가해 **하나의 커밋**(메시지에 복구 ID)으로 main에 올린다. 비교할 main이 없으므로 복구 PR·`lock-guard`는 없다. B5-확인 목록(7번 제외)을 그 커밋 기준으로 확인해 기록한다.
4. main 규칙(삭제·강제 push 금지)을 다시 만든다(② 저장소 설정). 소유자가 기록과 확인 결과를 보고 명시 승인한 뒤 Actions를 켜고 B7로 재개한다.

**하지 말 것(12.4-B)**: Telegram 파일을 열어 내용을 고치거나 다른 형식으로 저장하기, 한 달만 골라 손으로 붙이기, 재계산으로 빈 달 채우기, SHA-256 대조 없이 쓰기.

**알려진 한계**: 외부 백업은 새 잠금이 저장된 시점의 사본이다. 그 뒤에 잠긴 달이 있었는데 전송이 실패했다면 그 달은 빠져 있을 수 있다(그 달은 "복구 불가"로 기록하고 빈 달로 둔다. 12.4절 원칙). Telegram 대화가 사라졌으면 이 절차를 쓸 수 없다. 그래서 소유자 PC에도 가끔 사본을 두는 것이 안전하다(선택).


### 12.5 복구 검증 (V1~V8, 전부 통과해야 병합)

| # | 검증 | 방법 | 통과 기준 |
|---|---|---|---|
| V1 | 복구원 커밋 | `git merge-base --is-ancestor <정상 커밋> origin/main` / `git log -1 --format=%an <정상 커밋> -- docs/data/official_history.json` | main 이력에 있고, 그 파일을 마지막으로 쓴 것이 `github-actions[bot]` (CI가 확인) |
| V2 | 복구본 = 복구원 | `git diff --quiet <정상 커밋> -- docs/data/official_history.json` | 차이 없음(종료 코드 0) (CI가 확인) |
| V3 | SHA-256 | 복구본, 외부 백업 파일, 복구 기록 `external_backup.sha256`, 매니페스트 해당 줄 | 모두 같음 (기록과 복구본은 CI가 확인, 매니페스트는 사람) |
| V4 | 개월 수·마지막 신호월 | 12.5절 스크립트 | 매니페스트 해당 줄과 같음 (기록은 CI가 확인) |
| V5 | 구조 | 12.5절 스크립트 | JSON 정상, 신호월 정렬·중복 없음, 모든 달 core·adaptive 합 1 (CI가 확인) |
| V6 | 전후 비교 | 12.5절 스크립트(복구 전 → 복구본) | 빠진 달·다른 달·새 달 목록이 R1 원인 기록과 맞고, 정상 잠금 달을 잃지 않음. **CI는 기록과 계산이 같은지만 보며, 정상 달을 잃었는지는 사람이 본다** |
| V7 | CI | PR의 `tests`(offline + live, `lock-guard`) | 통과. 실데이터 원작자 Core 대조 N/N |
| V8 | 운영 중지 | `lock-guard`의 `PDS_HALT` 항목 | 중지 값 (CI가 확인) |

CI의 `lock-guard` 결과표(작업 요약)가 모두 ✅여도 V3의 매니페스트 대조와 V6의 "정상 달을 잃지 않음"은 사람이 확인해야 한다.

**점검 스크립트** (PC에서 `lock_compare.py`로 저장, `python3 lock_compare.py <기준 파일> <대상 파일>`. 월간 백업에서는 기준 = 직전 백업, 대상 = 새 백업. 복구에서는 기준 = 복구 전 파일, 대상 = 복구본)

```python
import hashlib, json, sys

def info(path):
    b = open(path, "rb").read()
    out = {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
    try:
        h = json.loads(b)
        sms = [d["signal_month"] for d in h]
        out.update(months=len(h), first=sms[0], last=sms[-1],
                   ordered_unique=sms == sorted(set(sms)),
                   weights_ok=all(abs(sum(d[k].values()) - 1) < 1e-8 for d in h for k in ("core", "adaptive")))
    except Exception as e:  # noqa: BLE001
        h, out["error"] = None, f"{type(e).__name__}: {e}"[:120]
    return b, h, out

canon = lambda d: json.dumps(d, sort_keys=True, ensure_ascii=False)  # noqa: E731
b0, h0, i0 = info(sys.argv[1])
b1, h1, i1 = info(sys.argv[2])
print("기준:", i0)
print("대상:", i1)
if h0 is not None and h1 is not None:
    a = {d["signal_month"]: canon(d) for d in h0}
    b = {d["signal_month"]: canon(d) for d in h1}
    print("대상에서 빠진 달:", sorted(set(a) - set(b)))
    print("대상에 새로 있는 달:", sorted(set(b) - set(a)))
    print("내용이 다른 달:", sorted(m for m in a if m in b and a[m] != b[m]))
    print("기준이 대상의 앞부분과 바이트 일치:", b1 == b0 or b1.startswith(b0[:-2]))
```

정상 월간 백업이면 "빠진 달 []", "내용이 다른 달 []", "앞부분 일치 True", 새로 있는 달은 이번에 잠긴 달뿐이다.

### 12.6 복구 PR 규칙과 승인 (`tools/lock_guard.py`가 검사하는 것)
- 브랜치 `restore/<복구 ID>`, 제목 `[LOCK-RESTORE] <복구 ID>`, 라벨 `lock-restore`(처음 한 번 만든다), **Draft**로 연다. 브랜치 이름이 복구 ID와 다르면 실패한다.
- **바꿀 수 있는 파일은 복구 대상 `docs/data` 파일, `docs/data/lock_restores.json`(1건 추가), `docs/data/official_events.json`(끝에 1건 추가)뿐이다.** 코드·워크플로·테스트·문서 변경을 같이 넣지 않는다.
- 복구본은 복구원 커밋의 파일과 **바이트 단위로 같아야** 한다. `official_events.json`은 복구원 버전 + `LOCK_RESTORED` 1건이어야 한다.
- PR 본문에 R1 원인, R2 복구원, R3 비교 결과(스크립트 출력 그대로), V1~V8 결과를 적는다.
- **승인은 GitHub 보호 환경이 기록한다.** `tests`의 `restore-gate` 작업이 환경 `pds-lock-restore`를 쓰며, 승인자가 **Review deployments**에서 승인할 때 코멘트에 **복구 ID**를 적는다. `lock-guard`는 다음을 모두 확인한다 [코드].
  - 환경에 필수 검토자가 있고 "관리자 우회"가 꺼져 있다.
  - 이 실행의 승인자가 복구 기록 `approval.approver`와 같고, 승인 코멘트에 복구 ID가 있으며, 승인자 권한이 admin이다.
  - 복구 기록의 `approval.statement`에도 복구 ID가 있다.
- 1인 저장소에서 승인은 수동 해제와 같은 **본인 재확인**이다(PR 작성자와 승인자가 같으면 `self-confirmation`으로 표시됨). 별도 검토자가 승인하면 `independent`로 표시된다.
- **사전 설정(최초 1회, 소유자)**: Settings → Environments → New environment `pds-lock-restore`. Required reviewers: 소유자 계정. Prevent self-review: 혼자 쓸 때는 끔. "Allow administrators to bypass": **끔**. 8.2절과 같은 방식이다. 환경이 없거나 검토자가 없으면 복구 PR은 항상 실패한다(안전 쪽). 이 환경의 설정 여부는 `ops-audit`가 확인해 보여 준다. 이 저장소에서 지금 설정돼 있는지는 확인하지 못했다 [미확인].
- 병합은 `PDS_HALT`가 걸린 상태에서만 한다.

### 12.7 복구 기록 형식
둘 다 복구 PR 안에서 추가한다. 파일은 파이프라인이 기록 파일을 쓰는 방식(`json.dumps(…, ensure_ascii=False, indent=1)`)과 **같은 바이트 형식**이어야 한다. 다르면 `lock-guard`가 실패한다 [코드].

**① `docs/data/lock_restores.json`** (새 파일, 추가 전용 목록, 복구 1건 = 1항목. 아래는 형식 예시)
```json
[
 {
  "restore_id": "RESTORE-20261220-1",
  "incident": "원인 요약(R1)",
  "detected_by": "실행 실패 로그 / 매니페스트 불일치 / …",
  "files": ["docs/data/official_history.json"],
  "source": {"kind": "git", "commit": "<정상 커밋 40자 SHA>"},
  "before": {"docs/data/official_history.json": {"sha256": "<복구 전>"}},
  "after":  {"docs/data/official_history.json": {"sha256": "<복구본>"}},
  "lock": {
   "before": {"readable": true, "months": 117, "last": "2026-11"},
   "after": {"months": 117, "last": "2026-11"},
   "diff": {"removed": [], "added": [], "changed": ["2026-05"]}
  },
  "external_backup": {"file": "official_history_2026-11_22ef014.json", "sha256": "<복구본과 같은 값>"},
  "approval": {"approver": "<GitHub 계정>", "statement": "LOCK-RESTORE 승인 RESTORE-20261220-1"}
 }
]
```
`before`·`after`의 SHA-256, `lock`의 개월 수·마지막 신호월·전후 비교는 CI가 git에서 다시 계산해 기록과 대조한다. 기록에 적은 값이 하나라도 다르면 실패한다.

**② `docs/data/official_events.json`** 끝에 사건 1건
```json
{"signal_month": "<복구본의 마지막 신호월>", "event": "LOCK_RESTORED", "at_utc": "<UTC>",
 "detail": "<복구 ID>: official_history.json <- <정상 커밋 7자리> …"}
```
- `signal_month`는 복구본 잠금의 마지막 신호월과 같아야 하고, `detail`에 복구 ID가 있어야 한다. `signal_month`와 `event` 키는 파이프라인이 모든 사건에서 읽는다 [코드].
- 파이프라인은 `lock_restores.json`을 읽지 않는다. 기존 항목을 바꾸지 않고 추가만 한다.
- 복구 뒤 재개 실행(R8)의 URL과 결과는 PR 코멘트와 매니페스트 "복구 후" 줄에 남긴다.

### 12.8 하지 말 것
- 잠금 파일을 지우고 파이프라인을 다시 돌려 재생성하기(다른 이력이 만들어진다).
- 파일을 직접 편집하거나 main에 바로 push하기.
- 복구 PR에 다른 변경 섞기.
- `PDS_HALT` 없이 복구 PR 병합하기(병합 전후 실행이 손상된 파일 위에서 새 달을 잠글 수 있다).
- CI 통과만 보고 복구가 맞다고 판단하기(12.5절의 사람 확인 항목).

### 12.9 일반 변경과 복구의 구분 (요약)
| | 일반 PR | 복구 PR |
|---|---|---|
| `docs/data` | **바꾸지 않는다**(바꾸면 `lock-guard` 실패) | 복구 대상만 복구원과 바이트 동일하게 되돌림 + 복구 기록 추가 |
| 운영 상태 | 정상 운영 중 가능 | `PDS_HALT` 중에만 |
| 검증 | CI | CI `lock-guard` 복구 검사 + 사람이 보는 V3·V6 |
| 승인 | 소유자 승인 후 병합 | 보호 환경 `pds-lock-restore` 승인(코멘트에 복구 ID) + 복구 기록 |

### 12.10 제안(미구현): 외부 백업 복구를 코드로 검증하기
12.4-B는 자동 검사 없이 사람이 대조한다. 다음 두 가지를 구현하면 이 경로도 CI가 같은 엄격함으로 확인할 수 있다. **지금은 구현돼 있지 않고, 별도 PR·② 승인·독립 검토가 필요하다.**
1. `lock_guard.py`가 `source.kind == "external"`에서 바로 끝내지 않고 B5-확인 목록 1~7을 그대로 검사하며, 복구 기록의 외부 파일 SHA-256이 복구본과 같고, 앞 N개월이 **기록에 적은 직전 정상 SHA-256의 앞부분과 바이트 일치**하며, 두 번째 출처(직전 전송본 SHA-256)가 기록돼 있을 때만 통과시킨다.
2. 월간 알림에 "직전 SHA-256"을 함께 적어(`lock_manifest`에 이미 있는 값) 대조 근거를 대화 기록 안에서 이어지게 한다.
