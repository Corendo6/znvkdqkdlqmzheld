쿠팡 관리 프로그램 v0.6.2

기존 데스크톱 UI를 React + FastAPI 로컬 웹 UI로 교체했습니다.

실행: 바탕화면 “쿠팡 관리 프로그램” 또는 RUN_WITH_PYTHON.cmd
최초 설치: SETUP_WEB.cmd → CREATE_SHORTCUT.cmd
종료: 데이터 · 설정의 서버 종료 또는 STOP_WEB.cmd

저장 위치: %APPDATA%\CoupangManager\coupang_manager.db
접속: http://127.0.0.1:18741 (실행 아이콘으로 열어야 인증 세션이 설정됩니다.)

F5: 현재 화면 검색
Esc: 검색 해제
상품 행 더블클릭/Enter: 이력 확인
그로스 마진 더블클릭/Enter: 원가·사이즈 수정
Ctrl+C: 선택한 셀 복사

API 조회는 데이터 · 설정에서만 실행합니다.
일일 매출은 취소·반품 차감 전 잠정치입니다.
기존 UI는 legacy_backup에 동결 보관했습니다.
상세 변경·검증·복구 안내: WEB_MIGRATION.md

가격·매칭·보안 패치 상세: STABILIZATION_V061.md

표 열 설정: 너비·표시·순서·정렬·페이지를 화면별로 저장합니다.
상품관리: 복합 필터, 묶음 정렬, 수정 전후 확인을 제공합니다.
CSV 내보내기: 전체/현재 필터/선택 행의 범위와 건수를 확인하세요.
검색은 화면별로 유지됩니다. Esc는 검색어만 해제합니다.
v0.6.2 변경 파일·검증 결과·제한: UI_V062.md
