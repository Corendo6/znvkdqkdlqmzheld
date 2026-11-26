# v0.6.1 데이터 정확성 및 안정화

## 적용 규칙과 원인
- 가격 차이가 웹 저장/API 병합에서는 판매가, Excel에서는 쿠폰가 기준이었던 불일치를 pricing.py로 통일했다. 유한한 양수이며 판매가 이하인 쿠폰가가 있으면 우선하며 0원/빈값/음수/NaN/판매가 초과 쿠폰가는 판매가로 계산한다. 초과 값은 보존하고 확인 필요로 표시한다. 0원은 미적용으로 단정하지 않고 확인 필요로 표시한다.
- 일반 판매가와 쿠폰가는 기존 별도 컬럼을 유지한다. 실판매가는 파생값이다. 화면·CSV·저장·Excel·API 병합이 같은 함수를 사용한다. 기존 DB를 일괄 재계산하지 않는다.
- 사용자가 확인한 기본 지도가: ‘쿠폰적용 제외 등록가 (네이버/쿠팡/자체몰)’. 기존 model_master.coupang_price를 사용한다. 향후 단가표 가져오기는 열 순서 대신 이 제목으로 찾는다. 원본 단가표 파일은 현재 확인하지 못했으므로 과거 706개 마스터 행의 원본 대조는 미완료다.
- 신규 API 상품에만 정확히 일치하는 모델의 기본 지도가를 적용한다. FREE는 +3000, NOT_FREE/CHARGE_RECEIVED는 가산 없음. 조건부 무료배송/배송조건 누락/그로스의 채널 배송정보 부재는 확인 필요. 기존 지도가가 없더라도 기존 행에 자동으로 새 기준을 넣지 않는다. 재동기화 시 기존 값을 보존하여 가산 누적을 막는다.
- 다른 옵션(형제 행)의 쿠폰가·지도가·모델을 복사하지 않는다. 기존 모델과 수동 옵션 매핑을 보존한다. 새 모델 추정은 마스터의 명시적 모델 토큰이 유일한 경우만 허용한다. 공백만 정규화하며 HMP 42/HMP 410, HMP 2/HMP2L, HDCB-305W/HDCB-315W를 구분한다.
- 옵션 ID 충돌/수동 매핑 불일치는 API 작업 결과의 matching_audit로 보고한다. 기존 자료를 대량 수정하지 않는다. 신규 미매칭 옵션은 unmatched_options에 보관한다.
- 기존 exposure_lookup/revenue_exposure 및 API 요청 간격·429 재시도는 변경하지 않았다. 기존 정상 ID/수동 링크는 미확인 응답이나 Excel 빈값으로 지우지 않는다.
- 신규 키 저장은 Windows DPAPI 필수다. 실패하면 고정된 오류만 표시하고 전체 설정 저장을 롤백한다. 기존 plain64/구형 값 읽기 호환성은 유지하며 실행 시 SQLite 백업 후 DPAPI 재암호화/복호화 검증을 거쳐 트랜잭션으로 변환한다. 현재 운영 키 2개는 이미 DPAPI이므로 변환 대상 없음.
- 로그 포맷터가 메모리에서 확인한 키 원문을 예외 traceback까지 마스킹한다. 세션 인증/127.0.0.1 수신 유지.

## 변경 파일
pricing.py, business_core.py, webapp/service.py, webapp/backend.py, webapp/launcher.py,
webapp/src/main.tsx, webapp/src/shared.tsx, webapp/static 빌드 파일,
tests/test_stabilization.py, tests/test_web_application.py, .gitignore, README.txt, VERSION_HISTORY.txt.
기존 UI 백업은 수정하지 않았다. 출처 정보는 settings의 price_provenance:<상품행ID>에 저장하므로 스키마 변경이 없다.

## 검증
- 기존 회귀 235개 통과 (동결된 기존 UI/로직 및 재사용 모듈 기준).
- 웹 회귀 26개 통과. 의도적으로 수정한 메서드의 AST 동일성 검사는 동작 검증으로 대체했다.
- v0.6.1 신규 13개 통과: 쿠폰 가격, 수동 저장, 정확한 모델, 배송 조건, 반복 동기화, 미등록 모델, 실제 Windows DPAPI 왕복/실패/롤백, 구형 키 변환, 로그 마스킹, Excel 헤더·빈 쿠폰가 보존, 모델 충돌 보고, 혼합 배송 옵션 링크 격리.
- TypeScript 타입 검사, Vite 빌드 통과.
- 변경 전 DB 무결성 ok. 상품 2344 / 매출 6869 / 입고 459 / 재고 스냅샷 210 / 옵션 매핑 1156 / 노출 이력 2447. 옵션별 복수 모델 충돌 0, 수동 매핑 불일치 0. 모델 미입력 1185행은 자동 대량 수정하지 않음.

## 공식 API 확인 및 제한
상품 조회 문서의 salePrice는 판매가, originalPrice는 할인율 기준 정가다. originalPrice를 쿠폰 적용가로 사용하지 않는다.
https://developers.coupang.com/en/api/products/querying-product

즉시할인 쿠폰 아이템 조회에는 vendorItemId, 적용 시작/종료일, APPLIED/STANDBY/PAUSED/EXPIRED 상태가 있다. 이 응답에는 최종 쿠폰 적용 가격이 없다.
https://developers.coupang.com/ko/api/promotions/instant-discount-coupon-query-one-coupon-couponitemid?market=KR

이번 패치에 쿠폰 전용 API 자동 수집은 포함하지 않았다. 상품 API 응답의 미확인 필드를 쿠폰가로 추정하지 않는다. 따라서 ‘쿠폰 미적용’과 ‘쿠폰 조회 실패’ 상태를 자동 판정하지 않으며 미수집으로 남긴다. 확정 쿠폰가는 수동 입력 또는 Excel 가져오기로 반영할 수 있다. API 자동 수집에는 쿠폰 계약/목록/할인 규칙 및 중복·회원별 혜택 검증이 추가로 필요하다.
실제 쿠팡 API 호출, 가격/재고 변경, 전체 매출 재수집, EXE 빌드는 실행하지 않았다. 마진/매출은 기존 업무 기준을 유지하며 이번 실판매가 비교는 상품 지도가 비교를 대상으로 한다.

## 운영 적용 확인
적용·재시작 전후 기존 18개 테이블 전체 행 해시 동일. 스키마/상품/매출/재고/입고/이력 데이터 변경 없음. 실제 실행 경로에서 v0.6.1 health 및 6개 기본 API HTTP 200 확인. Chrome에서 실판매가·쿠폰 확인 상태·출처 표시 확인.
