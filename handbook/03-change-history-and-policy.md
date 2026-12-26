# ③ PDS-Lite 변경 이력 및 운영 정책서

- 기준: main `e6b1822`(PR #4 병합, 2026-11-27). 운영 데이터(`docs/data`)는 `4c747f3`과 같다.
- 근거 표기와 용어는 [handbook/README.md](README.md)를 따른다.
- 설계 근거 문서(프로젝트 문서, 저장소 밖): `reference_only_변경검토서.md`(PR #1·#2 검토·병합 기록), `PDS_역추적_결과.md`, `Adaptive_원작자_역추적_보고서.md`, `Adaptive_운용적용_권고안.md`. 이 문서와 그 문서들이 다르면 **현재 main의 구현을 기준으로 이 문서가 맞다.** 차이는 7장에 적었다.

---

## 1. 변경 이력

시각은 UTC다(괄호는 KST). [데이터: git 이력]

| 날짜 | 커밋 | 작성 | 내용 |
|---|---|---|---|
| 2026-11-25 15:29 (11-26 00:29) | `29669bc` | 소유자 | **v1.0** 최초: 파이프라인, 모바일 대시보드, 예약 워크플로, `test_equivalence.py` |
| 15:32 | `d5ecbd1` | 소유자 | 엔진 변경 시 실행, `run_status.json` 기록 |
| 15:37 | `96cb07d` | 소유자 | 실업률 FRED → BLS → 캐시 대체 |
| 15:41 | `4145341` | 소유자 | FAA 변형 선택 + 원작자 Core 일치율 진단 |
| 15:43 | `6e9c53b` | 소유자 | FAA 기본값 `legacy_v011`(116/116), **잠금을 비우고 재계산** |
| 15:57 | `6da69b6` | 소유자 | 재계산 트리거 |
| 15:59 | `88decb7` | 봇 | **현재 116개월 잠금 생성**(v1.0, `ENGINE_VERSION` 1.0.0, `ADAPTIVE_MODE` 기본 `reference_then_proxy`) |
| 2026-11-25 22:01 ~ 11-26 09:49 | `de4049d` … `f0ea19d` (9개) | Claude(검토 브랜치 `reference-only-failsafe`) | PR #1 작업 |
| 2026-11-26 10:03 (19:03) | `7b26d21` | 소유자 병합 | **PR #1 병합**(`ENGINE_VERSION` 1.1.0) |
| 10:05 | `a847bfa` | 봇 | 병합 직후 자동 실행. 신규 잠금 0 |
| 10:50 ~ 11:15 | `9edca03`, `77f27fb`, `55660cd` | Claude(브랜치 `fix-flag-scope`) | PR #2 작업 |
| 11:48 (20:48) | `00521d2` | 소유자 병합 | **PR #2 병합** |
| 11:50 | `4c747f3` | 봇 | 병합 직후 자동 실행. 신규 잠금 0 (이 문서의 운영 데이터 기준) |
| 13:05 (22:05) | `007d22e` | Claude(브랜치 `fix-lock-test-generalize`) | PR #4 작업 |
| 23:04 (11-27 08:04) | `e6b1822` | 소유자 승인 병합 | **PR #4 병합**(테스트만. update-portfolio 자동 실행 없음, Pages 재배포만) |
| 2026-11-29 11:55 (20:55) | `cc24f0c` | 소유자 승인 병합 | **PR #9 병합**: IRP 계좌별 대응표(3.4절), `ENGINE_VERSION` 1.2.0. 커밋 `8f140f2`·`0d78ede`는 로컬 Claude Code 작성, 소유자 PC 로그인 문제로 Claude.ai 세션이 같은 커밋을 push |
| 11:55 (20:55) | `6eada55` | 봇 | push 트리거 재계산: `portfolio_latest.json`에 `irp_accounts` 추가. `official_history.json` blob `241dd18` 그대로 |
| 2026-11-29 21:53 (11-30 06:53) | `1247a95` | 소유자 승인 병합 | **PR #10 병합**: 에이전트용 운영 헌장 `CLAUDE.md`, handbook ③ 결재 범위 연결, README 링크(문서만. update-portfolio 자동 실행 없음, Pages 재배포만). 잠금 파일 blob 불변 |
| 2026-11-30 | – | 소유자 | 병합된 원격 브랜치 `feat/irp-per-account`, `docs/operating-charter` 삭제(GitHub 화면. Claude 세션의 브랜치 삭제 요청은 프록시가 거부) |
| 2026-12-02 08:47 (17:47) | – | 원작자 | slackquant-research `c8e2747`: PDS·ADAA 이력 파일을 **PDS v2.0 정의**로 교체(PDS 문서 v2.0, 12-01). PDS-Lite 정기 실행(12-02 17:51 UTC `45102a6`)에서 원작자 이력 일치 116/116 → 0/114, 11월 신호 `OFFICIAL_PENDING`(Core 차이 0.0136) |
| 2026-12-03 | `8735f41`…`3bee972` (4개) | Claude(브랜치 `feat/core-v2`) | **Core 정의 v2.0 대응**(3.5절), `ENGINE_VERSION` 1.3.0. 소유자 A안 승인(12-03) |
| 2026-12-03 | `16b90c0` | 소유자 승인 병합 | **PR #11 병합**(Core v2.0). push 트리거 실행 |
| 2026-12-03 04:06 (13:06) | `22ef014` | 봇 | **첫 v2.0 실시간 잠금**: 신호 2026-11 → 보유 2026-12 OFFICIAL(F2R·TFAA 공식, 원작자 대조 115/115), `origin` LIVE. 잠금 117개월, 기존 116개월 바이트 불변 |
| 2026-12-03 | `c8c759a` (PR #12) | Claude(브랜치 `fix/lock-backup-real-link-test`) | 117번째 잠금 뒤 실패하던 `test_the_real_link_form_is_accepted`를 커밋 `88decb7` 시점 파일(앞 116개 항목) 기준으로 수정. 테스트만 바뀜 |
| 2026-12-05 | `c449e3e` | 소유자 승인 병합(D-P0, 12-03 총괄PM 경유) | **PR #12 병합**. 테스트 파일만 바뀜. 잠금 파일 바이트 불변(sha256 `bb7004b1…`), main에서 237 passed·11 skipped |
| 2026-12-05 | PR #13 | 소유자 승인 병합(D-P6, 12-05 23:29 KST), 작성 Claude(브랜치 `docs/pm-concept-setup`) | 개념서 `Concept.md`, `ToDo.md`, 사업관리 문서 `pm/`(PM-01~14, 결정 기록, 상태 파일), 로컬 설치·실행 스크립트(`setup.*`, `run.*`, `.gitattributes`), ② 5.1 계좌별 주문 방법. 파이프라인·워크플로·`docs/data` 변경 없음 |
| 2026-12-06 | PR #17 | 소유자 승인 병합(D-P7, 12-05 23:57 KST, 총괄PM 경유), 작성 Claude(브랜치 `docs/g04-block-schedule`) | G-04 일정 조정(12월 실행 기록 12-07, 로컬 설치 확인 12-10)과 D-P2·D-P4·D-P5 결정 기록. 문서만 바뀜 |
| 2026-12-06 | PR #21 `40a2282` | 소유자 승인 병합(12-06), 작성 Claude(브랜치 `docs/g07-approval-layers`), 소유자 결정 G-07(이슈 #20) | **결재 범위 3층(G-07)·금융 판단 위임(G-05)**, 소유자 창구 = 총괄PM, `CLAUDE.md`·handbook ③ 5.1·2장, PM-02·06·07·08·11·13·14, `Concept.md` 7장 |
| 2026-12-10 | PR #25 `f52aed2` | 소유자 승인 진행(12-10 22:00 KST), 병합 승인 12-10 23:01, 작성 Claude(브랜치 `fix/save-json-lf`) | **`save_json`을 바이트 쓰기로** 바꿔 Windows에서도 LF로 쓴다(Linux 출력 바이트 불변). `setup.ps1`·`run.ps1`에 프로세스 한정 `PYTHONUTF8=1`. Windows 알려진 실패 6건 → 1건으로 문구 정정. 새 테스트 `tests/test_save_json_bytes.py` |
| 2026-12-11 | (이 PR) | 작성 Claude(브랜치 `fix/windows-test-harness`), 소유자 PC 실측 12-10·12-11 | Windows 로컬 실패 4건 중 3건 수정. **`tools/lock_manifest.py` `--verify-link`가 링크 경로를 `str(LOCK)`으로 만들어 Windows에서 역슬래시가 들어가 `bad_url`** → `LOCK.as_posix()`(Linux 출력 불변). `tests/_harness.py` 임시 폴더를 `tempfile.gettempdir()`로(Windows에 `/tmp` 없음). 새 테스트 `tests/test_link_path_posix.py`. 남은 Windows 실패는 `test_network_failure_is_unknown` 1건(닫힌 포트 연결이 Windows에서 timeout으로 분류, 두 결과 모두 ok=None)으로 수용 |
| 2026-12-15 | (이 PR) | 작성 Claude(브랜치 `feat/tfaa-unavailable-alert`) | **`TFAA_UNAVAILABLE` 지속 알림**(WBS 10.1, I-07). 성공한 실행마다 TFAA 수신 실패 여부를 `run_status.json` `recent`에 기록하고, 실패가 끊김 없이 45시간 이상 이어지면 Telegram 알림 1회(`TFAA_UNAVAILABLE_PERSISTENT`), 다시 읽히면 회복 알림 1회. 알림만 하며 잠금·목표 비중은 바꾸지 않는다. `run_pipeline.write_run_result`가 `flags`(TFAA 항목만)를 `run_result.json`에 추가(운영 데이터 아님). 실행 간격은 예약(28~10일 매일, 그 밖에는 금요일)을 따르므로 월중에는 다음 금요일 실행에서 알려질 수 있다. 새 테스트 `tests/test_tfaa_persistence.py`. 독립 검토 대상 |
| 2026-12-15 | PR #33 | 작성 Claude(브랜치 `fix/live-test-unusable-author-workbook`) | **실데이터 테스트가 비교할 수 없는 원작자 워크북을 다루도록** 수정. PR #32 병합 뒤 원작자 워크북이 V3.0(DBC→PDBC·USDU)이라 `fetch_reference_workbook()`이 `None`을 돌려주고, `test_live_new_code_on_the_committed_lock`이 `KeyError: 'definition'`으로 실패했다. 이제 (1) v2.0 정의 일치 검사(≥115개월 전부 일치)는 원작자 v2.0 마지막 판 고정 사본(slackquant-research `57caa8b`, sha256 검사)과 오늘 실데이터로 **항상** 실행, (2) 현재 워크북이 쓸 수 있으면 기존 검사 그대로, (3) 쓸 수 없으면 원본을 직접 받아 사유가 알려진 것(Model identity `ADAA_INTEGRATED_USD_V3_0`, 빠진 열 DBC뿐)일 때만 통과하고, 그때도 `REFERENCE_UNAVAILABLE` 보고·신규 잠금 없음·잠금 바이트 동일·직전 공식 유지를 확인. 다음 달 최종 확인 시각(2026-12 신호월이면 2027-01-10 22:00 UTC)이 지나도 그 상태면 실패(보류가 조용히 길어지지 않게). 다운로드 실패·다른 사유는 실패. 테스트·문서만 바뀜(`run_pipeline.py`·`docs/data` 변경 없음). V3.0 대응 자체는 별도 작업 |
| 2026-12-15 | (이 PR) | 작성 Claude(브랜치 `feat/author-v3-bridge`), 총괄PM 요청 | **원작자 V3 연결 대조**(3.6절). 원작자 워크북 `ADAA_INTEGRATED_USD_V3_0`(PDBC·USDU)을 역산한 관계로 우리 V2 Core와 대조해 1월 잠금의 원작자 대조를 되살린다. 매매 목표는 V2 그대로. `normalize_reference_workbook`·`v3_bridge`·`core_vs_author`, 새 테스트 `tests/test_author_v3_bridge.py`. 독립 검토 대상 |
| 2026-12-15 | (이 PR) | 작성 Claude(브랜치 `feat/v3-shadow-engine`), 총괄PM 요청 | **V3 그림자 계산(정보용)**(3.7절). 우리 V2 슬리브 + 시세로 계산한 DF(Defense First)로 원작자 V3 Core를 다시 계산해 `validation.v3_shadow`에 싣는다. 잠금·목표·플래그·원작자 대조에는 쓰지 않는다. PDBC·USDU는 별도 내려받기(`fetch_v3_extra_prices`, 실패 = 그림자 없음). `V3_SHADOW=off`로 끔. 새 테스트 `tests/test_v3_shadow.py`, 실데이터 `test_live_v3_shadow_matches_author_v3` |
| 2026-12-15 | (이 PR) | 작성 Claude(브랜치 `docs/lock-restore-manual-ch12`) | **② 매뉴얼 12장(잠금 파일 백업과 복구) 추가.** PR #5(2026-11-26, 미병합)의 내용을 현재 main 코드(`tools/lock_guard.py` 복구 검사, `tools/lock_manifest.py`, `pds-lock-restore` 환경 승인)에 맞춰 다시 쓴 것. 코드·워크플로·`docs/data` 변경 없음. `lock_guard.py`·`tests.yml`·README가 이미 "12장"을 가리키고 있었으나 장이 없었다 |
| 2026-12-15 | (이 PR) | 작성 Claude(브랜치 `feat/author-watch`), 총괄PM 요청 | **원작자 공개물 감시 기록**(G-06 자립 진단 질문 2, 미해결 과제 12). 새 도구 `tools/author_watch.py`가 파이프라인 **다음 단계**에서 원작자 워크북·F2R·TFAA를 따로 받아, 원작자별로 공개됨·아직(마감 전)·늦음·멈춤 의심·받을 수 없음·형식 변경 의심을 정하고, 모델 식별자·스키마·정책 파일·이미 공개된 달의 재작성 같은 방식 변경을 사건으로 `docs/data/author_watch.json`에 기록한다(① 4.3절). **참고용**: `run_pipeline.py`는 바뀌지 않았고 이 파일을 읽지 않으며, 단계는 `continue-on-error`라 잠금·목표·보류·알림에 영향이 없다. 알림 연결은 하지 않았다(후속). `update.yml`에 단계 1개 추가. 새 테스트 `tests/test_author_watch.py`. `docs/data` 새 파일이라 ②. 새 맥락 Opus 검토 "수정 후 승인" 12건 반영(거짓 재작성 사건 방지, 끊김 동안 비교 기준 유지, 시간 제한 등) |
| 2026-12-15 | (이 PR) | 작성 Claude(브랜치 `feat/lock-backup-telegram`), 소유자 결정(12-15 20:39 KST, 결정 카드 "Telegram 자동 전송으로 진행") | **잠금 외부 백업 자동화.** 새 잠금(LOCKED·MANUAL_RELEASE) 알림 직후 백업 파일 4개를 Telegram 문서로 전송(`tools/send_alert.py`, 응답 ok + 저장 크기 = 보낸 바이트일 때만 성공, 실패 시 다음 실행이 재전송). 수동 실행 전용 워크플로 `lock-backup.yml`(읽기 전용) 추가. 독립 검토(새 맥락) 권고 반영: 실패 시 새 잠금 알림만 재전송, 예외·시간 초과 대비(파일당 25초), 오류 기록에서 토큰 가림, 업로드 경계·파일명 정리, 수동 백업이 손상된 `run_status.json`에 영향받지 않게 함. 테스트 `tests/test_lock_backup.py`에 17건 추가, 기존 시험 서버 핸들러가 문서 전송을 따로 받도록 수정(검증 범위 축소 없음). 파이프라인·잠금 계산·`docs/data` 변경 없음. 매뉴얼 12.2절 갱신 |
| 2026-12-15 | (이 PR) | 작성 Claude(브랜치 `docs/lock-restore-external-backup`), 총괄PM 요청 | **② 매뉴얼 12.4-B 추가: git 이력 없이 외부 백업(Telegram 전송본)만으로 복구하는 절차**(B1~B7, 두 출처 대조, 자동 검사가 빨갛게 나오는 경우의 소유자 명시 승인). 독립 검토 반영: 필수 상태 검사가 없어 빨간 PR도 병합됨을 명시(12.1·B6), 외부 복구 때 `lock-guard`가 첫 항목에서 끝나므로 사람이 볼 B5-확인 목록, 정상 전송본 기준(이전 전송본이 모두 앞부분과 바이트 일치), 저장소 분실 순서 B-②. 12.10절에 코드 검증 제안(미구현) 추가. 문서만 변경 |
| 2026-12-19 | (이 PR) | 작성 Claude(브랜치 `feat/order-sheet-calculator`), 소유자 D-P2(12-05 착수 승인)·12-19 "당길 수 있는 작업만 당겨서" | **주문표 계산기**(3.8절, ② 1.11절). 대시보드에 "주문표" 탭 추가: 보유 수량·가격·현금 입력 → 계좌별 매도·남김·매수 수량, 농협 교체 비율. 계산은 새 파일 `docs/order_calc.js`(순수 계산). 목표는 Official Adaptive만, 배너·중지·대조 불일치 때는 만들지 않음. 입력은 브라우저 localStorage에만. 엔진·잠금·`docs/data` 변경 없음. 새 테스트 `tests/test_order_calc.py` |
| 2026-12-20 | (이 PR) | 작성 Claude(브랜치 `docs/handbook-10-4-merged`), 총괄PM 요청 | 8장 항목 9·10과 2장 Node 행의 상태를 병합 완료로 고침(PR #30·#31), ① 9.4절 Node 20 문장 갱신. 문서만 바뀜 |
| 2026-12-20 | (이 PR) | 작성 Claude(브랜치 `fix/numpy-py311-marker`), 총괄PM 요청(소유자 PC 설치 실패 보고) | `requirements.txt` numpy를 환경 마커로 나눔: Python 3.12 이상 2.5.5(Actions, 변화 없음), 3.11은 2.4.6. PR #31 고정값 numpy 2.5.5가 3.12 이상만 지원해 소유자 PC(3.11)에서 설치 실패. ① 2.2·2.4절, PM-07 갱신 |
| 2026-12-22 | (이 PR) | 작성 Claude(브랜치 `docs/old-delay-wording`), 총괄PM 요청(이슈 #49) | **다른 문서에 남은 예약 지연·마감·수동 해제의 옛 설명 정정.** 지연 "5~12시간" → 관찰값 3.0~23.1시간(`Concept.md` ADR-003, PM-01·05·09), "11일 07:40 마지막 확인" → 예정 시각임을 밝히고 ② 3.3절로 연결(`README.md`, `Concept.md` 5.1절, PM-04 3·5.1절), PM-11 P-05 수동 해제 대상에 `SANITY_HOLD` 추가, 워크플로 재활성화(`README.md` 롤백 5단계)와 알림 시험(② 6.3절)은 예약 시각 회피가 아니라 진행 중 실행 확인으로. 문서만 바뀜 |
| 2026-12-20 | (이 PR) | 작성 Claude(브랜치 `safety/pre-lock-guards`), 총괄PM 요청(소유자 12-20 외부 검토 기반 안전장치) | **잠금 전 점검**(① 5.2절 6번: 저장 형태 비중 재검사, 직전 공식 대비 편도 회전율 85% 초과 보류 + `SANITY_HOLD` 알림, 수동 해제로만 통과)과 **생존 신고**(① 7.5절, `tools/heartbeat.py`, `update.yml` 단계 10b). 일간 수익률 이상치(±25%, ① 4.2절)·비중 합계 검사는 이미 있어 기준값을 바꾸지 않음. 테스트 `tests/test_prelock_guards.py`(새 파일) |
| 2026-12-22 | (이 PR) | 작성 Claude(브랜치 `docs/manual-schedule-delay`), 총괄PM 요청(이슈 #49) | **예약 지연 실측(17건, 3.0~23.1시간)에 맞춘 문서 수정.** ② 3장·3.3절(10일 마감 전 수동 확인)·6.1절(생존 신고 판단 기준 10:00 → 다음 날 08:00 KST), 8.1·8.3·8.4절(회전율 보류의 수동 해제, 해제 전 확인 실행), 9장, ③ 8장 과제 13, 2.4절(`REFERENCE_…_AT_LOCK_V3`), ① 7.2·7.5·9.4절. 문서만 바뀜. `tools/heartbeat.py`의 문구는 그대로 |
| 2026-12-22 | (이 PR) | 작성 Claude(브랜치 `fix/heartbeat-schedule-wording`), 총괄PM 요청(이슈 #49) | **생존 신고 문구를 예약 지연 실측에 맞춤.** "다음 신고 … 07:40경" → "다음 신고 예정 … 07:40(실제로는 몇 시간에서 하루 가까이 늦을 수 있음)". `tools/heartbeat.py` 설명의 미실행 판단 기준도 09:00 KST → 예정일 다음 날 08:00 KST(② 6.1절)로 고침. 보내는 조건·예약 시각·마감 규칙은 그대로. ① 7.5, ② 6.1절, `tests/test_prelock_guards.py`(문구 검사를 🔴·🟡 줄까지 넓힘) |
| 2026-12-26 | (이 PR) | 작성 Claude(브랜치 `docs/handbook-open-items`), 총괄PM 요청 | **8장 미해결 과제와 옛 설정 상태를 실행 기록에 맞춰 갱신**: 8장 상태 칸, ① 7.5절 Telegram·7.7절 설정 상태, ② 10.2절 표, `pm/PM-09` I-07·D-P3. `README.md`·`pm/PM-05`·`pm/decisions.md`의 같은 사실도 맞춤. 중복이던 과제 번호 13 중 예약 지연 항목을 13-1로 바꿈(12-22 행의 '과제 13'은 지금의 13-1). 문서만 바뀜. 규칙·절차·과제 범위 변경 없음 |
| 2026-12-26 | (이 PR) | 작성 Claude(브랜치 `docs/approval-delegation`), 소유자 결정 G-18 | **총괄PM 승인 층(②P) 추가**. `CLAUDE.md` 결재 범위, 이 문서 2장·5.1절, ① 7.7절, `README.md`, `Concept.md` 7장, PM-01·02·06·07·08·10·11·13·14. ③에 수행PM 내부 승인을 명시. 문서만 바뀜 |
| 2026-12-26 | (이 PR) | 작성 Claude(브랜치 `docs/v3-research-records`), 총괄PM 요청 | **V3 연구 문서 2건을 기록으로 보관**: `pm/reports/2026-12_DF규칙_시세재현.md`(PR #37), `2026-12_DF_IRP대체_검토.md`(PR #39). 3.7절이 가리키던 문서가 main에 없던 것을 바로잡음. 연구 스크립트·워크플로는 넣지 않음. 문서만 바뀌고 목표·IRP 대응은 그대로 |

- 잠금 파일 `official_history.json`은 `88decb7` 이후 바이트 단위로 바뀌지 않았다(blob `241dd18`, `88decb7` = `a847bfa` = `4c747f3` = `e6b1822`).
- 연구 브랜치 `adaptive-research`(원작자 Adaptive 역추적·시뮬레이션 코드 `research/adaptive/`)는 원격 저장소에 없다. 세션 권한 문제로 git bundle 파일로만 전달됐다 [데이터: 원격 브랜치 목록에 없음].
- 원격에 남은 임시 브랜치: `probe-token-permissions`(권한 확인용, 2026-12-26 확인). 삭제 대상이다. 병합된 `reference-only-failsafe`(PR #1)·`fix-flag-scope`(PR #2)·`fix-lock-test-generalize`(PR #4)는 삭제됨. G-07 이후 ③ 정리는 head가 main에 포함된 브랜치만(`git branch -r --merged origin/main`) 하고, 그 밖(예: `probe-token-permissions`)은 ②다(삭제는 소유자 승인). `feat/irp-per-account`(PR #9)·`docs/operating-charter`(PR #10)는 2026-11-30 삭제됨. 문서 PR 브랜치(`docs-handbook`, `docs-lock-backup-restore`)는 병합 뒤 삭제한다.

---

## 2. 주요 설계 의사결정

| # | 결정 | 근거 | 택하지 않은 대안 | 구현 |
|---|---|---|---|---|
| A | Core = 0.9 ADAA + 0.1 F2R, ADAA 혼합 25/15/17.5/17.5/25, **FAA는 legacy v0.11** | 원작자 워크북 253개월 최대 오차 5.6e-17. 실데이터 116/116 일치. 논문 수정판 FAA는 77/116 | canonical FAA(원작자 논문 수정판) | `SLEEVE_MIX`, `CORE_MIX`, `FAA_VARIANT` (v1.0) |
| B | 운영 Adaptive 기본값 `reference_only`. 원작자 값이 없으면 **RB = 1(Core 100%)**. 자체 대체 규칙은 진단 전용 | v1.0의 `reference_then_proxy` + 잠금 불변 조합이면 원작자 공개(월말 1~8일 뒤) 전에 실시간 달이 자체 규칙으로 잠긴다. 자체 규칙은 원작자 DEFENSIVE 0/4 적중, 표본외 Sharpe 0.887 < Core 0.910(권고안 연구) | 자체 대체 규칙 유지, 독자 위험축소 규칙(48개 조합 모두 개선 없음) | `adaptive_rule` (PR #1) |
| D1 | **원작자 F2R 공식값이 공개될 때까지 잠금을 미룬다** | Preview·대체 F2R로 잠그면 원작자와 다른 Core가 굳는다 | 월말 즉시 잠금 | `OFFICIAL_REQUIRES_F2R_PUBLISHED` |
| D2 | **기존 116개월 잠금 유지, 재계산 없음** | 확정된 결정은 바꾸지 않는다. 새 규칙으로 재계산하면 6개월(2020-03·04, 2024-09, 2026-05·06·09)이 NORMAL로 바뀌지만 반영하지 않는다 | 새 규칙으로 이력 재작성 | `assert_lock_append_only` |
| D3 | **잠금 시점에 이미 공개된 원작자 공식 Adaptive만 반영.** 이후 공개·수정값은 참고 원장 | 사후 공개값으로 잠금을 바꾸면 실시간 기록이 아니게 된다 | 공개 후 소급 반영, 공개될 때까지 Adaptive만 따로 대기(권고안 R2 `reference_deferred`) | `adaptive_rule`, `reference_adaptive.json` |
| 4 | 보유월 1~10일 매일 확인 | 원작자 F2R·Core 공개가 월말 2~8일 뒤 | 주 1회 확인 | cron `40 22 1-10 * *` |
| 5 | 10일까지 미확보면 **BLOCKED: 잠금 없음, 보유 유지, 경고. 마감 뒤 자동 잠금 없음** | 늦은 자료로 임의 시점에 목표가 바뀌는 것을 막는다 | 대체값으로 잠금, 마감 뒤 자동 잠금 | `lock_deadlines`, `run_engine` |
| 6 | 공식 F2R + **원작자 Core 일치(≤1e-6)** 확인 뒤에만 확정 | 원작자와 다른 Core가 잠기는 것을 막는다. 9·10월은 F2R과 Core가 같은 날 공개 | F2R만 확인 | `OFFICIAL_REQUIRES_AUTHOR_CORE` |
| 7 | 불변성·116개월·fail-safe·롤백 테스트 유지 | 회귀 방지 | – | `tests/` |
| 추가① | 10일 뒤 공개분은 **수동 해제로만**, 전체 재검증, 별도 기록 | 예외는 사람이 판단하고 기록을 남긴다 | 자동 잠금 | `release_input_problems`, `manual_releases.json` |
| 추가② | 롤백 안전: 운영자 중지 → 워크플로 끄기 → 사전 점검 → revert | v1.0은 보류된 달을 백필로 채우고 중지를 모른다 | 바로 revert | `PDS_HALT`, `rollback_check.py`, README 절차 |
| 추가③ | Telegram은 **상태가 바뀔 때만**(대기 시작·불일치·확정·보류·해제·중지·실패) | 매일 알림은 무시하게 된다 | 매 실행 알림 | `notify_message.py`, `record_run_status.py` |
| 최종① | 운영자 중지는 **완전 읽기 전용**, 작업 단위 동시 실행 그룹을 중지 차단막으로 사용 | 변수는 실행 시작 때 한 번만 읽히고 실행 중 다시 읽을 수 없다(GITHUB_TOKEN 변수 API 403 확인) | 실행 중 재확인 | `OPERATOR_HALT`, `update.yml` concurrency |
| 최종② | 수동 해제에 **보호 환경 승인 + admin + main + API 재확인** | 실행 이력은 사후 기록일 뿐 실행을 막지 못한다. 쓰기 권한 앱·토큰 단독 실행을 막는다 | 실행 이력만 기록 | `release-gate`, `release_auth.py`, `release_auth_problems` |
| 마지막① | 1인 승인은 **본인 재확인**(`self-confirmation`)으로 명시, 독립 승인과 구분 | 1인 저장소에서는 요청자 = 승인자 | 2인 승인으로 표기 | `approval_type` |
| 마지막② | main 쓰기 경로를 **소유자 PR 병합 + 봇(`docs/data`만)** 두 가지로. "PR 필수" 규칙은 걸지 않음 | 봇이 main에 직접 push해야 하는데 GITHUB_TOKEN 봇은 규칙 우회 목록에 넣을 수 없다 | PR 필수 규칙, 데이터 별도 브랜치(나중 대안) | 커밋 단계 경로 검사, `ops_audit.py` |
| 마지막③ | 결과 기록을 4곳(`run_status.json`, 작업 요약, 아티팩트 90일, Telegram)에 남기고, **잠금 알림은 커밋 성공 뒤에만**, 전달 확인·재전송 | 기존 `curl -s`는 실패를 숨겼고, 커밋 실패에도 "확정" 알림이 나갈 수 있었다 | – | `send_alert.py`, `update.yml` |
| E (v2.0) | **원작자 Core 정의 v2.0을 따른다(A안).** 5개 슬리브는 계속 직접 계산, F2R·TFAA는 원작자 공개값, 섞는 비중은 역산한 v2.0 값, **원작자 Core 일치(≤1e-6)일 때만 잠금은 그대로.** 잠긴 v1.5 116개월은 재계산하지 않는다 | 원작자가 2026-12-01 정의를 바꿔 v1.5로는 원작자 대조가 영영 불가(12/10 보류). 역산이 115개월 전부 1e-6 이내로 맞음. 독립 재계산 일치 조건을 유지하는 유일한 안 | B 원작자 Core 그대로 추종(안전장치 약화), C v1.5 고정(원작자와 분리, 잠금 원칙 변경 필요), D 대기(12월 전환 1월로 밀림) | `CORE_DEFINITION`, `V2_MIX`, `core_from`, `tfaa_book`, `validate_definition` (PR feat/core-v2, 소유자 승인 2026-12-03) |
| PR #2-① | Preview의 입력 메모(F2R 추정 등)는 **Preview 탭에서만 정보로** 표시 | Official 카드에 "F2R_PREVIEW" 경고가 떠 공식 목표에 문제가 있는 것처럼 보였다(iPhone 확인) | 메모 삭제 | `flags_scoped`, `flagView` |
| PR #2-② | 회귀 비교 기준을 **PR마다 그 PR의 대상 커밋·분기점으로 고정**, v1.0 비교 7개는 옵션으로 보존 | 과거 버전(v1.0)과의 비교가 이후 모든 PR에 강제되면 정상적인 기능 변경도 막힌다 | v1.0 고정 비교 유지 | `tests.yml` `baseline`, `v10_migration` 표시 |
| PR #4 | 커밋된 잠금 테스트는 **특정 잠금 월·개월 수를 고정하지 않고** 테스트 시점의 커밋된 잠금을 기준으로 검증 | 2026-10 고정 전제로는 첫 실시간 잠금(2026-11) 뒤 모든 CI가 실패한다 | 테스트 기대값을 달마다 수정 | `_assert_lock_extends` (tests) |
| G-07 | 결재 범위를 **3층**으로 바꾼다. ① 소유자 결정, ② 소유자 승인(실자금 코드·운영 데이터·보안 설정·삭제·메시지), ③ 에이전트 위임 + 사후 보고(기록성 문서·새 테스트 파일만 바뀌는 병합(경계 기준은 `CLAUDE.md`), 브랜치 정리, 예약 작업, 금융 판단). 애매하면 ②. main 쓰기 경로는 소유자 승인 병합(②) + 에이전트 병합(③) + 봇(`docs/data`) 세 가지가 된다(마지막② 보완) | 소유자는 본업이 있고 금융 전문가가 아니다. 기록·문서 병합까지 매번 승인하면 결정이 쌓이고, 금융 판단을 소유자에게 맡기면 오히려 틀릴 수 있다(G-05). 실자금·잠금·보안 경로는 그대로 소유자 승인으로 남긴다 | 현행 유지(모든 병합 건별 승인), 코드 병합까지 위임 | `CLAUDE.md` 결재 범위·경계 기준, 이 절 5.1 (소유자 승인 2026-12-06 00:34 KST, 이슈 #20) |
| G-18 | ②에서 **②P(총괄PM 승인)**를 떼어 낸다. 설명 문서·로컬 스크립트·연구 코드·테스트 추가만 바뀌는 병합과 마일스톤 날짜(M6·M7 제외) 조정. 조건은 새 맥락 독립 검토, 최종 커밋 CI 성공, 되돌릴 수 있음, 작성·검토 세션과 승인 세션의 분리 | 소유자가 승인을 최소로 줄이고 총괄PM·수행PM에 맡기도록 지시했다(병목 해소). 실자금 저장소라서 목표·잠금·주문·운영 데이터·보안·알림 코드와 결재 규칙은 소유자 승인으로 남긴다 | 현행 유지(②를 모두 소유자가 승인), 운영 코드 병합까지 총괄PM에 위임 | `CLAUDE.md` 결재 범위·②P 경계, 이 절 5.1 (소유자 지시 2026-12-26 16:45 KST) |
| Node | Actions 버전 갱신(Node 24)은 **별도 PR** | 경고뿐이고 기능 문제가 아니다. 주 버전 변경이 봇 push 동작에 영향을 줄 수 있어 원인 분리 필요 | PR #1에 포함 | 완료(PR #30, 2026-12-15 병합) |

---

## 3. PR #1·#2 주요 변경

### 3.1 PR #1 — reference_only + 10일 마감 + 해제 감사 + 롤백 안전장치

- 병합 `7b26d21`(2026-11-26 10:03 UTC, 소유자 승인). 17개 파일 +3,264/−93, 커밋 9개(`de4049d`…`f0ea19d`).
- **승인 범위**: 목표 비중 산출과 운영 안전장치 적용. **증권사 주문 자동화는 승인하지 않음.**

| 영역 | 변경 |
|---|---|
| 엔진 `run_pipeline.py` | `reference_only` 기본, `core_only` 추가, 진단 모드 격리. 가격 무결성 검사. 추가 전용 잠금·참고 원장·감사 기록·해제 기록. F2R 공식·원작자 Core 확정 조건, 10일 마감(`lock_deadlines`), 수동 해제 검사·승인 확인, 읽기 전용 운영자 중지·중지 보고, `action`·`notify`, `run_result.json` |
| 워크플로 `update.yml` | 1~10일 매일 실행, `release-gate`(보호 환경), 작업 단위 동시 실행 그룹, 해제 승인 수집 단계, `PDS_HALT`, 실패·진단·중지 시 `run_status.json`만 커밋, `docs/data` 밖 커밋 거부, 커밋 성공 뒤 상태 알림·전달 확인·실패 기록, 90일 아티팩트, 기본 권한 `{}` |
| 새 워크플로 | `tests.yml`(브랜치·PR CI), `rollback-check.yml`, `ops-audit.yml` |
| 새 도구 `tools/` | `record_run_status.py`, `notify_message.py`, `send_alert.py`, `release_auth.py`, `rollback_check.py`, `ops_audit.py` |
| 화면 | WAIT/HALTED 배너, 운영자 중지 배너(`run_status.json`), Preview 칸 "잠금 대기/보류" 라벨 |
| 테스트 | `_harness.py`, `conftest.py`(실제 `docs/data` 변경 감시), `test_reference_only.py` |
| 문서 | README 운영 원칙·중지·롤백·권한·결과 기록 절 |
| 변경 없음 | Core 계산 함수(`sleeve_*`, `adaa_weights`, `f2r_book`, `f2r_weights`, `core_weights`, `apply_risk_budget`, `to_irp`) |

병합 확인: 자동 실행 성공, 116개 잠금 바이트 동일, 신규 잠금 0, Official 2026-10 수치 그대로, 원작자 Core 116/116, Pages 배포 성공.

### 3.2 PR #2 — 대시보드 Preview 안내 범위 + PR별 회귀 검증

- 병합 `00521d2`(2026-11-26 11:48 UTC, 소유자 승인, head `55660cd`). 7개 파일 +522/−58.

| 영역 | 변경 |
|---|---|
| 엔진 | `flags_scoped`(official/preview/run) 추가. 기존 `flags`는 그대로 |
| 화면 | `flagView()`: Preview 메모는 Preview 탭에 "ℹ 추정 근거"로, 실행 단위 경고는 두 탭에 "⚠ 확인 필요"로 |
| CI | `baseline` 작업이 대상 커밋·merge-base·비교 커밋을 고정해 요약에 표시. 롤백 검증은 파이프라인 경로가 바뀐 경우만. v1.0 비교 7개는 `v10_migration` 표시(라벨 `v10-migration`, 수동 입력, `PDS_V10_MIGRATION=1`) |
| 테스트 | 분기점 대비 회귀 보고(참고), 커밋된 잠금 바이트 불변(필수), 롤백 비교 단위 테스트, 대상 커밋으로의 롤백, 화면 메모 범위 테스트(node), 실데이터 테스트에 워크북 지문 |
| README | "테스트·회귀 검증 구조" 절 |

병합 확인: 자동 실행 성공, 잠금 바이트 동일, 공식·Preview·이력 수치 동일(`flags_scoped`만 추가), 공개 JSON에서 Official 메모 없음·Preview `F2R_PREVIEW`.

### 3.3 PR #4 — 커밋된 잠금 테스트 일반화

- 병합 `e6b1822`(2026-11-26 23:04 UTC, 소유자 승인, head `007d22e`). 1개 파일(`tests/test_reference_only.py`) +82/−24. 테스트만 바뀌어 update-portfolio는 실행되지 않았다.

| 테스트 | 변경 |
|---|---|
| `test_real_committed_lock_is_preserved` | "마지막 잠금 = 2026-10" 전제 제거. 커밋된 잠금의 다음 달을 잠그며 정확히 1개월 추가, 기존 항목 동일, 기존 부분 바이트 동일, 기존 분류 불변, 새 달 LIVE를 확인 |
| `test_lock_preserved_when_later_months_are_already_locked` (2가지) | 2026-11(·2026-12)이 이미 잠긴 합성 상황에서 다음 달 추가, 신규 없음(바이트 동일) |
| `test_committed_lock_bytes_unchanged_when_nothing_new` | 같은 helper 사용(동작 동일) |

병합 확인: 오프라인 79 passed·10 skipped, 실데이터 2 passed·1 skipped(116/116, 잠금 바이트 동일, 신규 잠금 0), 2026-11·12 잠금 복사본에서도 79 passed, 잠금 파일 형식을 바꾸면 잠금 테스트 4개가 실패(검사 작동). main `docs/data` 불변.

### 3.4 IRP 계좌별 대응표 (2026-11-29, PR #9, 병합 `cc24f0c`)

| 항목 | 내용 |
|---|---|
| 날짜 | 2026-11-29 (작업·테스트). 병합·운영 반영은 아직 |
| 결정 | ① 단일 `IRP_MAP`을 계좌별 `IRP_MAPS`(삼성증권 IRP / 농협은행 IRP)로 분리하고, 계좌별 확인 목록 `IRP_VERIFIED`에 없는 코드가 있으면 실행 중단(fail-safe) ② QQQ → **379810** KODEX 미국나스닥100(기보유, 같은 지수. 기존 133690 대체) ③ 농협 대체 4종: VGK→379790 RISE 유로스탁스50(H), TLT→453850 ACE 미국30년국채액티브(H), LQD→468630 KODEX iShares미국투자등급회사채액티브, VNQ→352560 KODEX 미국부동산리츠(H) ④ 농협 HYG → **468630(안전)**, 하이일드 ETF 없음 ⑤ 삼성 HYG → 182490 TIGER 단기선진하이일드(합성 H) 유지(위험) ⑥ BIL·SHY → 329750(두 계좌 공통, 초과분 이동 ETF와 같음) |
| 근거 | 두 계좌의 매수 가능 ETF가 다름. 삼성: 사용자 확인 2026-11-28·29, 379810 보유 중. 농협: 농협 상품몰 운용상품조회(ETF) 266종 2026-11-28 |
| 엔진 버전 | `ENGINE_VERSION` `pds-lite-1.1.0` → **`pds-lite-1.2.0`** (공개 JSON 블록에 `irp_accounts`가 추가되는 출력 변경). 버전 값은 `portfolio_latest.json`의 `engine`에만 기록되며 잠금 기록·목표 비중과 무관 |
| 영향 | **IRP 변환·표시만.** `portfolio_latest.json`의 블록에 `irp_accounts` 추가, 기존 `irp` = 삼성 결과(하위 호환). 목표 비중(미국 18종 + BIL), 잠금 기록(`official_history.json` 등 `docs/data`)은 불변. 화면 국내 IRP 탭에 계좌 선택·계좌별 금액 저장 |
| 검증 | `tests/test_irp_accounts.py` 신규: 18종 포함, 확인 목록·fail-safe, 잠금 전 월 × Core·Adaptive × 2계좌 합 1·음수 없음·위험 ≤ 68%(116개월 기준 232/232 통과, 상한 적용 삼성 141·농협 135), 2026-10 Adaptive 기대값 고정, 기존 `irp` 키 = 삼성, 분기점 대비 `docs/data` 차이 없음 |
| 롤백 | 병합 전: 브랜치 삭제. 병합 후: 병합 커밋 revert(잠금 데이터 무관, IRP 표시만 원복) |

### 3.5 Core 정의 v2.0 대응 (2026-12-03, 브랜치 `feat/core-v2`)

| 항목 | 내용 |
|---|---|
| 배경 | 원작자 PDS 문서 v2.0(2026-12-01): Core = ADAA 7개 전략(HAA·BAA·ADM·FAA·LAA·TFAA·MVAR=F2R) 합산, 전략별 비중 비공개. 12-02 원작자 이력 파일 교체 → PDS-Lite 원작자 대조 0/114, 11월 신호 대기 |
| 결정 | 2장 E. 비중은 원작자 ADAA 이력 115개월(2017-05~2026-11)에서 역산: HAA 3/20, BAA·ADM·FAA 각 7/60, LAA 1/4, TFAA(GMV 정책) 3/20, F2R 1/10. 전부 1e-6 이내(기록용 6자리 반올림 슬리브로 최대 2.9e-7). TFAA를 EW(최대 오차 0.025)·60/40(0.041)으로 넣으면 맞지 않음 [역산, 프로젝트 문서 `PDS_v2_대응분석.md`] |
| 엔진 | `CORE_DEFINITION`(기본 `v2_0`, `v1_5` 유지·비트 동일), `V2_MIX`, `core_from()`. TFAA 입력 `fetch_tfaa_state()`/`parse_tfaa_page()`(원작자 TFAA 대시보드 페이지의 `const D=`, 스키마 검사), `tfaa_book()`(합 1·음수 없음·유니버스 검사, 잘못된 달은 버림), `tfaa_weights()`(없으면 BIL 임시값 `TFAA_UNAVAILABLE_BIL`, 잠금 불가). 잠금 조건에 `TFAA_PUBLISHED` 추가(`OFFICIAL_REQUIRES_TFAA_PUBLISHED`, `update.yml`이 F2R·원작자 Core 조건과 함께 "1"로 고정. `CORE_DEFINITION`은 워크플로에서 받지 않음). 새 잠금 기록 `sources`에 `core_definition`, `tfaa`, `tfaa_target` 추가(v1.5 기록 형식은 그대로) |
| 검증 지표 | `validation` = **현재 정의 재계산 vs 원작자 공개 Core**(`validate_definition`). 잠긴 기록 대조는 `validation.locked_vs_author`(참고). 수동 해제의 "원작자 Core 과거 이력" 점검도 현재 정의 재계산으로 바꾸고, 최신 잠금 달까지만 본다(해제하려는 달은 그 달 Core 비교로 판정, 종전과 같음) |
| 화면 | 하단 계산식이 `config.core_definition_text`를 표시, 대조 문구에 정의 표시, TFAA 메모 2종(`TFAA_PREVIEW`, `TFAA_UNAVAILABLE_BIL`) |
| 엔진 버전 | `pds-lite-1.2.0` → **`pds-lite-1.3.0`** |
| 영향 | **11월 신호(12월 보유)부터 목표 비중 정의가 바뀐다.** 잠긴 116개월(v1.5)은 불변. IRP 대응표 변경 없음(TFAA ETF는 모두 기존 18종 안) |
| 독립 검토(새 맥락) | 판정 "수정 후 승인": 잘못된 잠금 경로 없음. 반영한 것 — ① 자료 모양이 다른 TFAA 페이지가 실행 전체를 멈추던 경우(신호 종가 누락·숫자, 행이 객체 등)를 빈 목록 + 경고로, ② 공개값 인정 조건 강화(이력 행 상태·`historyClock` CLOSED, 공식 블록의 `signal`·OPEN 시계·GMV `partial` 일치, 같은 달 이력 행과 다르면 둘 다 버림), ③ 원작자 워크북에 같은 달 Core 행이 여럿이고 값이 다르면 잠그지 않음(`author's Core rows for this month disagree`)·검증에서 불일치로 셈, ④ 검증에서 계산 못 한 달(`skipped`)을 대조 개월 수에 넣어 '전부 일치'로 읽히지 않게 함, ⑤ 대기·중지 메시지에 TFAA 명시, ⑥ 문서 표기 수정. 미반영(후속): `TFAA_UNAVAILABLE`이 이틀 이상 이어지면 알림 |
| 검증 | 오프라인: 기존 202 + `tests/test_core_v2.py` 36 = 238 통과(v1.0 전환 검증 6개도 `v1_5`로 통과). 테스트 조정: 합성 TFAA 입력을 하네스에 추가(모든 기존 테스트가 v2.0 경로로 실행. 독립 검토 반영 뒤에는 `historyClock`·`signal`·GMV `partial`도 실제 페이지 모양대로 만든다), 잘못된 공식 블록의 거부 사유 문구를 구체화(`…: target or signal close invalid`), Preview 메모 기대값에 `TFAA_PREVIEW` 추가, 수동 해제 Core 차이 기대값 1e-12 → 5e-11(잠금 기록의 소수 10자리 반올림. 잠금 조건 1e-6은 그대로). 실데이터(CI live): 현재 정의 전 달 일치(≥115) + 잠긴 v1.5 116개월 = 원작자 v1.5 공개본(slackquant-research `634ffce` 고정 사본, sha256 검사) |
| 롤백 | 병합 전: 브랜치 삭제. 병합 후 v2.0 잠금이 생기기 전: revert. 생긴 뒤: revert해도 v2.0 잠금 기록은 남고(추가 전용), v1.5 코드는 원작자 v2 Core와 맞지 않아 새 달을 잠그지 않는다(보유 유지). `CORE_DEFINITION=v1_5`로 되돌리는 것도 같은 결과라 이득이 없다(워크플로는 이 값을 받지 않으며, 바꾸려면 코드 PR이 필요) |

### 3.6 원작자 V3 연결 대조 (2026-12-15, 브랜치 `feat/author-v3-bridge`)

| 항목 | 내용 |
|---|---|
| 배경 | 12-15 16:20 KST 원작자가 워크북을 `ADAA_INTEGRATED_USD_V3_0`으로 교체: 전략 8개(DF = Defense First 추가), DBC → PDBC, USDU 추가, 과거 이력 전체를 새 정의로 재구성. 원작자 표시는 `SHADOW_ONLY`·`PUBLIC_RESEARCH_ONLY`·`operational_install_authorized: false`. 같은 날 엔진 비교 단계가 `KeyError`로 실패 → PR #32로 '사용 불가 → 보류' 처리. 이 상태로는 1월 잠금이 원작자 대조를 못 해 10일에 BLOCKED가 된다 |
| 역산 | 원작자 V2 이력(교체 직전 판)과 V3 이력 115개월(2017-05~2026-11): **V3 = 1/4·LAA + 1/10·F2R + 3/20·DF + 10/13·(V2 − 1/4·LAA − 1/10·F2R)**, 최대 오차 1.1e-16. 즉 LAA 25%·F2R 10%는 그대로, DF 15% 추가, HAA·BAA·ADM·FAA·TFAA는 65% → 50%로 같은 비율 축소(V3 비중: HAA 3/26, BAA·ADM·FAA 각 7/78, LAA 1/4, TFAA 3/26, F2R 1/10, DF 3/20). DF 몫은 매달 TLT·GLD·PDBC·USDU 순위 40/30/20/10과 SPY 대체로 정확히 분해됨. 나머지 슬리브의 선택은 115개월 모두 V2와 같음(PDBC는 DBC 자리) [역산, `pm/reports/2026-12_원작자V3_대응분석.md`] |
| 결정 | 에이전트 결정(G-05): **1단계 = 대조만 복구, 매매 목표는 V2 유지.** V3 행을 위 관계로 우리 V2 Core와 대조해 1e-6 기준을 되살린다. 실자금 목표 산출 방식은 바뀌지 않는다. V3로 매매하는 2단계는 DF 규칙 실데이터 검증·IRP 대응(PDBC·USDU)·원작자 운영 반영 확인 뒤 소유자 결정(①) |
| 엔진 | `normalize_reference_workbook`(V2 형식 그대로, V3 형식은 모델 이름 확인 뒤 PDBC→DBC, USDU 유지, 그 밖은 사용 불가), `author_is_v3`, `v3_bridge`(비DF 14종 1e-6 + 남는 부분이 DF 한 벌인지), `core_vs_author`(V2·V3 공통 비교, NaN은 불일치로). 잠금 판정·현재 정의 검증·잠금 기록 대조·FAA 변형 진단·수동 해제 점검이 모두 이 비교를 쓴다. `validation.author_model` 추가. `--mode reference`는 V3 형식 거부. 우리 쪽 입력에 NaN이 있으면 불일치. **Adaptive: V3 워크북의 원작자 RB는 `AUTHOR_V3_ADAPTIVE` = `applied`(소유자 결정 D-V3RB, 12-15)로 V2 행과 같은 규칙으로 적용(출처 `REFERENCE_…_AT_LOCK_V3`). `not_applied`면 RB 1.0(`CORE_DEFAULT_AUTHOR_V3_RB_NOT_APPLIED`).** 대조 최대 오차가 없을 때 출력·화면이 죽지 않게 함. `ENGINE_VERSION` 변경 없음(Core 계산 불변) |
| 영향 | 잠긴 기록·Core·IRP 변환 변경 없음. 원작자 워크북이 V3이면 대조 경로가 바뀌고, **원작자 V3 RB를 1월 잠금부터 적용(소유자 결정 D-V3RB, 12-15 "적용")** — 원작자 V3 RB는 V2 대비 69개월 중 4개월 다름(상태 반전 2개월). V2 형식으로 돌아오면 종전과 같음 |
| 검증 | 오프라인: 아래 PR 본문 참고. 실제 원작자 워크북 두 판(V2 직전판·V3)으로 연결 대조 115/115(최대 1.1e-16), 한 종목 1%p 오차는 115개월 모두 걸러냄. 실데이터(CI live, `523de04`): 엔진 재계산 vs 원작자 V3 115/115, 최대 1.1e-16, 잠금 바이트 불변 |
| 독립 검토(새 맥락) | 판정 "수정 후 승인": 잘못된 Core가 통과하는 경로 없음(1~2개 슬리브 오류 조합은 DF 격자에 못 들어감, 대안 혼합 20가지 불일치). 반영 — ① V3 워크북이면 원작자 RB 출처도 V3로 바뀌는 문제를 소유자 결정으로 분리하고 기본값 RB 1.0, ② 대조 최대 오차가 None일 때 print·화면 오류, ③ 우리 쪽 NaN을 0으로 읽던 것, ④ 허용오차 주석, ⑤ 테스트 단언 정정, ⑥ 문서 수치. 미반영(후속): 원작자 워크북 고정 사본 실데이터 테스트, 잠금 기록에 V3 대조 경로 표시 |
| 롤백 | revert. 되돌리면 PR #32 상태(원작자 V3 워크북 = 사용 불가 → 보류)로 돌아간다 |

---

### 3.7 V3 그림자 계산 (2026-12-15, 브랜치 `feat/v3-shadow-engine`)

| 항목 | 내용 |
|---|---|
| 배경 | 3.6절 1단계는 원작자 V3 행에서 "DF 한 벌"이 남는지만 본다. V3로 매매를 바꿀지(①) 판단하려면 V3를 우리 손으로 계산할 수 있어야 한다 |
| DF 규칙 | 시세 재현으로 확정(115/115): TLT·GLD·PDBC·USDU를 월말 배당조정 종가 1·3·6·12개월 수익률의 단순평균으로 순위 → 40/30/20/10%, 점수가 BIL의 같은 점수 이하면 그 몫은 SPY [시험, `pm/reports/2026-12_DF규칙_시세재현.md`, 연구 PR #37] |
| 엔진 | `fetch_v3_extra_prices`(PDBC·USDU, 실패 시 None, 예외 없음), `df_frame`(PDBC를 DBC 열로), `sleeve_df`, `v3_core_from`, `v3_shadow`(전 달 재계산·원작자 V3 대조·최신 달 V3 Core·DF·V2 대비 편도 차이). `run_engine`이 `validation.v3_shadow`에 정보로만 싣는다. 내부 오류는 `available: false`로 바뀌고 엔진은 계속된다. `UNIVERSE`·가격 무결성 검사·잠금·IRP 변환·`ENGINE_VERSION` 변경 없음 |
| 영향 | 잠긴 기록·공식 목표·조치·플래그 변경 없음(테스트로 확인). 실행마다 Yahoo 내려받기 1회 추가. `latest.json`에 `validation.v3_shadow` 필드가 생긴다(화면 표시는 아직 없음) |
| 검증 | 오프라인 새 테스트 9개(규칙·브리지 일치·불일치 탐지·실패 내성·잠금 불변). 실데이터: CI live `test_live_v3_shadow_matches_author_v3`(원작자 워크북이 V3이면 ≥115개월 전부 1e-6) |
| 롤백 | revert, 또는 `V3_SHADOW=off`(내려받기·계산 생략) |

---

### 3.8 주문표 계산기 (2026-12-19, 브랜치 `feat/order-sheet-calculator`)

| 항목 | 내용 |
|---|---|
| 배경 | 매달 계좌별 수량을 손으로 계산·입력하다 실수가 났다(2026-12 농협: 남길 좌수를 매도 좌수로 입력, 대기자금을 매도 목록에 넣어 130% 오류). D-P2(12-05)로 "1월 전 구현, 브라우저 저장만, 주문 자동화 아님, 독립 검토"가 승인됐다 |
| 범위 | 대시보드 탭 1개 + 계산 파일 1개. 주문 전송·증권사 연동·서버 저장 없음(S-01 범위 안). 목표 비중은 `portfolio_latest.json`의 `official`을 그대로 읽는다. 엔진(`run_pipeline.py`)·잠금·`docs/data`·워크플로 변경 없음 |
| 규칙 | ② 5.1절·Concept 5.2절을 그대로 코드로: 남김 = 내림(목표금액 ÷ 가격), 매도 = 보유 − 남김, 매수 = 내림(부족분 ÷ 가격), 남은 돈 BIL($30 여유)·329750. 삼성은 위험 매도 → 안전 매수 → 위험 매수 순서와 단계별 70% 검사. 농협은 교체 1건(매도 좌수, 매수 정수 % 합 100) + 대기자금 매수 별도, 130% 미달 매수는 가장 큰 몫에 합침, 5종 초과면 ① 위험 매도 → 안전 매수(남는 대금은 329750)만 계산 |
| 안전장치 | `OrderCalc.gate`: `action`이 `FOLLOW_OFFICIAL`이 아니거나, 운영자 중지, Official 상태 ≠ `OFFICIAL`, 원작자 Core 대조가 N/N이 아니면 주문표를 만들지 않는다. 입력 오류(가격 없음, 정수가 아닌 수량, 목표 합 ≠ 100%, 현금 부족, 위험자산 70% 초과)면 계산 결과 대신 "주문하지 마세요" |
| 검증 | 오프라인 새 테스트 27개(node로 JS 실행. 계좌별 순서·수량·비율·130%·5종 분할·대기자금·입력 오류·gate·실제 공식 목표 + 무작위 보유 75건(농협은 교체 + 대기자금 매수 뒤 목표 근처인지까지)·화면 연결·네트워크 호출 없음). 헤드리스 브라우저로 탭 동작·저장 확인(CDN 스타일 없이) |
| 독립 검토(새 맥락, 12-19) | 판정 "수정 후 승인": 매도 ≤ 보유, 현금 부족 차단, 순서·Official 전용 확인(무작위 2,000건). 반영 — ① `run_status.json`을 못 읽으면 주문표를 만들지 않음(운영자 중지를 놓치지 않게) ② 농협 대기자금 매수 5종 초과 때 작은 몫을 합쳐 5종·합 100% ③ 농협 ±1%p 생략에서도 329750은 생략하지 않고, 매수 후보가 없으면 329750으로 ④ 종목 코드 대문자·공백 정리, 목표 종목 중복 추가 차단 ⑤ 추가 행 지우기 ⑥ 테스트 보강 |
| 확인 못 한 것 | 농협 대기자금 매수를 은행 화면에서 넣는 방식, 매수 비율에 소수 입력 가능 여부(지금은 정수 %), 삼성 70% 검사의 증권사 계산 방식. 실제 주문 화면과의 대조는 1월 리밸런싱 때 처음 된다 |
| 롤백 | revert. 화면 탭과 계산 파일만 사라지고 운영 데이터·잠금에는 영향 없다. 브라우저에 남은 입력(`oc_*`)은 쓰이지 않을 뿐이다 |

---

## 4. 원작자 전략과 실제 구현의 차이

| 항목 | 원작자 [원작자] | PDS-Lite [코드] |
|---|---|---|
| Core 규칙 | v1.5: 0.9 ADAA + 0.1 F2R, ADAA 5종(FAA legacy). **v2.0(2026-12-01~): ADAA 7종 합산, 비중 비공개** | v1.5 이식(잠긴 116개월, 116/116 일치). v2.0은 역산 비중으로 이식(115개월 전부 일치), TFAA는 원작자 공개 목표를 받아 씀 |
| 가격 자료 | 원작자 자체 자료(ETF 상장 전은 대체 지수 연결) | Yahoo 수정종가(2015년 이후). 그래서 잠금 시 원작자 Core와 대조한다 |
| F2R | Ridge·ElasticNet·XGBoost 순위 앙상블 + Chronos-2. 특징량·결합 비중 비공개 | **계산하지 않음.** 원작자 공개 Top-4를 받아 씀. 없으면 자체 모멘텀 대체(잠금에는 쓰지 않음) |
| Adaptive | 5-시드 PPO 앙상블 + 변동성 확인 하이브리드. RB 하한 0.55로 추정 [추정]. 2026-09-18 배포 | **계산하지 않음.** 잠글 때 이미 공개된 원작자 공식값만 적용, 없으면 RB = 1(Core 100%) |
| 신호·체결 시점 | 신호: 월 마지막 거래일. 체결: 다음 달 첫 거래일 종가 | 신호는 같다. **확정은 원작자 공식 자료 공개 뒤(월말 2~8일, 최대 10일)**라서 실제 리밸런싱이 며칠 늦다 |
| 과거 이력 | Core 2017 이전 F2R 사후 재구성, Adaptive 2021-05~2026-08 selection-aware 재구성 | 116개월 모두 RECONSTRUCTED. RB 이력은 자체 규칙(2017-03~2021-03)과 원작자 값이 섞임 |
| Adaptive 표시 | 대시보드·워크북에만 표시, 기계가독 공개물은 비공개 처리 | 참고 원장에 공개 시각·수정 이력을 쌓아 둠(잠금에는 반영 안 함) |
| IRP | 없음 | 국내 ETF 대체 매핑 + 위험자산 68% 상한(자체) |
| 비용 | 편도 10bp | 화면에 목표 대비 목표 회전율·편도 10bp 예상 비용(drift 제외) |
| 실업률 | 최신 빈티지 | 같음(실시간 잠금은 잠글 때의 빈티지) |
| 주문 | – | 없음 |

---

## 5. 필수 테스트와 배포 승인 원칙

### 5.1 변경 절차
1. main에 직접 push하지 않는다. 모든 변경은 **별도 브랜치 → Draft PR**로 한다. 문서만 바꾸는 변경도 같다.
2. PR마다 `tests` CI(offline + live)가 돈다. 작업 요약에서 비교 기준 SHA, 파이프라인 경로 변경 여부, 회귀 보고를 확인한다.
3. 병합은 `CLAUDE.md` 결재 범위(G-07, 2026-12-06 · G-18, 2026-12-26)의 층을 따른다.
   - **② 대상**(실자금 계산·잠금·주문에 닿는 코드, 워크플로·도구·화면·의존성, `CLAUDE.md`, 기존 테스트를 고치거나 지우는 것, 운영 규칙의 뜻을 바꾸는 문서): 소유자가 diff·CI·보고를 검토하고 **명시적으로 승인**한 뒤에만 Draft 해제·병합한다.
   - **②P 대상**(설명 문서·로컬 스크립트·연구 코드·테스트 추가만, 경계 기준은 `CLAUDE.md`): 독립 검토에서 높음·중간 지적이 남지 않고 최종 커밋의 CI가 모두 성공하면 **총괄PM이 승인**하고 사후 보고한다(G-18).
   - **③ 대상**(기록성 문서·새 테스트 파일만, 경계 기준은 `CLAUDE.md`): CI가 모두 성공하면 에이전트가 병합하고 사후 보고한다.
   - 어느 쪽인지 애매하면 ②로 한다. 경계 기준은 `CLAUDE.md`에 있다. Pages 배포도 main 병합으로만 일어나므로 같은 원칙이다.
4. 병합 뒤 확인(5.4절)에서 이상이 있으면 추가 수정·재실행 없이 `PDS_HALT`를 걸고 보고한다(5.5절).
5. 코드·워크플로·화면이 바뀌면 **같은 PR에서 이 handbook의 해당 절도 고친다.**
6. 에이전트의 결재 범위(① 소유자 결정 / ② 소유자 승인 / ②P 총괄PM 승인 / ③ 에이전트 위임 + 사후 보고, G-07·G-18)는 저장소 루트 `CLAUDE.md`(운영 헌장)에 둔다. 기능 브랜치·Draft PR 생성은 ③이고, 병합은 위 3번대로 층에 따른다.
   - 금융 지식이 필요한 판단(전략·모델·파라미터·Core 구성·변형 선택)은 에이전트가 근거·독립 검토로 정하고 `pm/decisions.md`에 기록한다(G-05).
   - 실자금 목표 산출 방식이 실제로 바뀌는 **적용 시점**만 소유자에게 예/아니오를 받는다(①).

### 5.2 필수 통과 (실패 시 병합 불가)
- Fail-safe: 무결성 검사, 실패 시 무기록, 워크북 없음 → RB = 1, 진단 모드 격리.
- 잠금 조건: F2R 공식 대기, 원작자 Core 일치, 10일 마감, 마감 뒤 자동 잠금 없음.
- 수동 해제·승인: 자료·입력 검사, 승인 규칙 10가지, 본인 재확인 vs 독립 승인.
- 운영자 중지: 신규 잠금 없음, 운영 데이터 바이트 불변, 값 해석, 알림 1회.
- 추가 전용: 잠금·원장·감사·해제 기록, **커밋된 잠금 파일 바이트 불변**.
- 실데이터: **원작자 공개 Core 116/116(잠금 개월 수만큼) 일치**, 커밋된 잠금 위에서 신규 잠금·변경 없음.
- 워크플로 배선(예약·권한·단계 순서·입력값 셸 삽입 금지), 커밋 단계 fail-safe, 알림 전달·재전송.
- 화면이 읽는 JSON 필드 유지.
- 테스트는 실제 `docs/data`를 건드리면 실패한다(`conftest.py`).

### 5.3 변경 유형별 추가 확인
| 변경 | 추가 확인 |
|---|---|
| 파이프라인 경로(`run_pipeline.py`, `requirements.txt`, `tools/`, `update.yml`) | 롤백 검증(대상 커밋 코드가 이 브랜치 파일을 읽어도 잠금을 바꾸거나 빈 달을 채우지 않는지)이 자동으로 돈다. 회귀 보고에서 Core·공식 목표 차이 확인 |
| Core 계산 함수 | 실데이터 116/116. 필요하면 라벨 `v10-migration`으로 v1.0 비교도 실행 |
| 워크플로 | `test_workflow_defaults_and_schedule`, `ops-audit`의 쓰기 권한 점검. 새 워크플로에 `contents: write`를 주지 않는다 |
| 화면 | `test_dashboard_flag_view_per_tab`, `test_payload_keeps_every_field_the_dashboard_reads`, 실제 휴대폰 확인 |
| 문서 | 문서 속 파일명·함수명·설정값·일정이 코드와 같은지 대조 |
| `docs/data` | **사람이 직접 고치지 않는다**(6장 운영 정책 7) |

### 5.4 병합 뒤 확인
1. 파이프라인 경로가 바뀌었으면 push로 update-portfolio가 1회 자동 실행된다. 성공 여부를 확인한다.
2. `official_history.json` 바이트 불변(기존 달), 신규 잠금이 예상과 같은지 확인한다.
3. 공식 목표 수치, `run_status.json`(ok, action), Telegram(상태 변화가 있을 때만), Pages 배포를 확인한다.

### 5.5 이상 징후가 있을 때
추가 코드 수정이나 재실행을 임의로 하지 않는다. 잠금 또는 공식 목표가 예상과 다르면 `PDS_HALT=1`을 걸고(② 7장) 보고한다. 운영 중단 여부는 소유자가 판단한다.

### 5.6 테스트에 대한 원칙
기존 테스트의 의미나 안전성 검증 범위를 줄이는 변경은 하지 않는다. 필요하면 먼저 보고하고 승인을 받는다.

---

## 6. 운영 정책과 주의사항

### 운영 정책
1. **실행 기준은 Official뿐이다.** WAIT·BLOCKED·운영자 중지 중에는 보유를 유지한다.
2. **Preview는 실행하지 않는다.**
3. **RB 100%는 Core 100%다.** 방어 모드로 해석하지 않는다.
4. **주문은 사람이 한다.** 이 시스템의 승인 범위는 목표 비중 산출과 안전장치까지다. 주문 자동화는 승인되지 않았고, 하려면 별도 설계·검증·승인이 필요하다. 첫 3~6개월은 실시간(LIVE) 잠금 기록을 쌓으며 관찰한다.
5. 운영 설정: `ADAPTIVE_MODE`는 `reference_only`(기본) 또는 `core_only`만 운영에 쓴다. `OFFICIAL_REQUIRES_F2R_PUBLISHED`·`OFFICIAL_REQUIRES_AUTHOR_CORE`는 워크플로에서 "1"로 고정돼 있고, 바꾸려면 PR이 필요하다(코드의 "0" 비상 해제는 쓰지 않는다).
6. 권한: 협업자를 두지 않는다, classic PAT를 쓰지 않는다, GitHub App은 필요할 때만 이 저장소에 한정한다, 2단계 인증을 쓴다.
7. **`docs/data`는 사람이 직접 고치지 않는다.** 잠금·감사·해제 기록은 추가 전용이다. 삭제·수정이 꼭 필요하면 `PDS_HALT`를 건 상태에서, 사유를 적은 별도 PR로 소유자의 명시 승인을 받아 한다.
   - 주의: 파이프라인의 추가 전용 검사는 **한 실행 안에서** 기존 기록이 바뀌는 것만 막는다(실행 시작 때 읽은 파일과 비교) [코드]. 사람이 커밋으로 바꾼 파일은 다음 실행이 새 기준으로 그대로 읽는다. 사람의 변경을 막는 것은 PR 검토와 CI(실데이터 테스트의 원작자 Core 대조 개월 수 ≥ 116 등)뿐이다.
   - 마지막 잠긴 달을 지우면 다음 실행이 그 달을 다시 판정한다(마감이 지났으면 BLOCKED). 중간 달을 지우면 빈 달이 되어 다시 채워지지 않는다 [코드 판독].

### 주의사항
- 원작자가 F2R JSON·워크북의 주소·형식·공개 시각을 바꾸면 매달 대기 → 보류가 될 수 있다(안전 쪽 실패). 원작자 의존이 이 시스템의 가장 큰 운영 위험이다.
- 10일 예약 실행이 23:59:59 UTC를 넘겨 시작되면 자료가 완비돼도 보류된다. 늦으면 수동 실행으로 대응한다(② 9.1절).
- 운영자 중지는 실행 시작 때 한 번 읽힌다. 이미 돌고 있던 실행은 막지 못한다(② 7.3절 절차).
- 1인 저장소의 수동 해제 승인은 본인 재확인이다. 계정 탈취·PAT 유출은 막지 못한다.
- Telegram이 설정되지 않으면 알림이 조용히 생략된다. 실패 메일을 함께 켠다.
- 추이 이력(116개월)은 사후 재구성이며 두 규칙이 섞여 있다. 성과 평가에는 앞으로 쌓일 LIVE 기록만 쓴다.
- 잠금 파일의 원본은 git 이력뿐이다. 현재 코드로 다시 설치하면 같은 이력이 나오지 않는다.
- IRP 매수 가능 여부는 계좌별 확인 목록(`IRP_VERIFIED`: 삼성 = 소유자 확인, 농협 = 농협 상품몰 운용상품조회 266종)으로 관리한다. 규정상 위험·안전 분류는 상품 유형(채권형 = 안전) 기준이며, 매수 화면의 분류 표시로 최종 확인한다.

---

## 7. 문서·화면과 실제 구현의 차이

실제 구현을 기준으로 적었다. 이 PR에서는 고치지 않았다(문서 추가만). 고칠지는 8장 과제로 소유자가 정한다.

| # | 위치 | 적혀 있는 것 | 실제 구현 | 영향 |
|---|---|---|---|---|
| R1 | README 설치 3단계 | Workflow permissions: **Read and write** | 같은 README 체크리스트 4는 기본 **읽기 전용**을 권장. `update.yml`이 `run` 작업에 `contents: write`를 직접 선언 | 설정 혼동. 체크리스트(읽기 전용)를 따른다 |
| R2 | README 롤백 5단계 | 예약 시각 "**매일** 22:40 UTC, 금요일 포함" | 매월 28~31일, 1~10일, 금요일 22:40 UTC만. **해소**(2026-12-22 README 정정) | 재활성화 시각 판단 |
| R3 | README 운영 원칙 "감사 기록" | `official_events.json`에 OPERATOR_HALT를 남긴다 | 중지 실행은 그 파일을 쓰지 않는다. `run_status.json`의 `notify`·`recent`에만 남는다 | 중지 이력 찾는 위치 |
| R4 | README "실행 결과 기록·전달" 표 | Telegram 미설정 → `run_status.json`·아티팩트의 `delivery: skipped_no_telegram_secret` 기록 | 토큰이 없으면 알림 단계가 건너뛰어져 `delivery`가 기록되지 않는다. `skipped_no_telegram_secret`은 토큰만 있고 채팅 ID가 없을 때 기록되며, 그것도 커밋 뒤에 쓰여 아티팩트에만 남는다(전달 성공 `sent`도 같음, 실패만 추가 커밋) | 미설정·전달 여부를 저장소 `run_status.json`으로 판단할 수 없다 |
| R5 | README "실행 모드" 표의 pytest 줄 | "main 대비 전후 비교", "`PDS_LIVE_TEST=1`이면 실데이터 116개월 전후 비교" | PR #2 이후: 비교 기준은 PR 대상 커밋·분기점(참고 보고). 116개월 v1.0 전후 비교는 `v10_migration` 옵션. `PDS_LIVE_TEST=1`의 기본 실데이터 테스트는 커밋된 잠금 위 실행(필수)과 분기점 대비 회귀(참고) | 테스트 의미 오해 |
| R6 | README 수동 해제 | "화면 분류 `RECONSTRUCTED`" | `record_class`는 `portfolio_latest.json` `history`에만 있고 대시보드에 표시되지 않는다 | 화면에서 확인 불가 |
| R7 | README Fail-closed | "출력 5개 … 한꺼번에 기록", "어떤 파일도 쓰지 않는다" | 모든 검사 뒤 파일마다 임시 파일→교체로 차례로 쓴다. `unrate_cache.csv`는 수집 단계에서 먼저 갱신되고, 실패한 실행은 워크플로 커밋 단계가 되돌린다(로컬 실행에서는 남을 수 있음) | 거의 없음(저장소 기준으로는 fail-closed 유지) |
| R8 | README 체크리스트 4 | "Allow 소유자, and select non-소유자, actions…" | GitHub 원문 "Allow *소유자 계정명*, and select non-*소유자 계정명*, actions and reusable workflows"가 번역 중 섞인 문구 | 표현만 |
| D1 | 대시보드 미국 탭 안내문 | "월말 신호 후 첫 미국 거래일 종가 근처 체결 가정" | 운영 규칙상 공식 확정(월말 2~8일 뒤, 최대 10일) **뒤에만** 리밸런싱 | 체결 시점 오해 |
| D2 | 대시보드 IRP 탭 | (표시 없음) | Core/Adaptive 기준이 추이 탭 토글을 따른다 | RB = 1이면 영향 없음 |
| C1 | `run_pipeline.py` 맨 위 설명 | Outputs 3개, "written together" | 운영 출력은 잠금·원장·감사·해제·화면 5개(+ 실업률 캐시), 순차 기록 | 표현만 |
| C2 | `tests/_harness.py` 설명 | `load_base()`: 기본 main | 기본은 v1.0 고정 커밋 `88decb7`(`V10_BASELINE`) | 표현만 |
| C3 | `tests/test_equivalence.py` | 원작자 Python과 슬리브 비교 | 원작자 FAA를 canonical 방식으로 부르는데 엔진 기본은 legacy → `ADAA_REPO`를 주면 FAA 비교가 실패할 수 있음. 환경변수가 없으면 메시지만 출력하고 통과로 끝남 | 옵션 테스트 신뢰도 [미확인: 실행 안 함] |
| V1 | 검토서 §3·§3-E | 운영자 중지 알림 "월 1회" | **중지가 시작될 때 1회**(직전 성공 실행이 중지가 아닐 때) | 알림 횟수 |
| V2 | 검토서 §5-1 | 오프라인 78 passed, 2 skipped | PR #1 시점 수치. 현재 main(`e6b1822`): 79 passed, 10 skipped(v1.0 옵션 7·실데이터 2·롤백 대상 1 건너뜀) | 수치 갱신 |
| V3 | 검토서 §6 | 예약 실행 월 약 18회 | 같은 시각 cron이 겹치는 날 중복 실행 여부 [미확인] | 거의 없음 |
| V4 | 권고안 R1~R5 | `core_only`+경보+입력 검증, `reference_deferred`, 꼬리위험 경보, 회전율 60% 보류 | 반영: `reference_only` 기본, `core_only` 모드, 가격 무결성 검사, 원작자 행 검사. **미반영**: `reference_deferred`(대신 잠금 자체를 공식 자료까지 대기), 꼬리위험 경보(`tail_alert`), 회전율 60% 보류, 원작자 공개물 일일 스냅샷 수집기, IRP 별도 `core_only` | 권고안을 현재 기능으로 오해 |
| V5 | `PDS_역추적_결과.md` "운영 상태" | Preview 2026-11은 원작자 공개 Preview 기준, `reference_then_proxy` 운영 | PR #1 이후 Preview는 항상 RB = 1(`CORE_DEFAULT_PREVIEW`), 기본 `reference_only` | 문서 시점 차이 |

---

## 8. 미해결 과제

| 우선 | 과제 | 담당 | 상태(2026-12-26) |
|---|---|---|---|
| 1 | 테스트 시한성 결함: `test_real_committed_lock_is_preserved`의 "마지막 잠금 = 2026-10" 전제(2026-11 실제 잠금 뒤 모든 CI 실패 예정) | – | **해결 완료**: PR #4(`e6b1822`, 2026-11-27 병합). 커밋된 잠금 기준으로 일반화, 2026-11·12 잠금 복사본에서 79 passed(3.3절) |
| 1 | Telegram 시크릿 등록·시험(② 6장). **12/1 07:40 KST 전** | 소유자 | **완료.** 첫 운영 알림 전송 2026-12-01 11:13 UTC(단계 로그 `sent`). 12-02·12-03 상태 알림, 12-15 실패 알림·백업 파일 4개도 전송됨 |
| 2 | Actions 실패 이메일 알림 | 소유자 | 미확인 |
| 3 | Ruleset `main-protect`, 환경 `pds-manual-release` | 소유자 | **완료.** 2026-12-22 `ops-audit`에서 삭제·강제 푸시 금지, 필수 검토자, 관리자 우회 끔, 배포 브랜치 제한 확인. 수동 해제를 실제로 해 본 적은 없음 |
| 4 | Actions 기본 권한 읽기 전용 + 설정 뒤 봇 커밋 확인 | 소유자 | 미확인(`ops-audit`가 읽을 수 없어 화면에서 직접 확인해야 함) |
| 5 | 임시 브랜치 4개 삭제(1장). G-07: main에 병합된 3개는 ③(에이전트), `probe-token-permissions`는 ②(소유자) | 에이전트 / 소유자 | 병합된 3개 삭제됨. `probe-token-permissions`만 남아 있음(2026-12-26 확인) |
| 6 | `ops-audit` 수동 실행, 전체 ✅ 확인 | 소유자 | 실행함, 전체 ✅는 아님. 2026-12-22 결과 ⚠️ 1건: PR #31 브랜치에서 main을 합친 커밋 `efbb318`이 `docs/data`를 바꾼 것으로 잡힘. 내용은 main의 봇 데이터와 같아 실제 변경은 없음. 2027-01-24쯤 35일 창에서 빠지므로 01-11 정기 점검에는 다시 나올 수 있음. **도구가 최근 100건만 읽는 한계가 있음**: 그때 35일 구간의 커밋은 132건이었고, 읽지 못한 32건에 PR 없는 11-25 초기 직접 커밋 6건이 있음(2건은 `docs/data`도 바꿈). 도구 수정은 별도 PR |
| 7 | 첫 실제 운영 검증 12/1~12/11(② 3.2절 체크리스트) | 소유자 | 운영 결과 확인: 대기 12-01 → 불일치 12-02 → 잠금 12-03(PR #11 병합으로 시작된 push 실행). 그 기간 예약 실행도 모두 성공했으나, 예약 실행이 새 잠금을 만든 사례는 아직 없음. 체크리스트 항목별 확인 기록은 없음 |
| 8 | 7장 차이 R1~R8, D1~D2, C1~C3 정정 여부 결정(정정하면 별도 PR) | 소유자 결정 | R2만 해소(2026-12-22). 나머지 미결(WBS 10.7 보류) |
| 9 | Actions Node 24 버전 갱신 PR(checkout@v6, setup-python@v6, upload-artifact@v6) | 소유자 병합 승인 | 완료. PR #30 병합(2026-12-15 07:31 UTC, `e61b5dc`). 병합 직후 update-portfolio 1회 실패(파이프라인 단계), 다음 실행(`9bae4d0`)부터 성공 |
| 10 | `requirements.txt` 버전 고정(재현성) | 소유자 병합 승인 | 완료. PR #31 병합(2026-12-20 12:18 UTC, `088f0b9`). 직접 의존 4개를 12-12 운영 실행 설치 버전으로 고정. 병합 뒤 update-portfolio 성공, 잠금 파일 blob `a7da0e3` 불변, Pages 성공 |
| 11 | LIVE 기록 3~6개월 축적 후 운영 평가. 주문 자동화 여부는 그 뒤 별도 결정 | 소유자 | 관찰 중 |
| 12 | 원작자 공개 시각·형식 감시(공개물 스냅샷 수집기, 권고안 §5) | 제안 | 1단계 완료. PR #38 병합(2026-12-17 00:35 UTC, `61da820`). `tools/author_watch.py`가 ① 4.3절 `author_watch.json`에 공개 지연·멈춤 의심·방식 변경 기록(참고용). 원본 파일 스냅샷 보관은 하지 않음(G-06 질문 4). Telegram 알림 연결은 1월 잠금 주간 뒤 착수(D-P8) |
| 13 | 원작자 워크북 유니버스 변경 대응: 12-15 워크북이 DBC 열을 PDBC로 바꾸고 USDU를 더함(모델 ADAA_INTEGRATED_USD_V3_0). 1단계: V3 연결 대조로 원작자 대조 복구, 매매 목표는 V2 유지(3.6절). 2단계: V3 목표로 전환할지·언제부터인지는 DF 규칙 실데이터 검증과 원작자 운영 반영 확인 뒤 소유자 결정 | 담당 에이전트 조사, 적용 시점은 소유자 | 가드 병합(PR #32). 1단계 완료: PR #34 병합(2026-12-15 10:04 UTC, `6da9ffb`). 2단계: DF 규칙 시세 재현 115/115(`pm/reports/2026-12_DF규칙_시세재현.md`), V3 그림자 계산 병합(PR #40, 정보용), IRP 대체 추적 차이 측정(`pm/reports/2026-12_DF_IRP대체_검토.md`, 대체 종목은 미정). 전환 결정은 미결 |
| 13-1 | 10일 마감과 예약 지연 여유(약 80분) 검토 | 제안 | 지연 실측 완료(17건, 3.0~23.1시간). 당분간 ② 3.3절 수동 확인으로 보완. 예약 시각·마감 규칙 변경은 미착수 |
| 14 | 대시보드에 `record_class`·빈 달·감사 기록 표시 검토 | 제안 | 미착수 |
| 15 | 봇 데이터 별도 브랜치(`data`) 분리 후 main에 PR 필수 규칙 적용(더 강한 보호) | 나중 대안 | 미착수 |
| 16 | IRP 대체 ETF의 규정상 분류·매수 가능 여부 확인 | 소유자 | 매수 가능: 농협 대체 4종 확인(2026-12-13, 이슈 #27). 분류: 468630은 삼성 IRP 화면에서 투자한도 100%(안전자산)로 확인, 농협 화면 표시는 1월 주문 때 확인(WBS 6.9). 나머지 종목의 분류 확인 기록은 찾지 못함 |
| 17 | `adaptive-research` 연구 코드 보존 위치 결정(현재 번들 파일만) | 소유자 | 미결 |
| 18 | `test_equivalence.py` 원작자 비교 실행 확인(C3) | 제안 | 미확인 |
