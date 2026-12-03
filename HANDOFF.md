# 개발 인수인계

최종 업데이트: 2026-12-03 / Codex

## 1. 현재 버전과 작업 목표

- 프로그램: **v0.6.3**. 실제 `business_core.py:37`의 `VERSION`, `webapp/package.json`, 최신 버전 이력을 대조했습니다.
- 실제 저장소: `C:\Users\CS_Play_01\Desktop\codex\coupang-manager`.
- 현재 작업: Codex/Claude Code 교대 개발 규칙과 인수인계 문서 정비. 앱 기능 추가 작업은 진행 중이지 않습니다.
- 기존 v0.6.3 목표(통합 대시보드·매출 비교 상품 연결·계층형 사이드바)는 구현 및 로컬 적용 완료 상태입니다.
- 검증·임시 작업 폴더: `C:\Users\CS_Play_01\Documents\ChatGPT\쿠팡 관리 프로그램 2\dashboard-v063`.
  이 폴더는 검증 기록과 이전 작업용 사본입니다. 다음 개발은 실제 저장소의 최신 코드/Git 상태를 기준으로 시작해야 합니다.

## 2. 완료한 기능

- 어제 잠정 매출·판매량, 전일 증감·증감률, 최근 5일 추세, 옵션별 증가/감소 TOP 5.
- 최근 30일 수집 완료율, 미수집/검증 필요 날짜 구분, 상품·가격·매출 확인 필요 목록.
- 기존 `daily_comparison.build_report`와 `read_models.daily_api_totals` 재사용. 동일 날짜·출처·판매방식·옵션 범위의 장부 대조.
- 옵션 ID+배송방식으로 상품 이동. 중복 관리 행 선택창, 정확한 행 선택 및 묶음 펼침, 검증된 쿠팡 링크와 ID 복사.
- 계층형 메뉴: 대시보드 / 상품 관리(현황·관리·모델 마스터) / 로켓그로스(현황·입고) / 매출 분석(일일 매출·매출 비교) / 마진 관리 / 데이터·설정.
- 메뉴 펼침·선택, 비교 날짜, 검색·필터·정렬·페이지 상태 저장. 기존 F5/Esc, 다중 비모달 창, 상세·수정·이력, 표 기능 유지.
- 이번 문서 작업: `AGENTS.md`, `HANDOFF.md` 신설. `VERSION_HISTORY.txt` 중간의 오래된 현재 버전 표기를 0.6.3으로 정정. 코드·운영 DB·API 키는 수정하지 않았습니다.

## 3. 진행 중인 기능과 정확한 위치

**미완료 코드 수정은 없습니다.** 다음 점검 또는 개선 시 아래 구현부터 확인합니다.

| 기능 | 파일·함수 |
|---|---|
| 대시보드 읽기 집계/확인 항목 | `webapp/dashboard_read.py:67` / `build` |
| API·장부 대조 | `webapp/dashboard_read.py:51` / `ledger_check` |
| 링크 검증·정확한 상품 후보 | `webapp/dashboard_read.py` / `verified_link`, `candidates`, `enrich_report` |
| 서비스·인증된 API 연결 | `webapp/service.py:156` 이후 / `compare`, `operations_dashboard`, `product_candidates`; `webapp/backend.py` |
| 대시보드 화면 | `webapp/src/pages/OperationsDashboard.tsx` / `OperationsDashboard` |
| 공통 매출 카드·추세·순위·버튼 | `webapp/src/components/SalesSummary.tsx` / `SalesKpis`, `SalesTrend`, `SalesRankings`, `OptionActions` |
| 메뉴·상품 이동 | `webapp/src/main.tsx:71` / `navigate`, `openOption`; `components/Sidebar.tsx` |
| 비교 및 수집 상태 | `webapp/src/pages/Sales.tsx:21` / `Comparison`, `Coverage` |
| 대상 상품만 표시·선택 | `webapp/src/pages/Products.tsx` / `Products`, `Grouped` |
| 사용자 설정·조회 캐시 | `webapp/src/preferences.ts`, `webapp/src/pageSupport.tsx` / `useData` |
| Chrome 우선 실행 | `webapp/launcher.py:24` / `open_browser` |

줄 번호는 이번 문서 작성 때 확인한 값이며 이후 변경될 수 있습니다.

## 4. 남은 작업과 우선순위

- **P1 / 배포 이력:** 로컬 v0.6.3 커밋/태그는 아직 푸시하지 않았습니다. 사용자가 푸시를 요청하면 당시 실제 Git 상태와 원격 상태를 다시 확인하고 진행합니다.
- **P1 / 사용 확인:** 사용 중 보고되는 문제를 우선 재현합니다. 현재 새 기능 개발 지시 또는 재현된 미해결 v0.6.3 오류는 없습니다.
- **P2 / 미실행 검증:** 실제 Excel에 붙여넣는 왕복 확인, 컬럼 너비 마우스 드래그 검증은 별도 확인이 남아 있습니다. v0.6.2에서 키보드 너비 변경은 확인했지만 자동화로 마우스 드래그를 재현하지 못했습니다.
- **P2 / 다음 기능 후보:** 장부 차이 옵션의 원인별 설명, 선택 기간 추세, 확인 항목별 작업 완료 흐름. 확정된 개발 지시는 아닙니다.
- **기존 제한:** 취소·반품 차감 자료와 쿠폰가 자동 수집은 구현된 것으로 간주하지 마세요. 원본 단가표의 열 매핑 검증은 `STABILIZATION_V061.md`를 다시 확인해야 합니다.

## 5. 수정 파일과 Git 정보

이번 작업 시작 당시 직접 확인한 상태:

- 문서 정비 시작 당시: `main`, 작업 트리 깨끗함. 이후 문서 3개 파일 변경을 보존한 채 `codex/collaboration-handoff` 브랜치를 생성하고 전환했습니다.
- 기능 커밋: `011e2861be5b6cd6033cb13b72e62527303ab2cb` (`v0.6.3` 태그).
- 직전 버전: `34b4523` (`v0.6.2`). 로컬의 `origin/main` 추적 참조도 이 커밋이며 시작 시 `ahead 1`.
- 이번 작업에서는 원격 fetch/조회/푸시를 실행하지 않았습니다. 원격 서버의 최신 상태와 로컬 추적 참조를 동일하다고 단정하지 마세요.
- v0.6.3 기능 커밋은 28개 파일 변경. 정확한 목록은 `git show --stat 011e286` 및 `DASHBOARD_V063.md`의 수정 파일 목록으로 확인합니다.
- 이번 문서 변경: `AGENTS.md`(신규), `HANDOFF.md`(신규), `VERSION_HISTORY.txt`(현재 버전 표기 정정).
- 이번 문서 변경 3개 파일은 미커밋 상태로 남깁니다. 이번 작업에서 커밋·푸시는 실행하지 않았으며 v0.6.3 기능 태그도 이동하지 않았습니다.

## 6. 실행한 테스트와 결과

### v0.6.3 개발·적용 시 실행한 기록

- Python: 기존 회귀 235, 웹 26, 안정화 13, v0.6.2 UI 4, 신규 대시보드 16 = **294개 통과**.
- 프론트엔드: 기존 표 14, React 렌더링 7 = **21개 통과**.
- TypeScript 타입 검사, Vite 빌드 통과.
- 같은 복사 DB에서 최근 30일 API/장부 매출·판매량·옵션 집합 일치. 기존 9개 조회 결과 동일.
- 적용 직후 19개 운영 DB 테이블의 행 수·내용 해시 보존 및 SQLite 무결성 확인.
- 브라우저: 1600×900·1920×1080, 상품 정확 이동, 중복 선택창, 메뉴/날짜/검색 복원, Esc, 복수 작업창 확인. 초기 일부 검증은 Chromium/웨일에서 진행했으며 사용자 지시 후 실제 Chrome으로 바꾸어 최종 화면·상품 이동을 확인했습니다.
- 실제 쿠팡 전체 동기화, EXE 빌드, OS Excel 붙여넣기 왕복 검증은 실행하지 않았습니다.

검증 근거:

- 저장소: `DASHBOARD_V063.md`, `tests/test_dashboard_v063.py`, `webapp/tests/dashboard.test.cjs`.
- 검증 폴더: `legacy-test.log`, `web-test.log`, `stabilization-test.log`, `data-verification.json`, `deployment.json`, `chrome-live-1600.png`, `chrome-live-1920.png`.
- 적용 직전 백업: `%APPDATA%/CoupangManager/backups/before-v063-20261201-153231`.

### 이번 문서 작업에서 직접 수행

- 실제 버전 값, 서비스·화면·링크 구현, Git 상태/최근 커밋/기능 변경 목록 확인.
- 보관된 회귀 235개·웹 26개·안정화 13개 테스트 로그의 통과 결과 확인. 나머지는 이전 개발 턴 실행 기록이며 이번에 재실행하지 않았습니다.
- 문서만 변경하므로 앱 테스트·빌드·브라우저 검증은 재실행하지 않았습니다. 문서 diff와 공백 오류 검사로 마무리합니다.

브랜치 분리 확인: `codex/collaboration-handoff` 생성·전환 성공. 기존 문서 변경 3개 파일 유지. 기능 코드 변경이 없어 앱 테스트는 재실행하지 않았습니다.

## 7. 오류·주의사항

- 문서의 오래된 `현재 버전: 0.6.2` 한 줄을 발견해 실제 코드와 같은 0.6.3으로 정정했습니다. 프로그램 버전을 새로 올린 작업이 아닙니다.
- 매출은 로켓그로스 출고 주문 API의 **한국시간 결제일 기준, 취소·반품 차감 전 잠정치**입니다. 판매자배송/수동/Excel 출처를 섞지 않습니다.
- 미수집·검증 필요와 실제 0을 구분합니다. 다른 옵션의 productId/링크를 대입하거나 이름 유사도로 매칭하지 않습니다.
- 운영 DB: `%APPDATA%/CoupangManager/coupang_manager.db`. DB·API 키 변경/삭제 금지. 이 문서에 키·토큰 값은 기록하지 않습니다.
- 실행: 기존 `RUN_WITH_PYTHON.cmd` 또는 바탕화면 아이콘 → localhost:18741. 인증 토큰을 우회하거나 문서에 노출하지 않습니다.
- **Chrome만 사용**합니다. 브라우저 도구에서 웨일도 Chrome 계열로 보일 수 있으며 ID가 바뀝니다. 프로필·실제 탭을 확인하세요.
- 기존 Tcl 화면 테스트는 제한된 실행 환경에서 오류/건너뜀이 났고 정상 Windows 환경에서 235개 모두 통과했습니다. 환경 실패와 제품 실패를 구분하세요.
- 검증 폴더의 `deploy_v063.py`, `commit_v063.py`, 이전 패치 스크립트는 이미 실행했습니다. 다음 AI가 무조건 재실행하면 기존 변경을 덮거나 중복 적용할 수 있습니다.
- 문서나 이전 AI의 성공 설명만으로 현재 정상이라고 판단하지 말고, 다음 작업 시 실제 코드·Git diff·필요한 테스트로 재확인합니다.

## 최신 인계: main 순차 개발 전환 (2026-12-03)

이 절이 앞선 브랜치·미커밋·미푸시 설명보다 우선합니다.
- 목표: v0.6.3을 유지하며 두 AI가 main에서 순차 개발하는 방식 적용.
- 확인: 기존 미커밋 파일은 AGENTS.md, HANDOFF.md, VERSION_HISTORY.txt 3개로 모두 앞선 Codex 문서 작업입니다. 사용자에게 보고하고 보존합니다.
- 원격 fetch 결과: origin/main은 34b4523이며 로컬 main에만 011e286이 있습니다. 원격 추가 변경은 없습니다.
- 변경: AGENTS.md에 main 순차 개발, 시작 시 pull --ff-only, 종료 시 커밋/push, 강제 push 및 hard reset 금지 규칙 추가.
- 반영 순서: 문서 변경 커밋 → main 전환 → pull --ff-only → Codex 브랜치 fast-forward 병합 → main push. 실패 시 중단하고 보고합니다. 최종 커밋/원격 반영은 git log와 원격 상태로 확인합니다.
- 수정 파일: 위 문서 3개만. 기존 기능 커밋 011e286도 main push 대상입니다. 별도 개발 브랜치는 삭제하지 않습니다.
- 테스트: Git 변경 내용 및 diff --check 검사. 앱 코드 변경이 없어 앱 테스트는 재실행하지 않습니다.
- 남은 기능/검증 항목: 위 4절 유지. 운영 DB와 API 키는 접근·변경하지 않았습니다.
