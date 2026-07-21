"""Tests for fetcher module — HTTP fetching with pytest-httpx mocks."""

from __future__ import annotations

import json

import httpx
import pytest

from src.auth import Auth
from src.consts import BASE_URL
from src.fetcher import Fetcher


@pytest.fixture
def auth() -> Auth:
    return Auth(workspace_id="ws_test", cookie="test_cookie_value")


@pytest.fixture
async def fetcher(auth: Auth) -> Fetcher:
    f = Fetcher(auth)
    yield f
    await f.close()


# ── fetch_page ─────────────────────────────────────────────────────


class TestFetchPage:
    async def test_fetch_page_success(self, fetcher: Fetcher, httpx_mock):
        """fetch_page returns HTML on 200."""
        httpx_mock.add_response(
            url=f"{BASE_URL}/usage",
            status_code=200,
            text="<html><body>Usage page</body></html>",
        )
        result = await fetcher.fetch_page("/usage")
        assert result is not None
        assert "Usage page" in result

    async def test_fetch_page_403_returns_none(self, fetcher: Fetcher, httpx_mock):
        """403 status code returns None."""
        httpx_mock.add_response(
            url=f"{BASE_URL}/go",
            status_code=403,
            text="Forbidden",
        )
        result = await fetcher.fetch_page("/go")
        assert result is None

    async def test_fetch_page_404_returns_none(self, fetcher: Fetcher, httpx_mock):
        """404 status code returns None."""
        httpx_mock.add_response(
            url=f"{BASE_URL}/nonexistent",
            status_code=404,
            text="Not Found",
        )
        result = await fetcher.fetch_page("/nonexistent")
        assert result is None

    async def test_fetch_page_500_returns_none(self, fetcher: Fetcher, httpx_mock):
        """500 status code returns None."""
        httpx_mock.add_response(
            url=f"{BASE_URL}/usage",
            status_code=500,
            text="Server Error",
        )
        result = await fetcher.fetch_page("/usage")
        assert result is None

    async def test_fetch_page_redirect_to_login_returns_none(
        self, fetcher: Fetcher, httpx_mock
    ):
        """Redirect (302) to login page returns None.

        With follow_redirects=True on the client, the 302 is followed
        automatically. We detect the login by checking the final URL.
        """
        # Mock the redirect from /usage -> /login
        httpx_mock.add_response(
            url=f"{BASE_URL}/usage",
            status_code=302,
            headers={"Location": "https://opencode.ai/login"},
        )
        # Mock the login page (redirect target)
        httpx_mock.add_response(
            url=f"{BASE_URL}/login",
            status_code=200,
            text="<html>Login Page</html>",
        )
        result = await fetcher.fetch_page("/usage")
        # The final URL contains 'login' so it should return None
        assert result is None

    async def test_fetch_page_login_url_returns_none(
        self, fetcher: Fetcher, httpx_mock
    ):
        """If the final URL contains 'login', return None even on 200."""
        httpx_mock.add_response(
            url=f"{BASE_URL}/login",
            status_code=200,
            text="<html>Sign In</html>",
        )
        result = await fetcher.fetch_page("/login")
        assert result is None

    async def test_fetch_page_timeout_returns_none(
        self, fetcher: Fetcher, httpx_mock
    ):
        """Timeout exception returns None."""
        httpx_mock.add_exception(
            httpx.TimeoutException("Request timed out"),
            url=f"{BASE_URL}/usage",
        )
        result = await fetcher.fetch_page("/usage")
        assert result is None

    async def test_fetch_page_httpx_error_returns_none(
        self, fetcher: Fetcher, httpx_mock
    ):
        """Generic HTTP error returns None."""
        httpx_mock.add_exception(
            httpx.ConnectError("Connection refused"),
            url=f"{BASE_URL}/usage",
        )
        result = await fetcher.fetch_page("/usage")
        assert result is None

    async def test_sends_correct_cookies(self, fetcher: Fetcher, httpx_mock):
        """Verify that the correct cookies are sent (set on client instance)."""
        httpx_mock.add_response(
            url=f"{BASE_URL}/usage",
            status_code=200,
            text="<html>OK</html>",
        )
        await fetcher.fetch_page("/usage")
        request = httpx_mock.get_request()
        assert request is not None
        # Check cookies in the request
        cookie_header = request.headers.get("cookie", "")
        assert "auth=test_cookie_value" in cookie_header
        assert "oc_locale=zh" in cookie_header


# ── fetch_usage_records ────────────────────────────────────────────


class TestFetchUsageRecords:
    async def test_fetch_usage_records_mocked(
        self, fetcher: Fetcher, httpx_mock, sample_usage_html: str
    ):
        """Mock a /usage page and verify records are extracted."""
        if not sample_usage_html:
            pytest.skip("fixture file not found")
        httpx_mock.add_response(
            url=f"{BASE_URL}/usage",
            status_code=200,
            text=sample_usage_html,
        )
        records = await fetcher.fetch_usage_records()
        assert records is not None
        assert len(records) >= 2
        assert records[0]["inputTokens"] == 169
        assert records[1]["inputTokens"] == 250

    async def test_fetch_usage_records_none_on_failure(
        self, fetcher: Fetcher, httpx_mock
    ):
        """When fetch_page fails, fetch_usage_records returns None."""
        httpx_mock.add_response(
            url=f"{BASE_URL}/usage",
            status_code=403,
            text="Forbidden",
        )
        result = await fetcher.fetch_usage_records()
        assert result is None

    async def test_fetch_usage_records_empty_page(
        self, fetcher: Fetcher, httpx_mock
    ):
        """Page with no records returns None."""
        httpx_mock.add_response(
            url=f"{BASE_URL}/usage",
            status_code=200,
            text="<html><body>No data</body></html>",
        )
        result = await fetcher.fetch_usage_records()
        assert result is None


# ── fetch_costs_rpc ────────────────────────────────────────────────


class TestFetchCostsRpc:
    async def test_successful_rpc(self, fetcher: Fetcher, httpx_mock):
        """Successful RPC response returns parsed JSON."""
        rpc_response = {
            "usage": [
                {"model": "deepseek-v4-flash", "cost": 12345, "tokens": 5000}
            ],
            "keys": ["model", "cost", "tokens"],
        }
        httpx_mock.add_response(
            url=f"{BASE_URL}/_server",
            status_code=200,
            json=rpc_response,
        )
        result = await fetcher.fetch_costs_rpc(2026, 6)
        assert result is not None
        assert len(result["usage"]) == 1
        assert result["usage"][0]["model"] == "deepseek-v4-flash"

    async def test_rpc_sends_correct_headers(self, fetcher: Fetcher, httpx_mock):
        """Verify RPC sends X-Server-Id and correct body."""
        httpx_mock.add_response(
            url=f"{BASE_URL}/_server",
            status_code=200,
            json={"usage": [], "keys": []},
        )
        await fetcher.fetch_costs_rpc(2026, 7)
        request = httpx_mock.get_request()
        assert request is not None
        assert request.method == "POST"
        assert request.headers.get("x-server-id") == "costs"
        assert request.headers.get("content-type") == "application/json"
        body = json.loads(request.content)
        assert body["year"] == 2026
        assert body["month"] == 7
        assert body["action"] == "getCosts"

    async def test_rpc_non_200_returns_none(self, fetcher: Fetcher, httpx_mock):
        """Non-200 RPC response returns None."""
        httpx_mock.add_response(
            url=f"{BASE_URL}/_server",
            status_code=500,
            text="Internal Server Error",
        )
        result = await fetcher.fetch_costs_rpc(2026, 6)
        assert result is None

    async def test_rpc_timeout_returns_none(self, fetcher: Fetcher, httpx_mock):
        """Timeout returns None."""
        httpx_mock.add_exception(
            httpx.TimeoutException("RPC timed out"),
            url=f"{BASE_URL}/_server",
        )
        result = await fetcher.fetch_costs_rpc(2026, 6)
        assert result is None
