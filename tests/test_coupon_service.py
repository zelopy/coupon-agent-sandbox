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


def test_cancel_coupon_success(
    repo: InMemoryCouponRepository,
    service: CouponService,
) -> None:
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    service.issue_coupon("CANC1", 3000, now + timedelta(days=2))
    service.redeem_coupon("CANC1", order_amount=10000, now=now)

    cancel_time = now + timedelta(hours=5)
    result = service.cancel_coupon("CANC1", now=cancel_time)

    assert result.code == "CANC1"
    assert result.status == CouponStatus.ACTIVE
    saved = repo.get_by_code("CANC1")
    assert saved is not None
    assert saved.status == CouponStatus.ACTIVE
    assert saved.used_at is None


def test_cancel_coupon_not_found(service: CouponService) -> None:
    with pytest.raises(CouponError) as exc_info:
        service.cancel_coupon("NONEXISTENT")

    assert exc_info.value.code == "COUPON_NOT_FOUND"
    assert exc_info.value.status_code == 404


def test_cancel_coupon_not_used(service: CouponService) -> None:
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    service.issue_coupon("ACTIVE1", 1000, now + timedelta(days=1))

    with pytest.raises(CouponError) as exc_info:
        service.cancel_coupon("ACTIVE1", now=now)

    assert exc_info.value.code == "COUPON_NOT_USED"
    assert exc_info.value.status_code == 409


def test_cancel_coupon_window_exceeded(service: CouponService) -> None:
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    service.issue_coupon("OLD1", 1000, now + timedelta(days=5))
    service.redeem_coupon("OLD1", order_amount=5000, now=now)

    cancel_time = now + timedelta(hours=24, minutes=1)
    with pytest.raises(CouponError) as exc_info:
        service.cancel_coupon("OLD1", now=cancel_time)

    assert exc_info.value.code == "CANCEL_WINDOW_EXCEEDED"
    assert exc_info.value.status_code == 400


def test_cancel_coupon_expired(service: CouponService) -> None:
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    service.issue_coupon("EXPD1", 1000, now + timedelta(hours=2))
    service.redeem_coupon("EXPD1", order_amount=5000, now=now)

    cancel_time = now + timedelta(hours=3)
    with pytest.raises(CouponError) as exc_info:
        service.cancel_coupon("EXPD1", now=cancel_time)

    assert exc_info.value.code == "COUPON_EXPIRED"
    assert exc_info.value.status_code == 400


def test_cancel_endpoint(repo: InMemoryCouponRepository, service: CouponService) -> None:
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    service.issue_coupon("API_CANC", 2000, now + timedelta(days=1))
    service.redeem_coupon("API_CANC", order_amount=10000, now=now)

    app.dependency_overrides[get_coupon_service] = lambda: service

    client = TestClient(app)
    res = client.post("/api/v1/coupons/API_CANC/cancel")

    assert res.status_code == 200
    assert res.json() == {"code": "API_CANC", "status": "ACTIVE"}
    app.dependency_overrides.clear()


def test_get_coupon_success_active(service: CouponService) -> None:
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    service.issue_coupon("GET1", 2000, now + timedelta(days=1))

    result = service.get_coupon("GET1")

    assert result.code == "GET1"
    assert result.discount_amount == 2000
    assert result.status == CouponStatus.ACTIVE
    assert result.used_at is None


def test_get_coupon_success_used(service: CouponService) -> None:
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    service.issue_coupon("GET2", 2000, now + timedelta(days=1))
    service.redeem_coupon("GET2", order_amount=10000, now=now)

    result = service.get_coupon("GET2")

    assert result.code == "GET2"
    assert result.status == CouponStatus.USED
    assert result.used_at == now


def test_get_coupon_no_side_effect_on_expired_active(
    repo: InMemoryCouponRepository,
    service: CouponService,
) -> None:
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    service.issue_coupon("GET_OLD", 2000, now - timedelta(hours=1))

    result = service.get_coupon("GET_OLD")

    assert result.status == CouponStatus.ACTIVE
    saved = repo.get_by_code("GET_OLD")
    assert saved is not None
    assert saved.status == CouponStatus.ACTIVE


def test_get_coupon_not_found(service: CouponService) -> None:
    with pytest.raises(CouponError) as exc_info:
        service.get_coupon("NONEXISTENT")

    assert exc_info.value.code == "COUPON_NOT_FOUND"
    assert exc_info.value.status_code == 404


def test_get_coupon_endpoint_200(repo: InMemoryCouponRepository, service: CouponService) -> None:
    future = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    service.issue_coupon("API_GET", 4000, future)
    app.dependency_overrides[get_coupon_service] = lambda: service

    client = TestClient(app)
    res = client.get("/api/v1/coupons/API_GET")

    assert res.status_code == 200
    data = res.json()
    assert data["code"] == "API_GET"
    assert data["discount_amount"] == 4000
    assert data["status"] == "ACTIVE"
    assert data["used_at"] is None
    app.dependency_overrides.clear()


def test_get_coupon_endpoint_404(service: CouponService) -> None:
    app.dependency_overrides[get_coupon_service] = lambda: service

    client = TestClient(app)
    res = client.get("/api/v1/coupons/NOTFOUND")

    assert res.status_code == 404
    assert res.json() == {"error_code": "COUPON_NOT_FOUND", "message": "존재하지 않는 쿠폰입니다."}
    app.dependency_overrides.clear()
