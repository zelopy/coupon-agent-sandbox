# [COUP-102] 쿠폰 단건 조회 API 및 서비스 구현

- **참조 정본(Bundle):** `docs/bundle/policies/coupon.md`
- **상태:** `Ready for Coding`

---

## R — Requirements (요구사항 및 업무 규칙)
- **목적:** 고객센터·주문 화면에서 쿠폰 코드로 쿠폰의 현재 정보(할인 금액, 만료 시각, 상태, 사용 시각)를 조회할 수 있도록 한다.
- **핵심 업무 규칙:**
  1. 존재하지 않는 쿠폰 코드 요청 시 `404 COUPON_NOT_FOUND`를 반환한다. (기존 `redeem_coupon`과 동일한 에러 코드·메시지 `"존재하지 않는 쿠폰입니다."` 사용)
  2. 조회는 **읽기 전용**이다. 쿠폰 상태나 `used_at`을 변경하거나 `save`를 호출하지 않는다.
  3. 저장소에 저장된 `status`를 **그대로** 반환한다. 조회 시점에 만료 여부를 계산해 `EXPIRED`로 바꾸거나 에러를 내지 않는다. (만료 판정은 사용·취소 시점의 책임이며 정본 1·2항 범위)
  4. 응답의 `expires_at`, `used_at`은 저장된 timezone-aware UTC 값을 그대로 직렬화한다. `used_at`이 없으면 `null`이다.
- **인터페이스 명세:**
  - **Endpoint:** `GET /api/v1/coupons/{code}`
  - **Request Body:** 없음
  - **Response (`200 OK`):** `CouponDetailResponse`
  - **Error:** `404` → `{"error_code": "COUPON_NOT_FOUND", "message": "존재하지 않는 쿠폰입니다."}` (기존 전역 `CouponError` 핸들러 사용)

---

## E — Entities (데이터 모델 및 스키마)
- `app/models.py`에 응답 스키마 추가:
  - `CouponDetailResponse(BaseModel)`:
    - `code: str`
    - `discount_amount: int`
    - `expires_at: datetime`
    - `status: CouponStatus`
    - `used_at: datetime | None = None`
- 기존 `Coupon` 모델과 `CouponStatus`는 변경하지 않는다.

---

## A — Approach (구현 방향 및 제외한 대안)
- **선택한 구현 방식:** `CouponService.get_coupon(code: str) -> CouponDetailResponse` 메서드를 추가한다. `InMemoryCouponRepository.get_by_code`로 조회하고, 없으면 `CouponError("COUPON_NOT_FOUND", ..., status_code=404)`를 던진다. 시간 판정이 없으므로 `now` 인자는 받지 않는다.
- **검토했지만 제외한 대안:**
  - ❌ 내부 `Coupon` 모델을 `response_model`로 그대로 반환: 도메인 모델과 API 계약이 결합되므로 전용 응답 스키마를 둔다.
  - ❌ 조회 시 만료 쿠폰을 `EXPIRED`로 자동 전환해 저장: 조회가 부수 효과를 가지게 되므로 제외한다 (요구사항 2·3).

---

## S — Structure (구현 파일 위치)
- `app/models.py`: `CouponDetailResponse` 모델 추가
- `app/service.py`: `CouponService.get_coupon` 메서드 추가
- `app/main.py`: `GET /api/v1/coupons/{code}` 엔드포인트 추가 (`response_model=CouponDetailResponse`)
- `tests/test_coupon_service.py`: 조회 기능 단위 테스트 및 엔드포인트 테스트 추가

---

## O — Operations (작업 순서 및 테스트 계획)
1. `app/models.py`에 `CouponDetailResponse` 정의
2. `app/service.py`에 `get_coupon` 구현
3. `app/main.py`에 `GET /api/v1/coupons/{code}` 라우트 연결 (로직 없이 서비스 호출만)
4. `tests/test_coupon_service.py`에 아래 시나리오 테스트 추가 후 `ruff`, `mypy`, `pytest` 실행
   - [ ] 정상 조회(미사용): `ACTIVE` 쿠폰 조회 시 `status == ACTIVE`, `used_at is None`
   - [ ] 정상 조회(사용 후): `redeem_coupon` 후 조회 시 `status == USED`, `used_at == now`
   - [ ] 부수 효과 없음: 만료 시각이 지난 `ACTIVE` 쿠폰을 조회해도 `status == ACTIVE`이며 저장소 값이 바뀌지 않음
   - [ ] 미존재: 없는 코드 조회 시 `CouponError` `code == "COUPON_NOT_FOUND"`, `status_code == 404`
   - [ ] 엔드포인트 200: `GET /api/v1/coupons/{code}` 응답 JSON의 `code`, `discount_amount`, `status`, `used_at` 검증
   - [ ] 엔드포인트 404: 없는 코드 요청 시 `404` 및 `error_code == "COUPON_NOT_FOUND"`

---

## N — Norms (코딩 규칙)
- 루트 `AGENTS.md` 규칙을 준수한다.
- 테스트 고정 시각은 `datetime(2026, 12, 1, 10, 0, tzinfo=UTC)`를 사용한다.

---

## S — Safeguards (안전장치)
- `docs/bundle/policies/coupon.md`의 정책과 충돌하는 조건이 발견되면 임의로 수정하지 않고 작업을 멈춘 뒤 질문한다.
