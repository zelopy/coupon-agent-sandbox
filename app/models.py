from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class CouponStatus(StrEnum):
    ACTIVE = "ACTIVE"
    USED = "USED"
    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"


class Coupon(BaseModel):
    code: str
    discount_amount: int = Field(gt=0)
    expires_at: datetime
    status: CouponStatus = CouponStatus.ACTIVE
    used_at: datetime | None = None


class RedeemRequest(BaseModel):
    order_amount: int = Field(gt=0)


class RedeemResponse(BaseModel):
    code: str
    discount_applied: int
    final_amount: int


class CancelResponse(BaseModel):
    code: str
    status: CouponStatus


class CouponDetailResponse(BaseModel):
    code: str
    discount_amount: int
    expires_at: datetime
    status: CouponStatus
    used_at: datetime | None = None
