# 노출 ID 변경 추적 점검 (2026-12-22)

기준 main 6d9f64b. 사용자 요청은 의심 증상 확인이며 이번에는 제품 코드/DB를 수정하지 않았다.

## 확인 결과
- 운영 DB mode=ro 집계: exposure_id 이벤트85건 전부 확인완료. 최종 이벤트 2026-11-17, 11월18일 이후 신규0건. 마지막 상품 수집 설정은 2026-12-22. 화면0건은 현재 미확인 이벤트 집계와 일치한다.
- dashboard_read.build는 _product_event_rows(False,100000)를 집계한다. 단순 화면 표시 오류보다 이벤트 생성 경로가 문제다.
- business_core.BusinessService._merge_api_products의 final_product_id = existing_pid or trusted_pid or product_id 때문에 기존 ID가 있으면 새로운 옵션 단위 API ID로 바뀌지 않는다. exposure_source도 비워져 새 변경 이벤트 생성 조건에 도달하지 못한다.
- _sync_product_data의 매출 fallback은 missing ID 집합에 있는 옵션만 대상으로 제한한다. 이미 ID가 있는 옵션의 변경 확인이 빠진다.
- _apply_revenue_exposure_map는 새 증거를 이력에 저장할 수 있지만 old_pid가 있으면 continue한다. 이후 if old_pid 조건으로 생성하려는 이벤트 분기는 도달 불가능하다.

## 재현
현재 business_core.py에서 실제 메서드를 AST로 추출해 임시 메모리 DB에서 실행했다. 합성 옵션101의 저장 ID700에 새 옵션 증거800을 공급: 새 이력1건, 현재 ID700 유지, 변경 이벤트0건, 반환(touched,changed)=(0,0). 운영 DB 및 키 미변경. 실제 쿠팡/WING 현재 ID와 옵션별 대조는 미실행이므로 누락된 실제 변경 총건수는 확정하지 않았다.

## 수정 방향 (미구현)
수동 확정 링크/ID 보호와 API 관측 변경 추적을 분리해야 한다. 동일 옵션/등록상품의 검증된 새 증거는 수동 링크를 덮어쓰지 않더라도 변경 확인 알림으로 남겨야 한다. 일반 API 관리 값은 최신 동일 옵션 증거로 갱신하되 과거 매출 증거로 역행하지 않아야 한다. 빈 ID만 조회하는 제한, 중복 알림 방지, 충돌 증거 제외, 기간 분할/호출 제한을 함께 검증할 필요가 있다. 과거 실제 변경 시각/미관측 이력은 임의 생성하지 않는다.

기존 test_exposure_preservation.py는 legacy_backup 코드를 검사한다. 후속 회귀 테스트는 실제 business_core 경로를 대상으로 작성해야 한다. 이번 점검은 합성 재현1건과 읽기 전용 SQL 집계만 실행했으며 전체 테스트/빌드/브라우저 검증은 미실행이다.