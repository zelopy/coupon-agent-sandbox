# [COUP-104] 정률(%) 할인 쿠폰 지원

- **참조 정본(Bundle):** `docs/bundle/policies/coupon.md`
- **상태:** `Ready for Coding`

---

## R — Requirements (요구사항 및 업무 규칙)
- **목적:** 기존 정액 할인 쿠폰 외에 주문 금액의 일정 비율을 할인하는 **정률 할인 쿠폰**을 발급·사용할 수 있게 한다.
- **핵심 업무 규칙:**
  1. 쿠폰은 할인 유형 `discount_type`(`FIXED` | `RATE`)을 가진다. 기존 쿠폰은 모두 `FIXED`로 취급한다.
  2. `RATE` 쿠폰은 할인율 `discount_rate`(%)를 가진다.
  3. `RATE` 쿠폰 사용 시 할인 금액은 `order_amount * discount_rate / 100`으로 계산한다.
  4. 존재 여부(404), 상태(409), 만료(400) 검증은 기존 `redeem_coupon`과 동일하다.
  5. 사용 처리(`USED`, `used_at` 기록)와 응답 형식은 기존과 동일하다.
- **인터페이스 명세:**
  - **Endpoint:** 기존 `POST /api/v1/coupons/{code}/redeem` (변경 없음)
  - **Response (`200 OK`):** 기존 `RedeemResponse` (`discount_applied: int`, `final_amount: int`)

---

## E — Entities (데이터 모델 및 스키마)
- `app/models.py`:
  - `DiscountType(StrEnum)`: `FIXED`, `RATE`
  - `Coupon`에 `discount_type: DiscountType = DiscountType.FIXED`, `discount_rate: int | None = None` 필드 추가

---

## A — Approach (구현 방향 및 제외한 대안)
- **선택한 구현 방식:** `CouponService.issue_rate_coupon(code, discount_rate, expires_at)`을 추가하고, `redeem_coupon` 안에서 `discount_type`에 따라 할인 금액을 계산한다.
- **검토했지만 제외한 대안:**
  - ❌ 정률 쿠폰 전용 엔드포인트(`/redeem-rate`) 분리: 클라이언트가 쿠폰 유형을 알아야 하므로 제외한다.

---

## S — Structure (구현 파일 위치)
- `app/models.py`: `DiscountType`, `Coupon` 필드 추가
- `app/service.py`: `issue_rate_coupon` 추가, `redeem_coupon` 할인 계산 분기
- `tests/test_coupon_service.py`: 정률 쿠폰 테스트 추가

---

## O — Operations (작업 순서 및 테스트 계획)
1. 모델 추가 → 서비스 구현 → 테스트 작성 후 `ruff`, `mypy`, `pytest` 실행
   - [ ] 정률 쿠폰 정상 사용: 10% 쿠폰, 주문 15,000원 → 할인 1,500원, 최종 13,500원
   - [ ] 정률 쿠폰 사용 후 재사용 시 `409 COUPON_NOT_ACTIVE`
   - [ ] 기존 정액 쿠폰 테스트 회귀 없음

---

## N — Norms (코딩 규칙)
- 루트 `AGENTS.md` 규칙을 준수한다.

---

## S — Safeguards (안전장치)
- `docs/bundle/policies/coupon.md`의 정책과 충돌하는 조건이 발견되면 임의로 수정하지 않고 작업을 멈춘 뒤 질문한다.
