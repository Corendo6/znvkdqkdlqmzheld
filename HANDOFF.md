# 최신 인계 — v0.8.10 재실행 시 예전 서버 자동 교체 (2026-12-23 / Claude Code)
1. 버전/목표: v0.8.10. main 1e93adc 기준. 사용자가 재실행했는데도 v0.8.9 수정이 적용되지 않던 문제 해결.
2. 원인/완료: 브라우저를 닫아도 서버는 유지되고, launcher는 잠금이 있으면 기존 서버에 창만 열었음(운영 서버 09:31 시작, /health 0.8.8 확인). 이제 /health 버전이 디스크의 core.VERSION과 다르면 /api/shutdown 후 잠금을 얻어 새로 시작. API 조회 중이면 안내만 하고 유지.
3. 위치: webapp/launcher.py replace_outdated/acquire/main. 진행 중 없음.
4. 남은 작업: 사용자가 운영 프로그램을 재실행해 적용 확인. ReuseContractTests 3건 및 아래 v0.8.9의 보류 항목 유지.
5. Git: 커밋 fix(launcher): replace an outdated running server on relaunch (v0.8.10). 수정: launcher.py, tests/test_launcher_restart.py, 버전2개, 문서3개. 최종 SHA/푸시는 git log/status 확인.
6. 직접 검증: DB 사본·별도 APPDATA·포트 18801에서 실제 v0.8.8 서버 → 새 버전 교체, 상품 #408 미리보기 오류 재현 후 마진 1,149원 정상, 같은 버전 재실행 시 서버 유지 확인. Python367 중 기존 고정 비교 3건만 실패. 화면 코드는 변경 없어 Node/빌드/Chrome은 이번 미실행.
7. 주의: 교체 판단은 버전 번호 기준이므로 서버 코드를 바꾸면 반드시 VERSION을 올릴 것. 운영 서버/DB/키는 직접 변경하지 않음.

---
# 최신 인계 — v0.8.9 판매자배송 마진 필수값 축소 (2026-12-23 / Claude Code)
1. 버전/목표: v0.8.9. main 5c739d5 기준. 판매가·원가·배송비·수수료만으로 마진 표시(사용자 요청).
2. 완료: 수취 배송비/주문당 수량/포장비를 선택 입력으로 변경(미입력 시 계산에만 0/1/0 적용, 저장 안 함). 판매자배송 margin_refs가 있는 상품의 미리보기·저장이 항상 '계산 기준이 변경됐습니다'로 거부되던 기존 오류 수정(sqlite3.Row가 메모리 주소로 해시됨 → dict 변환).
3. 위치: webapp/margin_management.py OPTIONAL_DEFAULTS/calculate/snapshot, Margin.tsx MarginTable(filters)/MarginEditor(optional). 진행 중 없음.
4. 남은 작업: P1 test_web_application.ReuseContractTests 3건 실패 정리(아래 6). 2026-12-11 코드 리뷰 지적 중 상품 동기화 중복 행(vendorItemId 없는 판매자배송 옵션), 백업 무제한 누적, 매출 파일 재가져오기 중복 합산은 사용자가 보류(이후 Codex 변경으로 해결됐는지는 미확인).
5. Git: 커밋 fix(margin): require only price, cost, shipping and commission (v0.8.9). 수정: margin_management.py, Margin.tsx, tests/test_margin_v080.py, 버전2개, 문서4개, 웹 빌드. 최종 SHA/푸시는 git log/status 확인.
6. 직접 검증: Python363 실행, 3건 실패(_apply_revenue_exposure_map, _sync_product_data, 재고 순수 함수의 v0.5.0 고정 비교 — v0.8.7·v0.8.8에서 바뀐 함수, 이번 변경 파일 아님). 그 외 통과. Node7파일, TypeScript/Vite 통과. 운영 DB 읽기 전용 사본으로 Chrome에서 입력·비교·저장·목록 표시, 예전 '포장비' 필터 → 전체 전환 확인. httpx2는 임시 폴더에서만 사용(.venv-web 미변경). 운영 앱에서는 미확인.
7. 주의: 운영 DB/키 미변경. backend 변경이므로 서버 재시작 필요(자동 재시작 안 함). 로켓그로스 계산은 그대로(사이즈·요금표 필요).

---
# 최신 인계 — v0.8.8 노출 ID 추적 복구 (2026-12-22 / Codex)
1. 버전/목표: v0.8.8. main98dde5d 위에서 기존 ID 변경 수집과 미확인 알림 복구.
2. 완료: 상세/목록의 동일옵션 증거 갱신, 기존 ID 있는 옵션도 최근 매출 보완, 수동 링크 보호와 관측 상태 분리, 중복/역행/충돌 차단, 실제 이벤트 기준 변경 건수.
3. 위치: exposure_tracking.observe, business_core._merge_api_products/_apply_revenue_exposure_map/_sync_product_data. 구현 중 없음. 상세 EXPOSURE_TRACKING_V088.md.
4. 남은 작업: 실제 사용자 재실행 후 상품/전체 조회 결과 확인. API 증거 미제공/동일 날짜 충돌은 계속 미확정. 웹108/httpx2 및 과거 보류 항목 유지.
5. Git: main clean/pull 최신 확인, v088-before.zip 백업 및 사본 검증. 커밋 fix(exposure): track verified ID changes and preserve manual links (v0.8.8). 수정 파일은 보고서 참조. 최종 SHA/푸시는 git log/status 확인.
6. 검증: Python253, Node7파일, TypeScript/Vite 통과. 신규11은 현재 BusinessService의 상세/전체동기화/대시보드 집계 포함. 추가 집계 assertion 후 신규11 재실행 통과. 테스트 fixture 초기 오류 수정 후 성공. 웹108/실제 Chrome/운영 API 동기화 미실행.
7. 주의: 운영 DB/키 미접근, 스키마 변경 없음. settings 관측 키는 향후 정상 수집 시 저장. 수동 링크는 그대로이며 알림은 관측 ID 기준. 상품 또는 전체 API 조회에서만 수집, 서버 재실행 필요. 자동 재시작 안 함. 과거 변경 시각/미관측 이력 생성 금지. 매출 fallback 확대에 따라 조회 시간 증가 가능.

---
# 최신 인계 — 노출 ID 추적 점검 (2026-12-22 / Codex)
1. 버전/목표: v0.8.7 유지, main6d9f64b 기준 변경 알림0건 원인 확인.
2. 완료: 운영 DB 읽기 전용 집계와 현재 business_core 메서드의 메모리 DB 재현. 기존 ID 무조건 우선/빈 ID만 fallback/기존 ID 시 이벤트 분기 도달 불가 확인.
3. 진행 위치: 제품 수정 미착수. business_core._merge_api_products, _sync_product_data, _apply_revenue_exposure_map. 보고서 EXPOSURE_TRACKING_AUDIT_20261222.md.
4. 다음 P1: 수동 링크 보호와 관측 변경 알림 분리, 동일 옵션 검증/최신 증거 기준, 중복·충돌·역행 방지. 실제 WING와 옵션별 대조 및 전체 누락 건수는 미확인.
5. 파일/Git: HANDOFF와 점검 보고서만 변경. 커밋 docs: record exposure change tracking audit. 제품 코드/버전 변경 없음.
6. 검증: DB 이벤트85건 전부확인, 마지막11/17; 실제 메서드 합성 재현에서 새 이력1/알림0/현재ID불변. 전체 테스트·빌드·브라우저 미실행. 기존 노출보존 테스트는 legacy_backup 대상이므로 후속 작업에서 실제 경로 테스트 필요.
7. 주의: 운영DB mode=ro 집계만 수행, 데이터/키 미변경, API 호출 안 함. 현재 알림0은 변경없음을 보장하지 않음. 과거 미관측 이벤트를 임의 생성하지 말 것.

---
# 최신 인계 — v0.8.7 ESC 창 우선 처리 (2026-12-21 / Codex)
1. 목표: 열린 창에서 ESC가 뒤 화면 검색을 지우는 오류 수정.
2. 완료: 검색창이 열렸으면 검색창만 닫기, 그 외 보이는 최상단 작업창의 기존 닫기 버튼 실행. 창이 없을 때만 검색 해제. 반복 keydown 차단.
3. 위치: main.tsx ESC effect, dialogEscape.closeFrontDialog. 미저장 확인 취소 시 배경 동작 없음. 진행 중 없음.
4. 남은 검증: 실제 Chrome 다중 창/미저장 대화상자 재검증 미실행. 이전 보류 항목 유지.
5. Git: main clean/pull 최신, before-esc.zip 백업. 커밋 fix(ui): handle Escape in the front dialog before background search. 수정 main/helper/test/문서/빌드. 최종 SHA는 git log 확인.
6. 테스트: TypeScript/Vite 통과, Node 테스트7파일 통과(기존56검사 및 신규 ESC5상황). Python 미실행(UI만 변경).
7. 주의: 운영 DB/API/계산 미변경. 편집 저장 후 Ctrl+R 적용. 검색창 ESC는 창만 닫으며 검색어 유지; 창 없이 다시 ESC하면 검색 해제.

---
# 최신 인계 — v0.8.7 재고 API 음수 판매량 처리 (2026-12-21 / Codex)
1. 버전/목표: v0.8.7. main 0ecdae9 기준. API 전체/재고 조회 중 '수량은 0 이상의 정수여야 합니다'로 중단되는 오류 해결.
2. 원인/완료: 실제 API가 30일 판매량 -1을 반환하는 것을 읽기 전용 조회로 확인. API 30일 판매량에 한해 음수 정수 원값 보존, 전체 페이지 계속 조회. 미수집/0/음수 구분. 양수 수요가 아니면 권장입고 미산정, 상세 상태 '쿠팡 제공 · 음수 확인'. 재고·수동 입고 수량은 기존 비음수 검증 유지.
3. 위치: inventory_core.whole_number(기본 정책 유지, 명시적 allow_negative), fetch_inventory, save_snapshot, replenishment, build_rows. 잘못된 값의 오류에는 옵션/필드 명시. 진행 중 없음. 상세는 INVENTORY_SIGNED_SALES_V087.md.
4. 남은 작업: 운영 프로그램 재실행 후 사용자가 재고 조회 필요. 음수의 업무상 의미는 공식 API 문서에 설명되지 않아 환불/취소 원인으로 단정하지 않음. 웹108 테스트 의존성(httpx2) 보류와 이전 보류 항목 유지.
5. Git: 시작 main clean/pull --ff-only 최신, 코드 v087-before.zip 백업 및 별도 사본 검증. 커밋 제목 `fix(inventory): preserve signed API sales without aborting sync (v0.8.7)`. 수정: inventory_core.py, tests/test_inventory_signed_sales.py, 버전2개, 이력/README/HANDOFF/보고서, 웹 빌드. 최종 SHA/푸시 상태는 git log/status 확인.
6. 직접 검증: 신규7 + 기존 비웹235 = Python242 OK, Node56 OK, TypeScript/Vite OK. 실제 API301옵션(음수 판매량2옵션) 전체 조회 및 메모리 DB 저장 성공. 테스트에서 페이지/429 재시도, 원값 보존, 잘못된 후속 응답 시 기존 snapshot 보존, 수동 음수 차단, 읽기 전용 행 생성 검증. Python 웹108/실제 브라우저 UI 재검증은 이번 미실행.
7. 주의: 운영 DB는 mode=ro로 인증 설정만 읽었고 키는 출력하지 않음. API GET만 사용, 운영 레코드/DB스키마/키/호출 제한·재시도 미변경. 수정 버전은 서버 재시작 필요. 자동 재시작/운영 DB 갱신 미실행. 진단 스크립트/실제 응답/테스트 userdata는 배포·Git 제외. legacy_backup 데스크톱 코드는 변경하지 않음.

---
# 최신 인계 — v0.8.6 로켓그로스 현황 엑셀형 배치 (2026-12-18 / Codex)
1. 버전/목표: v0.8.6. main `60a7f133cdfda3772687f64dddd2c9e9b5aa582f` 기준, 재고 판단에 필요한 기본 정보만 표시.
2. 완료: 상품·옵션 두 줄 고정 열, 재고/7일판매/권장입고 우선 8열, 보조 열 숨김, 대표 작업+더보기, 위험 수치만 붉게 강조, 미수집/0 구분. 이전 열 설정 별도 보존 및 이전/권장 전환.
3. 위치: Inventory.Inventory/inventoryCell, inventoryLayout, inventorySheet.css, InventoryRowActions, DataTable.TableInner의 선택적 표시 props. 진행 중 구현 없음. 자세한 파일/화면/검증은 INVENTORY_LAYOUT_V086.md.
4. 남은 작업: P1 Python 웹108은 현재 .venv-web에 httpx2가 없어 미실행. 테스트 전용 환경 구성 후 재실행 필요(운영 패키지 변경 안 함). 실제 사용자 자료/확대 배율 검증과 과거 보류 항목 유지.
5. Git: main clean/pull --ff-only 최신 확인. 작업 폴더 v086-before.zip 코드 백업, 사본 검증 후 변경 파일만 반영. 커밋 제목 `style(inventory): simplify Rocket Growth stock sheet (v0.8.6)`. 최종 SHA/원격 반영은 git log/status 확인. 변경 파일은 보고서 참조.
6. 직접 검증: TypeScript/Vite OK, Node56 OK, Python 비웹235 OK. 전체 Python 실행은 웹 모듈7개 import 실패(httpx2 미설치)로 실패했으며 이후 비웹235만 분리해 OK. 실제 Chrome headless 합성 자료에서 3해상도 전후 화면/가로 넘침 없음, 이전 설정 보존/복원/너비/고정/정렬/선택/검색/CSV/작업창/입고관리 이동 확인. 운영 DB 대조 및 저장은 미실행.
7. 주의: 계산/API/DB/키 미변경. 새 표 ID inventory:compact:v086, 이전 inventory 설정 보존. 복원은 현재 배치의 정렬·페이지·선택도 초기화(기존 공통 기능). 편집 저장 후 Ctrl+R 새로고침 필요, 서버 자동 재시작 안 함. 테스트 사본 userdata/임시 스크립트는 배포 금지. docs/v086 이미지는 합성 자료만 포함.

---
# 최신 인계 — v0.8.5 입고 검색 로켓그로스 한정 (2026-12-11 / Codex)
1. 버전/목표: v0.8.5. v0.8.4 b21a1d8 위에서 로켓그로스 입고 후보의 판매자배송 제외.
2. 완료: inbound/options가 배송방식 로켓그로스로 확인된 옵션만 반환. 자동 연결·행 내 후보·돋보기 검색에 동일 적용. 배송방식 미확인도 후보 제외. 기존 상품/입고 기록은 삭제·변경하지 않음.
3. 위치: webapp/service.py Application.catalog_options 읽기 쿼리, components/InboundEditor.tsx 검색 범위 안내. 진행 중 없음.
4. 남은 작업: 과거 인계 보류 사항 유지. 실제 Chrome 재검증은 이번 작은 조회 필터 변경에서 미실행.
5. Git: 시작 main clean/pull --ff-only 최신, 코드 v085-before.zip 백업. 커밋 제목 `fix(inbound): limit product lookup to Rocket Growth (v0.8.5)`. 수정: service.py, InboundEditor.tsx, tests/test_inbound_v070.py, 버전2개, 문서3개, 웹 빌드. 최종 SHA/원격은 git log/status 확인.
6. 직접 검증: Python 웹108, Node 51개 내부검사, TypeScript/Vite 통과. 로켓 옵션만 포함/같은 모델 판매자배송 제외/미확인 방식 제외/조회 후 원본 상품 불변 테스트. 기존 Python235는 이번 미실행.
7. 주의: 운영 DB/API 키·입고 저장/가져오기 로직 미변경. 예전 판매자배송 입고 기록은 유지. backend 변경이므로 편집 중인 내용을 저장한 뒤 프로그램 종료·RUN_WITH_PYTHON.cmd 재실행 필요. 운영 서버는 사용자가 작업 중이므로 자동 재시작하지 않음. 테스트 사본/DB/임시 스크립트는 배포 제외.

---
# 최신 인계 — v0.8.4 입고 상품 자동 검색 (2026-12-11 / Codex)
1. 버전/목표: v0.8.4. Claude v0.8.3 `6e0966c`의 탭 단위 검색어 저장 유지. 입고 편집에서 돋보기 없이 상품 연결.
2. 완료: 상품명/모델/옵션 ID 입력 시 행 아래 즉시 후보 표시, 350ms 후 정확히 일치하는 단일 옵션만 자동 연결. 상품명·옵션 ID·모델 및 등록된 박스당 수량을 채움. 부분 입력/여러 옵션은 직접 선택. 기존 모델/옵션 ID로 확인 가능한 누락 정보도 편집창에서 보완. 수량·메모·수동 포장값 보존, 자동 포장값은 옵션 변경 시 갱신. 돋보기 유지.
3. 위치: components/InboundEditor.tsx의 lookup/choose/identityInput/submit, inboundMatching.ts의 검색·적용·기존행 보완·저장검사. inbound.css 행 내부 후보 스타일. 구현 중 없음.
4. 남은 작업: 실제 대량 상품에서 후보 탐색 속도/키보드 동선 확인. 기존 v0.8.2/0.8.3 보류 항목 유지. 운영 DB에서 저장은 이번 검증에서 하지 않음.
5. Git: main clean 및 pull --ff-only 최신 확인. Git 코드 v084-before.zip 백업 후 검증 사본에서 작업. 커밋 제목 `fix(inbound): match products while typing and complete item fields (v0.8.4)`. 이 인계는 같은 커밋에 포함하며 최종 SHA/원격 반영은 git log/status 확인. 변경: 위 소스 3개, 신규 tests/inbound-matching.test.cjs, 버전 2개, README/VERSION_HISTORY/HANDOFF, 빌드 자산. 테스트 DB/임시 스크립트/운영 키 제외.
6. 이번 검증: TypeScript/Vite OK, Node 5파일 내부51개(기존36+신규15) OK, Python 웹108 OK. 제한 환경 DPAPI 테스트2개 실패 후 임시 APPDATA를 유지해 허용 환경에서 재실행 성공. Chrome 합성DB에서 모델 자동 연결/옵션 ID 변경/여러 후보 선택/미연결 저장 차단/수량·메모 보존/실제 저장 후 DB값 확인, 최종 빌드 자동 연결 및 콘솔 오류 없음. 기존 Python235 전체는 이번 작업에서 재실행하지 않음. 임시 서버 준비 시 잘못된 Python 경로와 save_rule 인자 수정 후 실행 성공(제품 코드 오류 아님).
7. 주의: 기존 inbound/options 읽기 전용 목록 사용, 쿠팡 API 추가 호출 없음. DB 스키마/업무 계산/운영 DB/키 변경 없음. 새 품목 또는 식별정보를 바꾼 품목은 목록의 옵션과 연결해야 저장 가능. 과거 미연결 행이 그대로인 경우 기존 편집을 막지 않음. 같은 모델에 여러 옵션이면 임의 선택 금지. 확인 수량/실제 박스/미등록 포장 기준은 추측하지 않음. 후보는 최대30개 표시하되 유일성 판단은 전체 목록으로 수행. 모델이 복수/미등록인 옵션의 수동 모델 입력 유지. 사용자 운영 화면/서버 재시작하지 않았으므로 편집 중인 내용을 저장한 뒤 새로고침 필요.

---
# 최신 인계 — v0.8.3 검색어 새로 열 때 비우기 (2026-12-11 / Claude Code)
1. 버전/목표: v0.8.3. 사용자 요청 "PC를 껐다 켜도 검색어가 남아 있음 → 새로 열 때 비우기". Codex v0.8.2(`e6fcc1f`) 위에서 작업.
2. 완료: `webapp/src/main.tsx` `App`의 `searches` 상태를 localStorage(`cm:v062:searches`) 대신 sessionStorage(`cm:searches`)에 저장. 런처가 여는 새 탭/새 Chrome 창은 검색어 없이 시작하고, 같은 탭 새로고침에서는 유지. 첫 실행 때 기존 영구 키 `cm:v062:searches` 삭제. 옛 숫자 인덱스 검색어 이전 코드와 미사용 `readPreference` import 제거. 열 설정·정렬·날짜·탭 선택(usePreference)은 변경 없음.
3. 진행 중: 없음.
4. 남은 작업: Codex v0.8.2 인계의 남은 작업 유지. 대시보드·매출 개선안(2026-12-08 Claude 제안)은 Codex v0.8.2가 일부 반영했으므로 필요 시 사용자와 다시 확인. 입고 확인 필요 판정 변경은 사용자 보류.
5. 수정 파일: main.tsx, webapp/static(빌드), business_core.py VERSION, webapp/package.json, VERSION_HISTORY.txt, README.txt, HANDOFF.md. 커밋 제목 `fix(ui): clear saved searches when the app is reopened (v0.8.3)`, main 직접 push.
6. 테스트(이번 작업 직접 실행): TypeScript·Vite 빌드 통과, webapp/tests 4개 node 테스트 통과, Python unittest(임시 APPDATA) 343개 OK. Chrome(운영 DB 읽기 전용 복사본, 포트 18800): 마진 관리 판매자배송에서 'HGN' 검색 → 새로고침 후 유지 → 새 탭에서 검색어 없음 → 옛 localStorage 키를 넣고 새로고침 시 삭제·미적용 확인.
7. 주의: Chrome의 "이전 세션 계속" 기능으로 복원된 탭은 sessionStorage도 복원되어 검색어가 남을 수 있음(런처가 새로 여는 탭은 비어 있음). 계산·API·DB 변경 없음. 운영 DB·API 키 미변경. 운영 서버 재시작 안 함(화면 파일만 변경 → 새로고침/재실행 시 적용).

---
# 최신 인계 — v0.8.2 UI·UX 가시성 개선 (2026-12-10 / Codex)

1. 버전/목표: v0.8.2. v0.8.0 업무 기능 및 Claude v0.8.1 main `54575753d80837a8e7b79704c3f4e7d5b1519642` 보존, 전체 UI 가독성과 업무 동선 개선.
2. 완료: 14px 표/라벨, 공통 색·간격, 주요 지표 강조, 표 기본 너비, 1040px 중앙 수정창/화면 경계 보정, 마진 비교 구역/하단 저장·취소, 입고 확인 사유 및 마진 미입력 사유에서 수정창 연결. 기존 v081 표 설정 키, 다중 비모달 창, 미저장/충돌 검사를 유지.
3. 진행 중: 코드 구현 없음. 정확한 위치는 workspace.css, shared.FloatWindow, DataTable.TableInner, Margin.MarginEditor, Inventory, OperationsDashboard. 변경 파일 전체와 검증 범위는 UI_UX_V082.md.
4. 남은 작업: P1 대량 실제 업무 자료로 밀도/열 너비 확인, 파일 드롭·CSV 내려받기 및 미저장 팝업 실제 Chrome 재검증. P2 전체 색 대비/키보드 접근성 점검. 기존 Retry-After/잠금/포트 충돌 검증 보류 유지. 입고 확인 필요 판정 변경은 사용자 보류 유지.
5. Git: 시작 시 main clean 및 pull --ff-only 최신 확인. v082-before.zip에 Git 코드 백업. 커밋 제목 `feat: improve workspace readability and editing flows for v0.8.2`로 main 반영. 이 문서는 같은 변경 커밋에 포함되며 최종 SHA/원격 여부는 git log/status로 확인. 운영 DB/키/임시 서버/테스트 파일은 커밋하지 않음.
6. 이번 직접 검증: Python 웹108+기존235=343 OK, Node 4개 파일 내부 검사36 OK, TypeScript/Vite OK. Chrome 합성 DB에서 1366×768/1600×900/1920×1080 각 10화면 DOM 가로 넘침 확인, 수정창 배치/두 창 동시 사용/사유 클릭/취소/입고 전체 필터·달력 확인. 최종 오류 로그 없음. 비교 화면 docs/v082. 모든 업무 동작 전수 브라우저 테스트/운영 API/대량 운영 데이터 대조는 미실행.
7. 주의: 계산·DB 스키마·API 변경 없음, business_core는 VERSION만 변경. 운영 DB/키 미변경. 기존 사용자 열 설정은 자동 초기화하지 않음(권장값 적용은 사용자가 열 설정 복원). 운영 서버 재시작은 하지 않았으므로 사용자 재실행 필요. v082-work는 임시 검증 사본이며 serve_test.py/run_tests.py/ui-test.db/userdata/node_modules는 배포 금지. 운영 .venv-web 패키지 미변경.

---
# 최신 인계 — v0.8.1 마진 표 기본 열 순서 (2026-12-08 / Claude Code)
1. 버전/목표: v0.8.1. 사용자 요청 "중요한 정보가 뒤에 있고 필요 없는 정보가 한눈에 보임"에 따라 마진 관리 표 기본 열 구성 변경.
2. 완료: `webapp/src/pages/Margin.tsx`의 `MarginTable`에서 `keys` 순서를 상품명·옵션명·모델 → 계산 적용가·원가·마진·마진율·미입력 → 정산가·물류비·사이즈형(판매자배송: 배송비·수취액·주문 수량·포장비·수수료) → 쿠폰 적용가·판매가로 변경. 옵션 ID·판매가 출처·로켓그로스 수수료를 `hiddenByDefault`(열 설정에서 켜기)로 이동. DataTable `tableId`를 `margin:v081:<방식>`으로 바꿔 기존 저장 열 설정 대신 새 기본값이 적용되게 함(사용자 열 순서·너비·정렬 한 번 초기화).
3. 진행 중: 없음. 같은 대화에서 대시보드·매출 화면 가시성 개선안(확인할 일 띠, 문제 카드 강조, 증감률 배지, TOP5 압축, 수집/대조 상태 접기, 그래프 요일, 매출 비교 증감 색·칩)을 제안했으나 사용자 답변 전이며 구현하지 않음.
4. 남은 작업: P1 위 대시보드·매출 개선안 사용자 확인 후 구현. 입고 '확인 필요' 기준 변경(예정일 경과/수량 차이)은 사용자가 "지금은 그대로"로 보류.
5. 수정 파일: Margin.tsx, webapp/static(빌드), business_core.py VERSION, webapp/package.json, VERSION_HISTORY.txt(현재 버전 줄이 0.7.4로 남아 있던 것도 0.8.1로 정정), README.txt, HANDOFF.md. 커밋 제목 `fix(margin): put margin columns first by default (v0.8.1)`. main 직접 push.
6. 테스트(이번 작업 직접 실행): TypeScript 검사·Vite 빌드 통과, webapp/tests 4개 node 테스트 통과, Python unittest(임시 APPDATA) 343개 OK. Chrome에서 운영 DB 읽기 전용 복사본(포트 18800)으로 로켓그로스/판매자배송 탭 머리글 순서와 하단 버전 0.8.1 확인. 운영 서버 재시작은 작업 중인 조회가 없을 때만.
7. 주의: 계산 로직·API·DB 변경 없음. 열 설정 초기화는 의도된 동작. 운영 DB·API 키 미변경.

---
# 최신 인계 — 음수 마진 강조 (2026-12-08 / Codex)
1. 버전/목표: v0.8.0 표시 개선.
2. 완료: 마진 계산기, 마진 표, 수정 미리보기의 음수 마진/마진율을 연한 붉은 배경과 붉은 글자로 표시. 0/미입력은 제외.
3. 위치: shared.Details, DataTable 셀, MarginEditor 비교 셀, style.css .margin-loss. 진행 중 없음.
4. 남은 확인: 실제 Chrome 화면 육안 확인.
5. 수정: 위 4개 소스와 빌드/버전이력/인계. main 커밋 제목 style: highlight negative margins in soft red.
6. 검증: TypeScript 타입 검사·Vite 빌드 통과. Python 계산 로직 변경 없음. 브라우저 미실행.
7. 주의: 계산값·운영 DB·API 키 변경 없음. 기존 미완료 사항은 아래 인계 참조.

---
# 최신 인계 — 입고 파일 드래그앤드롭 (2026-12-08 / Codex)
1. 버전/목표: v0.8.0 사용성 보완, 입고 파일 드롭 지원.
2. 완료: 입고 화면 전체 파일 드롭 → 기존 미리보기 재사용. 버튼 유지, 파일 형식/복수 파일 거부, 드래그 안내 표시.
3. 위치: webapp/src/pages/Inbound.tsx의 Inbound 이벤트와 importFile. 진행 중 없음.
4. 남은 확인: 실제 Chrome에서 탐색기 파일 드래그 동작 확인.
5. 수정: Inbound.tsx 및 빌드 파일, 이 문서와 VERSION_HISTORY. main 커밋 제목 feat: support inbound file drag and drop.
6. 검증: TypeScript/Vite 성공, 기존 웹 테스트 36개 통과. 실제 브라우저 드롭/운영 DB 저장은 미실행.
7. 주의: 드롭만으로 저장하지 않음. 기존 미리보기에서 확인해야 저장. 운영 DB·API 키 및 입고 경고 판정 변경 없음.

---
# 최신 인계 — v0.8.0 통합 마진 관리 (2026-12-07 / Codex)

아래 과거 인계보다 이 절과 MARGIN_V080.md가 우선합니다. v0.7.2~0.7.4 Claude 입고 변경을 유지했습니다.

1. 현재 버전/목표: v0.8.0. v0.7.4 main `271a88d9456b11e0391b741131e546d61f28cd26` 기준, 통합 마진 관리와 입고 초기 필터 개선.
2. 완료: 옵션별 내부 판매가·가격 출처 보호/이력, 쿠폰가와 요금 구간을 적용한 실시간 미리보기, 원가·사이즈 선택 갱신, 저장 원자성/충돌 검사, 배송방식 탭·비용·필터·검색·표 설정, 정확한 상품 행 이동, 입고 전체 기본값과 작업 중 유지.
3. 진행 중: 구현 중인 기능 없음. 주요 수정 위치는 margin_management.calculate/snapshot/edit, Application.margin/margin_edit/save_product, pricing.enrich, BusinessService._merge_api_products/_import_excel_products, Margin/MarginEditor, Inbound의 filters 초기화. 전체 파일 목록은 MARGIN_V080.md.
4. 남은 작업: P1 실제 판매자배송 정산 자료와 사용자 입력 비용 대조, 브라우저 CSV 내려받은 파일 직접 열기. P2 수동 가격의 API 가격 전환 버튼. 기존 v0.7.1에서 보류한 Retry-After/잠금/포트충돌 종합 검증은 이번 버전에서 해결했다고 간주하지 말 것.
5. Git: main 순차 작업. 변경 전 코드는 작업 폴더의 v080-before-code.zip에 백업 후 변경 파일만 반영한다. 커밋 제목 `feat: add option margin management and reset inbound filters for v0.8.0`. 최종 SHA/원격 반영은 git log/status로 확인. 운영 DB/키/임시 서버/테스트 DB/테스트 스크립트는 커밋하지 않는다.
6. 테스트: 이번 작업에서 Python 웹108 + 기존235 =343 통과, Node36 통과, TypeScript/Vite 성공. 처음 제한 환경에서 esbuild 경로 접근/Windows DPAPI 검사 실패 후 허용된 환경에서 재실행 통과. Chrome 테스트 DB에서 두 해상도, 저장/미리보기/쿠폰/배송비/F5/Esc/Enter/더블클릭/검색·정렬 분리/상품 이동/입고 이전 저장값 무시와 표·달력·초기화·새로고침 확인. CSV 범위 UI/생성 함수 통과, 다운로드 이벤트 대기는 시간 초과. 운영 DB 계산 대조/실제 쿠팡 API 미실행. 테스트 환경에서 Starlette httpx 사용중단 예정 경고가 있으나 운영 .venv-web 패키지는 변경하지 않았다.
7. 주의: 가격은 옵션 행, 원가·사이즈는 모델 단위. 수동 가격 우선순위는 마진/상품 읽기 계층에서 적용된다. 원시 products.sale_price는 최근 수집 가격일 수 있다. 기존 재고/매출 장부 계산은 변경하지 않음. 판매자배송 비용은 임의 기본값 없음. 수취 배송비는 수수료 차감 후 금액을 입력한다. 운영 서버는 이번 작업에서 재시작하지 않으며 사용자 재실행 필요. v080-work의 임시 파일은 운영에 복사 금지.

---
## 이전 인계 기록 (보존)

# 최신 인계 — v0.7.1 안정화 (2026-12-03 / Codex)

1. 버전/목표: v0.7.1, 입고·매출 데이터 검증 및 수동값 보호. main 순차 작업.
2. 완료: 입고번호 전체 오류 차단, 긴 숫자형 번호 거부, CSV 해시 중복 차단/전체 트랜잭션, 자동/수동 날짜 구분, 기존 모델 매핑/링크 보존, 수동 모델 마진 우선. Claude CSV 양식 및 버튼 보존.
3. 위치: inbound_core.shipment_number/parse_table, service.Application.import_file, business_core.Database._ensure_schema, gross_margin.load_context/evaluate, preferences.useDatePreference, Sales. 신규 테스트 test_stabilization_v071.py, stabilization.test.cjs. 코드 상세는 STABILIZATION_V071.md.
4. 남은 작업: P1 실제 Chrome 최종 UI 전체 검증(미저장 대화상자 도구 timeout), CSV/XLSX 파일 선택창, 두 해상도. P2 Retry-After·동기화 commit/상태 잠금·포트충돌 검증 및 수정. 백업 자동 삭제 미적용. 전체 지시 완료 아님.
5. Git: Claude 73716ff/a32617c를 기반으로 main에 통합. 이번 커밋 제목은 fix: stabilize inbound imports and preserve manual data for v0.7.1. 최종 SHA 및 push는 git log/status로 확인. 수정 파일 전체 목록은 STABILIZATION_V071.md. 운영 DB/키/테스트 임시 파일은 커밋하지 않음.
6. 테스트: Python235+91=326 OK, 프론트36 OK, 타입/빌드 OK. 초기 제한 환경 실패와 최종 재검증을 구분하며 자세한 결과는 보고서 참조. 운영 DB 해시 대조/실제 API 호출/최종 브라우저 전체 검증 미실행.
7. 주의: 이전 날짜 키를 삭제하지 않았으나 자동/수동 구별 불가로 새 키를 사용(날짜 재선택 필요). CSV 해시 이력은 새 수입부터 유효. manual 매핑만 마진 우선; 자동 우선순위 전체 변경 없음. 운영 DB/키 접근·변경 금지. 작업 사본 v071-work의 임시 서버/DB/스크립트를 운영에 복사하지 말 것.

아래는 보존한 Claude v0.7.0 인계 기록입니다. 최신 상태는 위 내용과 STABILIZATION_V071.md를 우선합니다.

---
# 개발 인수인계

최종 업데이트: 2026-12-07 / Claude Code (v0.7.4 입고 상태 일괄 변경)

## 0. 최근 작업: 입고 가져오기 CSV 양식 (2026-12-03 / Claude Code)

- **추가한 파일:**
  - `templates/입고_가져오기_양식.csv`: 머리글만 있는 UTF-8 BOM 파일입니다.
  - `templates/입고_가져오기_예시.csv`: 입고번호 2건, 품목 3행의 작성 예시입니다. 예시 값은 가상 값이므로 실제로 가져오지 마세요.
- **열 구성:** 입고번호, 입고센터, 도착예정일, 입고 상태, 옵션 ID, 모델명, 상품명, 입고 수량, 박스 수, 비고. 모두 `inbound_core.IMPORT_COLUMNS`의 첫 이름과 같습니다.
- **화면 버튼:** `webapp/src/pages/Inbound.tsx`에 '양식 받기' 버튼(`downloadTemplate`, `IMPORT_TEMPLATE_HEADERS`)을 추가했습니다. 브라우저에서 같은 머리글의 CSV를 만들어 내려받게 합니다.
- **빌드 반영 완료:**
  - 사용자 승인을 받아 `webapp`에서 `npx pnpm@10 install --frozen-lockfile`로 의존성을 설치했습니다(pnpm v10.34.9).
    - `pnpm-workspace.yaml`의 `allowBuilds` 설정 때문에 pnpm 9로는 실패하고, pnpm 10이 필요합니다.
    - `node_modules`는 git에서 제외되어 있습니다.
  - 빌드 결과 `webapp/static/assets/index-DqqvnpJP.js`를 커밋했습니다. CSS 해시는 그대로입니다.
- **테스트 추가:** `tests/test_inbound_v070.py`에 `ImportTemplateTests` 2개를 추가했습니다.
  - 양식 머리글이 모두 인식되는지와 TSX 버튼의 머리글이 같은지 확인합니다.
  - 예시 파일이 오류 없이 파싱되는지 확인합니다.
- **직접 실행한 검증:** 이 모듈은 상단에서 `backend`를 import하는데, `.venv-web`에 httpx2가 없어 그대로는 실행되지 않습니다. 그래서 `ImportTemplateTests` 클래스만 떼어 `.venv-web` Python(APPDATA는 임시 폴더)으로 실행했고, **2개 OK**였습니다.
- **프런트엔드 검증:**
  - `tsc --noEmit` OK.
  - Node 테스트: table 14, dashboard 7, inbound 12개 통과.
  - `vite build` 성공.
- **Google Chrome 검증:** 임시 APPDATA와 fixture 스키마로 만든 빈 테스트 DB를 쓰는 서버(127.0.0.1:18799)에서 확인했습니다.
  - 입고 관리 툴바에 '양식 받기' 버튼이 표시되었습니다.
  - 버튼이 만드는 파일을 가로채 확인했습니다. 파일명 `입고_가져오기_양식.csv`, UTF-8 BOM, 머리글은 저장소 양식과 같았습니다.
  - 콘솔 오류는 없었습니다.
  - 실제 파일 저장 대화상자는 거치지 않았습니다.
- **미리보기 API:** 예시 CSV를 UTF-8과 CP949로 각각 `/api/inbound/import/preview`에 보냈습니다. 두 경우 모두 2건 신규, 오류 0, 미인식 열 0이었습니다. 반영(commit)은 하지 않았습니다.
- **미실행:** 전체 unittest(`.venv-web`에 httpx2 없음), 운영 앱 실행, 실제 파일 선택창 업로드.

## 1. 현재 버전과 작업 목표

- 버전: **v0.7.0**. `business_core.py`의 `VERSION`, `webapp/package.json`, 사이드바 표기, `VERSION_HISTORY.txt`, `README.txt`를 맞췄습니다.
- 목표: 로켓그로스 입고 관리 기능입니다. 입고 건·품목, 표/달력, 포장 기준, 파일 가져오기, 입고 이력, 재고 표의 예정 수량 분리를 포함합니다.
- 설계·검증·WING 조사 결과는 `INBOUND_V070.md`를 우선 참조합니다.
- 실제 저장소: `C:\Users\CS_Play_01\Desktop\codex\coupang-manager`. 작업 방식은 main 순차 개발입니다(AGENTS.md).

## 2. 완료한 기능

- **백엔드:**
  - `inbound_core.py` 신규. 테이블 4개(shipments/items/events/pack_rules)는 IF NOT EXISTS로 만듭니다.
  - 정규화, 확인 필요 판정, 요약, 생성·수정(버전 확인, 변경 이력)·삭제, 포장 기준, 이력, 진행 중 예정 수량, 가져오기 미리보기·반영을 구현했습니다.
- **서비스·API:**
  - `webapp/service.py`: 앱 시작 및 초기화 시 스키마를 만들고, inbound_* 메서드를 추가했습니다. inventory 표에는 예정 열만 추가했습니다.
  - `webapp/backend.py`: `/api/inbound/*` 라우트를 추가했습니다.
- **화면:**
  - 입고 관리(표/달력/포장 기준, 요약 카드, 센터 칩, 편집기와 변경 확인, 미저장 닫기 확인), 입고 이력(기존 수동 기록 + 완료 건), 재고 표의 '입고 예정(관리)' 열.
- **2026-12-03 이번 턴 추가 수정:**
  - 가져오기에서 '수량'·'예정 수량' 열을 인식하도록 했습니다.
  - 인식하지 못한 열을 미리보기에 표시합니다(`ignored_columns`).
  - 테스트 1개를 추가했습니다.

## 3. 진행 중인 기능과 정확한 위치

**미완료 코드 수정은 없습니다.** 다음 점검 시 아래 위치부터 확인합니다.

| 기능 | 파일·함수 |
|---|---|
| 스키마·정규화·확인 필요 판정 | `inbound_core.py` / `ensure_schema`, `clean_header`, `clean_item`, `describe` |
| 요약·주간 범위(일요일 시작) | `inbound_core.py` / `summary`, `week_range` |
| 수정·이력·버전 확인 | `inbound_core.py` / `update`, `_event` |
| 가져오기 | `inbound_core.py` / `IMPORT_COLUMNS`, `map_columns`, `ignored_columns`, `parse_table`, `preview`, `merge_existing`, `commit_import` |
| 서비스 연결 | `webapp/service.py` / `ensure_inbound_schema`, `inventory`, `inbound_*`, `table_rows` |
| 라우트 | `webapp/backend.py` / `/api/inbound/...` |
| 화면 | `webapp/src/pages/Inbound.tsx` / `Inbound`, `Calendar`, `PackRules`, `ImportPreview`; `pages/InboundHistory.tsx`; `components/InboundEditor.tsx` |
| 달력·표 공통 계산 | `webapp/src/inboundLogic.ts` / `monthGrid`, `daySummaries`, `tableRow`, `matchesFilters` |

## 4. 남은 작업과 우선순위

- **P1 / 운영 적용 확인:** 다음 앱 실행 시 운영 DB에 입고 테이블 4개가 자동 생성됩니다. 실제 실행 후 입고 관리·입고 이력·재고 화면을 사용자가 확인해야 합니다. 이번 턴에서 운영 DB에는 접근만 했고(읽기 전용 복사), 변경하지 않았습니다.
- **P1 / WING 입고 API:** 공식 문서에서 확인되지 않아 구현하지 않았습니다. 쿠팡 판매자 지원 문의 결과가 있으면 `source='api'` 경로로 추가합니다.
- **P2 / 미실행 검증:**
  - 실제 1920×1080 화면(도구 창 크기 제한으로 1568폭까지만 확인).
  - 미저장 닫기 확인창 클릭.
  - 파일 선택창을 통한 XLSX 업로드. API와 단위 테스트로는 검증했습니다.
  - 실제 WING 내려받기 파일의 열 이름과의 대응.
- **P2 / 기존 리뷰 발견 사항:** 맨 아래 "코드 리뷰 결과" 절의 1~12번은 그대로 남아 있습니다. 이번 작업 범위 밖이라 수정하지 않았습니다.

## 5. 수정 파일과 Git 정보

- 이전 커밋: `b351ee4` (입고 데이터 모델·서비스·API 1차).
- 이번 커밋 대상:
  - 백엔드·테스트: `inbound_core.py`, `webapp/service.py`, `tests/test_inbound_v070.py`
  - 프론트엔드 신규: `webapp/src/pages/Inbound.tsx`, `pages/InboundHistory.tsx`, `components/InboundEditor.tsx`, `inboundLogic.ts`, `dirtyWindows.ts`, `inbound.css`
  - 프론트엔드 수정: `main.tsx`, `Sidebar.tsx`, `DataTable.tsx`, `tableLogic.ts`, `tableTypes.ts`, `pageSupport.tsx`, `pages/Inventory.tsx`
  - 프론트 테스트: `webapp/tests/inbound.test.cjs`
  - 빌드 결과: `webapp/static/*`
  - 버전·문서: `business_core.py`(VERSION만), `webapp/package.json`, `VERSION_HISTORY.txt`, `README.txt`, `INBOUND_V070.md`, `HANDOFF.md`
- 작업 위치: Claude worktree 브랜치 `claude/main-review-handoff`에서 커밋한 뒤 `origin/main`에 fast-forward로 push합니다. 원본 체크아웃 main은 `pull --ff-only`로 맞춥니다. 최종 결과는 `git log origin/main`으로 확인하세요.
- 변경하지 않은 것: `inventory_core.py`, `BusinessService`(AST 동일성 테스트 대상), 기존 `inbounds` 테이블과 기존 스키마, 운영 DB, API 키.

## 6. 실행한 테스트와 결과 (이번 턴에서 직접 실행)

- `APPDATA=<임시폴더> <web-migration/.venv>/python -B -W ignore -m unittest discover -s tests` → **314개 OK**. `.venv-web`에는 httpx2가 없어 Codex 테스트 venv를 사용했고, 패키지는 설치하지 않았습니다.
- Node(`C:\Program Files\nodejs`)로 실행:
  - `tsc --noEmit` OK.
  - `tests/table.test.cjs` 14, `dashboard.test.cjs` 7, `inbound.test.cjs` 12 통과.
  - `vite build` 성공.
  - `webapp/node_modules`는 Codex 작업 폴더로 연결한 junction이며, 커밋 대상이 아닙니다.
- 마이그레이션: 운영 DB를 `mode=ro`로 열어 backup API로 복사한 뒤 `ensure_schema`를 2회 실행했습니다.
  - 기존 객체 39개의 정의와 데이터 해시가 같았습니다. 달라진 것은 새 `idx_inbound_*` 인덱스뿐입니다.
  - 기존 inbounds 459건, integrity ok.
- Google Chrome("Browser 1", 사용자 선택): 운영 DB 복사본으로 띄운 별도 포트 서버에서 확인했습니다. 검사 범위는 `INBOUND_V070.md` 10절에 있으며, 콘솔 오류는 없었습니다.
- 실행하지 않은 것: 실제 운영 앱 실행, EXE 빌드, 실제 쿠팡 API 호출, 위 4절 P2 항목.

## 7. 오류·주의사항

- **기존 입고 데이터:** 기존 `inbounds.inbound_date`는 '기존 입고일'입니다. 도착예정일로 옮기거나 해석하지 마세요.
- **박스당 수량:** `model_master.pack_qty`는 묶음 수량입니다. 박스당 수량으로 쓰지 마세요.
- **재고 계산:** 입고 예정 수량을 재고나 `pending`(입고중)에 더하지 마세요. 입고 완료도 재고를 늘리지 않습니다.
- **스키마 생성:** 웹 앱은 `_ensure_schema`를 실행하지 않습니다. 새 테이블은 반드시 `ensure_inbound_schema` 같은 앱 시작 경로에서 만들어야 합니다.
- **Windows Python:** `python`/`python3` 명령은 Windows Store 스텁이라 멈춥니다. 테스트 venv 경로를 직접 쓰세요.
- **기존 리뷰 내용:** 아래 리뷰 절의 테스트 환경 문단(Node 없음, httpx2 없음)은 리뷰 당시 기록입니다. 지금은 위 6절의 방식으로 테스트할 수 있습니다.
- **운영 DB 경로:** `%APPDATA%/CoupangManager/coupang_manager.db`. 변경·삭제를 금지합니다. 키나 토큰을 문서에 기록하지 마세요.

## 코드 리뷰 결과 (2026-12-03 / Claude Code, v0.6.3 기준 · 미해결)

v0.7.0 이전에 작성한 리뷰입니다. 당시 앱 코드는 바꾸지 않았고 `AGENTS.md`, `HANDOFF.md`만 수정했습니다.

- 작업: 전체 구조 파악 및 읽기 전용 코드 리뷰. v0.6.2(`34b4523`) 기준으로 리뷰한 뒤 v0.6.3 `main`(`d5f0ea6`)에서 각 항목이 남아 있는지와 줄 번호를 다시 확인했습니다.
- Git: Codex의 `codex/collaboration-handoff`는 이미 `main`/`origin/main`(`d5f0ea6`)과 같아 추가 병합이 필요 없었습니다. Claude 리뷰 브랜치 `claude/codex-claude-handoff-c6de29`(`436714c`)는 v0.6.2 기준 문서라 `main`과 충돌하므로 병합하지 않았습니다. 내용은 이 절로 옮겼고, 브랜치는 삭제하지 않고 남겨 두었습니다.
- 진행 중인 코드 수정: 없음.

### 테스트 (이번에 직접 실행)

- `APPDATA=<임시폴더> .venv-web/Scripts/python.exe -B -m unittest discover -s tests` (main `d5f0ea6`): 239개 중 **235개 통과, 4개 모듈 import 오류**(`test_web_application`, `test_stabilization`, `test_ui_v062`, `test_dashboard_v063`). 원인은 `.venv-web`에 `httpx2`가 없어 `starlette.testclient`를 불러오지 못하는 것이며, 업무 로직 실패는 아닙니다. 위 6절의 "웹 26·대시보드 16 통과"는 다른 환경의 기록이고 이 PC의 `.venv-web`에서는 재현되지 않습니다.
- 이 PC에는 Node.js가 없어 프론트엔드 테스트·`tsc`·`vite build`를 실행하지 않았습니다.

### 리뷰 발견 사항 (✔ 코드에서 직접 확인 / ○ 리뷰 보고, 미재확인)

우선순위 높음 (데이터 정합성):
1. ✔ **CSV 매출 가져오기에 중복 방지가 없음.** `webapp/service.py:333` 이후(`kind=='csv'`): 항상 INSERT합니다. 같은 CSV를 두 번 넣거나 앱의 매출 내보내기 파일을 다시 넣으면 매출이 두 배가 됩니다. 판매방식 검증 없음(수동 입력은 검증함), 주문/판매량 소수·음수 허용, 날짜 문자열 미정규화, 날짜·모델이 없는 행은 알림 없이 건너뜀.
2. ✔ **매출 화면 기본 날짜가 고정됨.** `webapp/src/preferences.ts` `usePreference`가 초기값을 첫 렌더링 때 localStorage에 저장합니다. `Sales.tsx`의 `sales:from/to`(`dayAgo(30)`/`dayAgo(1)`), `Comparison`의 `sales:base/previous`가 첫 방문 날짜로 굳어 며칠 뒤 열면 최근 매출이 빠진 합계·옛 날짜 비교가 표시됩니다. v0.6.3의 "비교 날짜 저장" 기능과 겹치므로, 사용자가 직접 고른 날짜만 저장하도록 고칠지 결정이 필요합니다.
3. ✔ **시작 시 옵션→모델 매핑 덮어쓰기.** `business_core.py:722-736`(`_ensure_schema`): 시작할 때마다 products의 첫 행 모델로 manual이 아닌 매핑(`auto-master` 포함)을 덮어쓰며, 같은 옵션에 모델이 여러 개여도 충돌 검사(`COUNT(DISTINCT model)=1`)가 없습니다.
4. ✔ **매출·마진의 모델 결정 순서가 반대.** `rocket_sales.py:335`는 매핑 우선, `gross_margin.py:81`은 products.model 우선입니다. 그래서 수동으로 재매핑하면 매출은 새 모델로, 마진·재고는 옛 모델 원가로 계산됩니다. `tests/test_read_models.py:176`이 상품 우선을 고정하고 있으므로 의도인지 사용자 확인이 필요합니다.
5. ✔ **시작 시 모든 상품 링크 재작성.** `business_core.py:526-530`: 정규 링크로 일괄 UPDATE하여 수동 확정 링크도 덮을 수 있습니다(AGENTS.md의 "수동 확정 링크 보호" 원칙과 충돌 가능).
6. ○ **백그라운드 동기화 중간 커밋.** 동기화 연결에서는 `_resolve_model_for_option`(`business_core.py` 약 1059행) 등 내부 commit이 실제로 커밋되므로, `_merge_api_products` 도중 예외가 나면 일부 행만 저장됩니다. 웹 요청은 `RequestTransaction`으로 안전합니다.
7. ○ **원가/사이즈 창 저장 시 참조 원가가 수동값으로 고정됨.** `main.tsx`의 원가 창과 `service.py`의 profile 저장: 사이즈만 바꿔도 마진표 원가가 `manual_cost`('수동 입력')로 저장됩니다.

중간·낮음 (안정성):
8. ○ 429 처리: HTTP 429는 1.8초×시도 후 재시도하고 `Retry-After`를 무시합니다. RG가 아닌 호출에는 공용 속도 제한이 없습니다(상태 갱신 약 25 req/s). 재시도를 다 쓰면 상태 갱신 전체가 중단되고 `api_last_sync*`가 기록되지 않습니다.
9. ○ `job_status`의 `copy.deepcopy(self.job)`(`service.py:441`)가 동기화 스레드와 경쟁하여 드물게 500이 납니다.
10. ○ `launcher.py`: 포트가 이미 쓰이면 uvicorn의 `sys.exit(1)` 때문에 오류창 없이 종료됩니다. 두 번째 실행의 대기 시간이 10초로 짧고, 상태 파일이 없을 때 `--stop`에서 예외가 납니다.
11. ✔ **재고 테스트가 legacy 모듈을 검증.** 재고 관련 테스트 다수가 `legacy_backup`을 `sys.path`에 넣고 `rocket_inventory`(Tk 버전)를 import합니다. `inventory_core.py`는 `test_web_application.py`의 AST 동일성 검사로만 보호되므로, 수정할 때 legacy 파일도 같이 맞춰야 합니다.
12. ○ 기타: 웹 요청에서는 읽기 캐시가 항상 미적중합니다(요청마다 트랜잭션, 성능 문제만). 정산·원가는 float 반올림이라 1원 차이가 날 수 있습니다(`gross_margin.py:107,111`). 상품 삭제 시 `price_provenance:<id>` 설정이 남고, `backups/`는 자동 정리되지 않으며, CSV 수식 이스케이프에 `\t`/`\r`이 빠져 있고, `datetime.utcnow()` 폐기 예정 API를 씁니다.
- 해결됨: v0.6.2의 수집 상태 표 `tableId="sales-ledger"` 공유 문제는 v0.6.3에서 `sales-coverage`로 분리되었습니다.

보안 점검 결과는 양호합니다. 127.0.0.1에만 바인딩하고, 실행마다 새 토큰을 쓰며, Bearer·Origin·TrustedHost를 검사합니다. 경로 조작 경로가 없고, SQL은 매개변수·화이트리스트로 처리하며, 로그에 키를 남기지 않고 DPAPI로 저장합니다.

### 제안 순서

1. 테스트 환경: 별도 테스트 venv에 `httpx2` 설치, Node.js 설치. 모두 사용자 승인이 필요합니다.
2. 1·2번 수정: 체감이 크고 범위가 작습니다.
3. 3·4·5·7번: 의도를 확인한 뒤 수정합니다.
4. 8·6번, 그 외 나머지.

## 추가 인계: 배포 후 수정 (2026-12-03 16시 이후 / Claude Code)

- **증상 1:** 입고 관리 화면 "Not Found".
  - 원인: 14:51에 시작한 앱 서버가 이전 백엔드를 그대로 쓰는 상태에서 화면만 새 버전이 나갔습니다. 코드 결함은 아닙니다.
  - 조치: 진행 중 작업이 없는 것을 확인하고, 운영 DB를 읽기 전용으로 백업했습니다(`backups/before-v070-20261203-160516.db`). 이후 launcher `--stop`으로 종료하고 재실행했습니다. 재실행 후 입고 테이블 4개가 생성되었고 기존 inbounds 459건은 그대로입니다.
  - **교훈:** 백엔드가 바뀌는 업데이트 뒤에는 반드시 앱을 재시작하세요(STOP_WEB.cmd → RUN_WEB.cmd).
- **증상 2:** 실제 WING 파일(`로켓입고_20261203.csv`)을 가져오면 3행 모두 "입고 상태를 확인하세요: 입고생성완료"로 거부됐습니다.
  - 조치: `inbound_core.py`에 `WING_STATUSES`와 `status_value`를 추가했습니다(`입고생성완료` → 입고 예정, 공백 없는 상태 허용). 알 수 없는 값은 계속 오류로 처리합니다.
  - 테스트: `test_import_wing_export_status_and_columns`를 추가했습니다. 실제 파일을 운영 DB 백업 복사본에 미리보기·반영해 보니 오류 0건, 입고 건 2개(44개, 150개)가 생성됐습니다. 전체 Python 315개가 통과했습니다.
- **남은 확인:** WING의 다른 상태값(진행·완료·취소 등)이 들어 있는 실제 파일은 아직 보지 못했습니다. 나오면 `WING_STATUSES`에 근거와 함께 추가합니다.

## 입고 CSV 양식 개정 (2026-12-03 / Claude Code, 사용자 결정 반영)

- 입고 상태: 양식에는 WING에 보이는 값(예: `입고생성완료`)을 그대로 적습니다. 매핑은 `inbound_core.WING_STATUSES`(커밋 `1376f91`)입니다.
- 박스 수: 사용자 확인 결과 **품목별** 박스 수입니다.
  - 양식 열을 `품목 박스 수`로 바꿨습니다.
  - `IMPORT_COLUMNS['actual_boxes']`를 추가하고, `parse_table`이 이 값을 `clean_item`에 넘깁니다.
  - 기존 `박스 수` 열은 예전처럼 입고 건 전체 박스 수(`box_count`)로 읽습니다.
  - '빈 값만 보완'(`merge_existing`)은 `actual_boxes`를 채우지 않습니다(미구현).
- 양식·예시 파일과 버튼 머리글(`Inbound.tsx` `IMPORT_TEMPLATE_HEADERS`)을 갱신했고, `webapp/static`을 다시 빌드했습니다.
- 검증: 예시 파일과 사용자 파일 사본(`로켓입고_20261203_새양식.csv`)을 `parse_table`로 읽어 오류 0건, 품목별 박스 수 반영을 확인했습니다.
- 사용자 요청으로 실행하지 않은 것: unittest, tsc, Node 테스트, Chrome 확인.

## v0.7.2 입고 CSV '박스 수' 품목별 처리 (2026-12-07 / Claude Code)

- **증상:** `로켓입고_1205.csv`를 가져오면 오류 4건이 났습니다. 같은 입고번호 안에서 품목별 `박스 수`가 서로 달라 "박스 수 값이 다른 행과 다릅니다"로 처리됐습니다.
- **사용자 확인:** `박스 수`는 품목(행)별 박스 수입니다. 양식은 원래 형태(`박스 수`)가 맞고, 읽는 방식이 문제였습니다.
- **수정 (`inbound_core.py`):**
  - `IMPORT_COLUMNS['actual_boxes']`가 '박스 수', '박스수', '품목 박스 수'를 받습니다.
  - `box_count`(입고 건 전체 박스 수)는 영문 `box_count` 열로만 받습니다. 파일에서 가져온 건의 `box_count`는 비어 있습니다.
  - `merge_existing`도 품목의 `actual_boxes` 빈 값을 채웁니다.
- **양식:** 양식·예시와 버튼 머리글(`Inbound.tsx` `IMPORT_TEMPLATE_HEADERS`)을 '박스 수'로 되돌렸습니다. 6bc5a62의 '품목 박스 수' 머리글은 되돌렸지만, 그 이름도 계속 인식합니다.
- **테스트 수정 (`tests/test_inbound_v070.py`):**
  - `test_import_preview_commit_skip_and_fill_blanks_only`는 입고 건 박스 수를 `box_count` 열로 넣도록 바꿨습니다.
  - `test_import_wing_export_status_and_columns`는 품목별로 다른 박스 수가 충돌이 아님을 확인하도록 바꿨습니다.
- **버전:** 0.7.2. `business_core.py`, `webapp/package.json`, `README.txt`, `VERSION_HISTORY.txt`를 맞췄고, `webapp/static`을 다시 빌드했습니다.
- **직접 확인:** `parse_table`로 `로켓입고_1205.csv`(3건·10품목)와 예시 파일을 읽었습니다. 둘 다 오류 0건이었고, 품목별 박스 수가 반영됐습니다. `vite build`는 성공했습니다.
- **미실행:**
  - unittest 전체: `.venv-web`에 httpx2가 없어 수정한 테스트도 돌리지 않았습니다.
  - tsc, Node 테스트, Chrome 확인.

## v0.7.3 화면 버전 표시 (2026-12-07 / Claude Code)

- **증상:** 사용자가 v0.7.2 반영 후에도 1205 파일에서 같은 오류를 봤습니다.
- **원인:** 실행 중이던 앱이 09:17에 시작돼 09:20 커밋 이전의 Python 코드를 쓰고 있었습니다.
  - `webapp/launcher.py`를 `--stop`으로 종료한 뒤 다시 실행했습니다. 운영 DB는 변경하지 않았습니다.
  - 재시작 뒤 사용자 화면에서 다시 가져오기를 했는지는 아직 확인하지 못했습니다.
- **버전 표시 수정:**
  - 왼쪽 아래 버전이 `main.tsx`에 `0.7.0`으로 고정돼 있었습니다.
  - 이제 `webapp/package.json`의 version을 표시합니다(`tsconfig.json`에 `resolveJsonModule` 추가).
  - 앞으로는 `package.json` 버전만 맞추면 됩니다.
- **검증:** `tsc --noEmit` OK, `vite build` 성공.

## v0.7.4 입고 상태 일괄 변경 (2026-12-07 / Claude Code)

- **배경:** 사용자가 입고 상태 자동화를 요청했습니다. 그러나 자동화할 근거 데이터가 없습니다.
  - WING에는 입고 목록 내려받기가 없습니다(사용자 확인).
  - 공식 API에는 입고 상태가 없습니다. 재고 API는 주문 가능 수량과 30일 판매량만 줍니다.
  - `rg_inventory_snapshots`는 옵션별 최신값 1행만 저장하고 과거 이력이 없습니다.
  - 그래서 사용자가 고른 대로 "일괄 변경"을 먼저 구현했습니다. 재고 증가 기반 '입고 완료 추정' 알림(재고 이력 저장 필요)은 보류했습니다.
- **구현:**
  - `inbound_core.set_status(conn, targets, status, arrived_date)`
    - 선택한 건마다 버전을 확인합니다. 하나라도 다르면 전체를 취소합니다.
    - 상태와 실제 입고일만 바꾸고, 수량·재고·품목은 건드리지 않습니다.
    - 실제 입고일은 입고 완료일 때 비어 있는 건에만 넣습니다. 변경 내용은 이벤트로 기록합니다.
  - `service.inbound_status`: 저장 전 백업 후 호출합니다.
  - `POST /api/inbound/shipments/status`: 요청 형식은 `{status, arrived_date, shipments:[{id,_version}]}`입니다.
  - 화면 `webapp/src/pages/Inbound.tsx`:
    - 표에서 선택하면 위쪽에 상태 버튼 막대(`bulk-status`)가 나타납니다.
    - 달력 날짜 패널에 건별 `→ 입고 진행/완료` 버튼과 날짜 전체 변경 버튼이 있습니다.
    - `StatusDialog`에서 변경 전후와 실제 입고일 입력을 확인합니다.
  - 스타일은 `inbound.css` 끝에 추가했습니다.
- **버전:** 0.7.3 → 0.7.4. `business_core.py`, `package.json`, `VERSION_HISTORY.txt`, `README.txt`를 바꿨습니다.
- **테스트(직접 실행):**
  - Python 329개 OK. `test_bulk_status_*` 2개를 추가했고, 상태 외 값과 재고·입고중 수량이 바뀌지 않는지, 전체 취소, 검증을 확인합니다.
  - tsc OK, node 테스트 4종 통과, vite build 성공.
- **Chrome 확인:** 운영 DB를 읽기 전용으로 복사해 띄운 18800 서버에서 확인했습니다. 콘솔 오류는 없었습니다.
  - 표에서 3건 선택 → 입고 완료 + 오늘 입고일 저장.
  - 달력 패널에서 건별 → 입고 진행.
  - 전체 선택 후 변경 확인 창(넓은 창, 변경 없는 건 제외 집계)은 취소만 눌렀습니다.
- **주의:** 업데이트 후에는 앱을 재시작해야 하고, 이미 열려 있던 브라우저 탭은 새로고침해야 새 화면이 나옵니다.

원본 반영 검증: 변경 파일의 사본/원본 SHA-256 일치. 코드 백업 v080-before-code.zip 생성. 반영 직전/직후 두 데이터 폴더의 DB 및 SQLite 보조 파일 총 4개 해시 동일. 운영 DB·API 키 수정 없음.
