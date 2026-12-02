from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app, get_coupon_service
from app.models import CouponStatus
from app.repository import InMemoryCouponRepository
from app.service import CouponError, CouponService


@pytest.fixture
def repo() -> InMemoryCouponRepository:
    return InMemoryCouponRepository()


@pytest.fixture
def service(repo: InMemoryCouponRepository) -> CouponService:
    return CouponService(repo)


def test_redeem_coupon_success(
    repo: InMemoryCouponRepository,
    service: CouponService,
) -> None:
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    service.issue_coupon("WELCOME10", 3000, now + timedelta(days=1))

    result = service.redeem_coupon("WELCOME10", order_amount=15000, now=now)

    assert result.discount_applied == 3000
    assert result.final_amount == 12000
    saved = repo.get_by_code("WELCOME10")
    assert saved is not None
    assert saved.status == CouponStatus.USED
    assert saved.used_at == now


def test_redeem_coupon_rejects_duplicate_use(service: CouponService) -> None:
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    service.issue_coupon("ONCE", 2000, now + timedelta(days=1))
    service.redeem_coupon("ONCE", order_amount=10000, now=now)

    with pytest.raises(CouponError) as exc_info:
        service.redeem_coupon("ONCE", order_amount=10000, now=now)

    assert exc_info.value.code == "COUPON_NOT_ACTIVE"


def test_redeem_coupon_rejects_expired(service: CouponService) -> None:
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    service.issue_coupon("OLD", 2000, now - timedelta(minutes=1))

    with pytest.raises(CouponError) as exc_info:
        service.redeem_coupon("OLD", order_amount=10000, now=now)

    assert exc_info.value.code == "COUPON_EXPIRED"


def test_redeem_endpoint(repo: InMemoryCouponRepository, service: CouponService) -> None:
    future = datetime.now(UTC) + timedelta(days=7)
    service.issue_coupon("API5000", 5000, future)
    app.dependency_overrides[get_coupon_service] = lambda: service

    client = TestClient(app)
    res = client.post("/api/v1/coupons/API5000/redeem", json={"order_amount": 20000})

    assert res.status_code == 200
    assert res.json() == {"code": "API5000", "discount_applied": 5000, "final_amount": 15000}
    app.dependency_overrides.clear()
