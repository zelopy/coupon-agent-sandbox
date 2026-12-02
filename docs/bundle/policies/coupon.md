# 쿠폰 도메인 정책 정본 (Coupon Policy)

## 1. 쿠폰 사용 정책
- 모든 쿠폰은 **1회만 사용**할 수 있으며 중복 사용을 금지한다.
- 모든 시간 판정은 **UTC(Timezone-aware datetime)**를 기준으로 한다.
- `expires_at <= current_time`인 경우 만료된 쿠폰으로 간주해 사용할 수 없다.
- 주문 금액(`order_amount`)이 쿠폰 할인 금액(`discount_amount`)보다 작으면 사용할 수 없다.

## 2. 쿠폰 사용 취소(복원) 정책
- 이미 사용 완료된(`USED`) 쿠폰만 사용 취소를 요청할 수 있다. (`ACTIVE`, `CANCELED`, `EXPIRED` 상태는 취소 불가)
- **취소 가능 기한:** 쿠폰 사용 시각(`used_at`)으로부터 **24시간 이내**여야 하며, 동시에 쿠폰 만료 시각(`expires_at`) 이전이어야 한다.
- **복원 상태:** 취소가 완료되면 쿠폰 상태는 `ACTIVE`로 되돌아가고, `used_at`은 `None`으로 초기화된다.