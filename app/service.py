from datetime import UTC, datetime, timedelta

from app.models import (
    CancelResponse,
    Coupon,
    CouponDetailResponse,
    CouponStatus,
    RedeemResponse,
)
from app.repository import InMemoryCouponRepository


class CouponError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class CouponService:
    def __init__(self, repo: InMemoryCouponRepository) -> None:
        self._repo = repo

    def issue_coupon(self, code: str, discount_amount: int, expires_at: datetime) -> Coupon:
        coupon = Coupon(code=code, discount_amount=discount_amount, expires_at=expires_at)
        self._repo.save(coupon)
        return coupon

    def redeem_coupon(
        self,
        code: str,
        order_amount: int,
        now: datetime | None = None,
    ) -> RedeemResponse:
        current_time = now or datetime.now(UTC)
        coupon = self._repo.get_by_code(code)

        if coupon is None:
            raise CouponError("COUPON_NOT_FOUND", "존재하지 않는 쿠폰입니다.", status_code=404)

        if coupon.status != CouponStatus.ACTIVE:
            raise CouponError(
                "COUPON_NOT_ACTIVE",
                "사용 가능한 상태의 쿠폰이 아닙니다.",
                status_code=409,
            )

        if coupon.expires_at <= current_time:
            raise CouponError("COUPON_EXPIRED", "만료된 쿠폰입니다.", status_code=400)

        if order_amount < coupon.discount_amount:
            raise CouponError(
                "ORDER_AMOUNT_TOO_LOW",
                "주문 금액이 쿠폰 할인 금액보다 작습니다.",
                status_code=400,
            )

        coupon.status = CouponStatus.USED
        coupon.used_at = current_time
        self._repo.save(coupon)

        return RedeemResponse(
            code=coupon.code,
            discount_applied=coupon.discount_amount,
            final_amount=order_amount - coupon.discount_amount,
        )

    def cancel_coupon(
        self,
        code: str,
        now: datetime | None = None,
    ) -> CancelResponse:
        current_time = now or datetime.now(UTC)
        coupon = self._repo.get_by_code(code)

        if coupon is None:
            raise CouponError("COUPON_NOT_FOUND", "존재하지 않는 쿠폰입니다.", status_code=404)

        if coupon.status != CouponStatus.USED or coupon.used_at is None:
            raise CouponError(
                "COUPON_NOT_USED",
                "사용 완료된 상태가 아닙니다.",
                status_code=409,
            )

        if coupon.expires_at <= current_time:
            raise CouponError("COUPON_EXPIRED", "만료된 쿠폰입니다.", status_code=400)

        if current_time - coupon.used_at > timedelta(hours=24):
            raise CouponError(
                "CANCEL_WINDOW_EXCEEDED",
                "취소 가능 기한(24시간)이 초과되었습니다.",
                status_code=400,
            )

        coupon.status = CouponStatus.ACTIVE
        coupon.used_at = None
        self._repo.save(coupon)

        return CancelResponse(
            code=coupon.code,
            status=coupon.status,
        )

    def get_coupon(self, code: str) -> CouponDetailResponse:
        coupon = self._repo.get_by_code(code)
        if coupon is None:
            raise CouponError("COUPON_NOT_FOUND", "존재하지 않는 쿠폰입니다.", status_code=404)
        return CouponDetailResponse(
            code=coupon.code,
            discount_amount=coupon.discount_amount,
            expires_at=coupon.expires_at,
            status=coupon.status,
            used_at=coupon.used_at,
        )
