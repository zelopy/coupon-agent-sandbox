from app.models import Coupon


class InMemoryCouponRepository:
    def __init__(self) -> None:
        self._store: dict[str, Coupon] = {}

    def save(self, coupon: Coupon) -> None:
        self._store[coupon.code] = coupon.model_copy(deep=True)

    def get_by_code(self, code: str) -> Coupon | None:
        found = self._store.get(code)
        return found.model_copy(deep=True) if found is not None else None
