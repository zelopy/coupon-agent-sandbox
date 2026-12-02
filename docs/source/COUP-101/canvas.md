# [COUP-101] 쿠폰 사용 취소(복원) API 및 서비스 구현

- **참조 정본(Bundle):** `docs/bundle/policies/coupon.md`
- **상태:** `Ready for Coding`

---

## R — Requirements (요구사항 및 업무 규칙)
- **목적:** 주문 취소 등으로 인해 이미 사용한 쿠폰을 다시 사용할 수 있도록 복원하는 기능을 제공한다.
- **핵심 업무 규칙 (`docs/bundle/policies/coupon.md` 2항 준수):**
  1. 존재하지 않는 쿠폰 코드 요청 시 `404 COUPON_NOT_FOUND`를 반환한다.
  2. 쿠폰 상태가 `USED`가 아니거나 `used_at`이 없는 경우 `409 COUPON_NOT_USED`를 반환한다.
  3. 현재 시각 기준으로 쿠폰이 이미 만료(`expires_at <= current_time`)되었다면 `400 COUPON_EXPIRED`를 반환한다.
  4. 사용 시각(`used_at`)으로부터 24시간을 초과(`current_time - used_at > timedelta(hours=24)`)한 경우 `400 CANCEL_WINDOW_EXCEEDED`를 반환한다.
  5. 모든 조건을 통과하면 쿠폰 상태를 `ACTIVE`로 변경하고 `used_at`을 `None`으로 초기화한 뒤 저장한다.
- **인터페이스 명세:**
  - **Endpoint:** `POST /api/v1/coupons/{code}/cancel`
  - **Request Body:** 없음
  - **Response (`200 OK`):** `CancelResponse` (`code: str`, `status: CouponStatus`)

---

## E — Entities (데이터 모델 및 스키마)
- `app/models.py`에 응답 스키마 추가:
  - `CancelResponse(BaseModel)`: `code: str`, `status: CouponStatus`

---

## A — Approach (구현 방향 및 제외한 대안)
- **선택한 구현 방식:** `CouponService.cancel_coupon(code: str, now: datetime | None = None) -> CancelResponse` 메서드를 추가해 기존 `redeem_coupon`과 동일한 패턴으로 검증 후 `InMemoryCouponRepository.save`로 갱신한다.
- **검토했지만 제외한 대안:**
  - ❌ 새로운 상태 `RESTORED` 도입: 정본 정책(`docs/bundle/policies/coupon.md`)에 따라 취소 후 재사용이 가능해야 하므로 기존 `CouponStatus.ACTIVE`를 그대로 사용한다.

---

## S — Structure (구현 파일 위치)
- `app/models.py`: `CancelResponse` 모델 추가
- `app/service.py`: `CouponService.cancel_coupon` 메서드 추가
- `app/main.py`: `POST /api/v1/coupons/{code}/cancel` 엔드포인트 추가
- `tests/test_coupon_service.py`: 취소 기능 단위 테스트 및 엔드포인트 테스트 추가

---

## O — Operations (작업 순서 및 테스트 계획)
1. `app/models.py`에 `CancelResponse` 정의
2. `app/service.py`에 `cancel_coupon` 비즈니스 로직 구현
3. `app/main.py`에 `POST /api/v1/coupons/{code}/cancel` 라우트 연결
4. `tests/test_coupon_service.py`에 아래 시나리오 테스트 추가 후 `ruff`, `mypy`, `pytest` 실행
   - [ ] 정상 취소: 사용 후 24시간 이내 & 만료 전 쿠폰 취소 시 `ACTIVE` 및 `used_at is None` 복원
   - [ ] 상태 오류: `ACTIVE` 상태 쿠폰 취소 요청 시 `409 COUPON_NOT_USED`
   - [ ] 기한 초과: 사용 후 24시간 1분 경과 시 `400 CANCEL_WINDOW_EXCEEDED`
   - [ ] 만료 초과: 사용 후 1시간 지났으나 `expires_at`이 지난 경우 `400 COUPON_EXPIRED`
   - [ ] 엔드포인트 호출: `POST /api/v1/coupons/{code}/cancel` 200 응답 검증

---

## N — Norms (코딩 규칙)
- 루트 `AGENTS.md` 규칙을 준수한다.
- 시간 비교는 반드시 `datetime.now(UTC)`를 사용한다.

---

## S — Safeguards (안전장치)
- `docs/bundle/policies/coupon.md`의 정책과 충돌하는 조건이 발견되면 임의로 수정하지 않고 작업을 멈춘 뒤 질문한다.
<!-- trigger preflight check -->
