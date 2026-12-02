from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from app.models import CancelResponse, CouponDetailResponse, RedeemRequest, RedeemResponse
from app.repository import InMemoryCouponRepository
from app.service import CouponError, CouponService

app = FastAPI(title="Coupon Sandbox API")
_repo = InMemoryCouponRepository()


def get_coupon_service() -> CouponService:
    return CouponService(_repo)


@app.exception_handler(CouponError)
async def handle_coupon_error(_: Request, exc: CouponError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error_code": exc.code, "message": exc.message},
    )


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/coupons/{code}/redeem", response_model=RedeemResponse)
def redeem_coupon(
    code: str,
    payload: RedeemRequest,
    service: CouponService = Depends(get_coupon_service),  # noqa: B008
) -> RedeemResponse:
    return service.redeem_coupon(code=code, order_amount=payload.order_amount)


@app.post("/api/v1/coupons/{code}/cancel", response_model=CancelResponse)
def cancel_coupon(
    code: str,
    service: CouponService = Depends(get_coupon_service),  # noqa: B008
) -> CancelResponse:
    return service.cancel_coupon(code=code)


@app.get("/api/v1/coupons/{code}", response_model=CouponDetailResponse)
def get_coupon(
    code: str,
    service: CouponService = Depends(get_coupon_service),  # noqa: B008
) -> CouponDetailResponse:
    return service.get_coupon(code=code)
