import httpx

from app.stock_client import StockClient


def test_get_stock_retries_then_succeeds_on_503():
    # Arrange: the first call returns 503, the second succeeds.
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(503, json={"error": "service_unavailable"})
        return httpx.Response(
            200,
            json={
                "part_number": "RL171482",
                "warehouses": {"DAL": 101, "PHX": 91, "ATL": 66},
                "as_of": "2026-10-12T08:00:00-05:00",
            },
        )

    sleeps = []
    client = StockClient(
        base_url="http://test",
        max_retries=3,
        backoff_base_seconds=0.01,
        transport=httpx.MockTransport(handler),
        sleep=sleeps.append,
    )

    # Act
    result = client.get_stock("RL171482")

    # Assert
    assert result.found is True
    assert result.unavailable is False
    assert result.retries_used == 1
    assert result.total_stock == 258
    assert len(sleeps) == 1  # backoff slept exactly once, before the retry


def test_get_stock_retries_exhausted_marks_unavailable():
    # Arrange: every call returns 503.
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "service_unavailable"})

    sleeps = []
    client = StockClient(
        base_url="http://test",
        max_retries=2,
        backoff_base_seconds=0.01,
        transport=httpx.MockTransport(handler),
        sleep=sleeps.append,
    )

    # Act
    result = client.get_stock("RL171482")

    # Assert: marked unavailable rather than blocked or guessed; never raises.
    assert result.unavailable is True
    assert result.found is False
    assert result.error == "stock_unavailable"
    assert result.retries_used == 2
    assert len(sleeps) == 2
