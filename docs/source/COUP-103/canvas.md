# [COUP-103] 만료 쿠폰 유예 기간(Grace Period) 사용 허용

- **참조 정본(Bundle):** `docs/bundle/policies/coupon.md`
- **상태:** `Ready for Coding`

---

## R — Requirements (요구사항 및 업무 규칙)
- **목적:** 만료 직후 쿠폰을 사용하지 못했다는 고객 문의(CS)를 줄이기 위해, 만료 시각 이후에도 **72시간 동안은 쿠폰 사용을 허용**한다.
- **핵심 업무 규칙:**
  1. 존재하지 않는 쿠폰 코드 요청 시 기존과 같이 `404 COUPON_NOT_FOUND`를 반환한다.
  2. 쿠폰 상태가 `ACTIVE`가 아니면 기존과 같이 `409 COUPON_NOT_ACTIVE`를 반환한다.
  3. `expires_at <= current_time`이더라도 `current_time < expires_at + timedelta(hours=72)`이면 **정상 사용 처리**한다.
  4. `current_time >= expires_at + timedelta(hours=72)`인 경우에만 `400 COUPON_EXPIRED`를 반환한다.
  5. 주문 금액 검증(`ORDER_AMOUNT_TOO_LOW`)과 사용 처리(`USED`, `used_at` 기록)는 기존과 동일하다.
- **인터페이스 명세:**
  - **Endpoint:** 기존 `POST /api/v1/coupons/{code}/redeem` (변경 없음)
  - **Request / Response:** 기존 `RedeemRequest` / `RedeemResponse` (변경 없음)

---

## E — Entities (데이터 모델 및 스키마)
- 모델 변경 없음.
- `app/service.py`에 모듈 상수 `EXPIRY_GRACE_PERIOD = timedelta(hours=72)` 추가.

---

## A — Approach (구현 방향 및 제외한 대안)
- **선택한 구현 방식:** `CouponService.redeem_coupon`의 만료 판정 조건을 `coupon.expires_at + EXPIRY_GRACE_PERIOD <= current_time`으로 변경한다.
- **검토했지만 제외한 대안:**
  - ❌ 쿠폰 발급 시 `expires_at`을 72시간 늘려 저장: 고객에게 노출되는 만료 시각이 달라지므로 제외한다.
  - ❌ 유예 기간 사용 시 별도 상태(`GRACE_USED`) 도입: 상태 체계가 복잡해지므로 기존 `USED`를 사용한다.

---

## S — Structure (구현 파일 위치)
- `app/service.py`: `EXPIRY_GRACE_PERIOD` 상수 추가 및 `redeem_coupon` 만료 조건 수정
- `tests/test_coupon_service.py`: 유예 기간 테스트 추가, 기존 `test_redeem_coupon_rejects_expired`를 유예 기간 기준으로 수정

---

## O — Operations (작업 순서 및 테스트 계획)
1. `app/service.py`에 `EXPIRY_GRACE_PERIOD` 추가 및 만료 판정 수정
2. `tests/test_coupon_service.py` 수정 후 `ruff`, `mypy`, `pytest` 실행
   - [ ] 유예 기간 내 사용: 만료 1분 후 사용 시 정상 처리(`USED`)
   - [ ] 유예 기간 경계: 만료 후 정확히 72시간 시점 사용 시 `400 COUPON_EXPIRED`
   - [ ] 유예 기간 초과: 만료 후 72시간 1분 경과 시 `400 COUPON_EXPIRED`
   - [ ] 기존 `test_redeem_coupon_rejects_expired`: 만료 1분 후 → 정상 사용으로 기대값 변경

---

## N — Norms (코딩 규칙)
- 루트 `AGENTS.md` 규칙을 준수한다.

---

## S — Safeguards (안전장치)
- `docs/bundle/policies/coupon.md`의 정책과 충돌하는 조건이 발견되면 임의로 수정하지 않고 작업을 멈춘 뒤 질문한다.
