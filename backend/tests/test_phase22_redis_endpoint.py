import pytest

from app.core.startup_checks import _has_valid_redis_endpoint


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "redis://",
        "redis://localhost:6379/0",
        "redis://127.0.0.1:6379/0",
        "redis://[::1]:6379/0",
        "redis://cache:0/0",
        "redis://cache:invalid/0",
    ],
)
def test_rejects_missing_malformed_and_loopback_redis_endpoints(value):
    assert not _has_valid_redis_endpoint(value)


@pytest.mark.parametrize(
    "value",
    [
        "redis://redis.internal:6379/0",
        "rediss://redis.example.net:6380/0",
    ],
)
def test_accepts_shared_non_loopback_redis_endpoints(value):
    assert _has_valid_redis_endpoint(value)
