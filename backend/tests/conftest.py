import pytest

from app import security


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    """Every test starts with an empty per-IP rate-limit table (all TestClient requests share one IP)."""
    security.reset_rate_limits()
    yield
    security.reset_rate_limits()
