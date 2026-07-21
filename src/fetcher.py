"""opencode-go-monitor — HTTP 抓取模块"""

from __future__ import annotations

import httpx

from src.auth import Auth
from src.consts import BASE_URL, HEADERS


class Fetcher:
    """HTTP 抓取器，处理 OpenCode Go 页面的请求和响应。"""

    def __init__(self, auth: Auth):
        self.auth = auth
        # Set cookies on the client instance (avoids per-request deprecation warning)
        self.client = httpx.AsyncClient(
            headers=HEADERS,
            cookies={
                "auth": self.auth.cookie,
                "oc_locale": "zh",
            },
            follow_redirects=True,
            timeout=30.0,
        )

    async def fetch_page(self, path: str) -> str | None:
        """获取页面 HTML。path 如 '/go', '/usage'。

        cookie 通过 client 实例级设置传递。
        失败时返回 None（超时/403/重定向到登录页）
        """
        url = f"{BASE_URL}{path}"
        try:
            resp = await self.client.get(url)

            # Check for HTTP-level failures
            if resp.status_code in (403, 404, 500):
                return None

            # Check if the final URL indicates a redirect to login page
            if "login" in str(resp.url).lower():
                return None

            return resp.text

        except httpx.TimeoutException:
            return None
        except httpx.HTTPError:
            return None

    async def fetch_usage_records(self) -> list[dict] | None:
        """获取 /usage 页面并调用 parser 提取记录。返回 list[dict] 或 None。"""
        html = await self.fetch_page("/usage")
        if html is None:
            return None
        from src.parser import extract_records_from_script

        records = extract_records_from_script(html)
        return records if records else None

    async def fetch_costs_rpc(self, year: int, month: int) -> dict | None:
        """通过 SolidStart _server RPC 获取月度费用。

        POST /_server，X-Server-Id 头固定。
        返回 {usage: [...], keys: [...]} 或 None
        """
        url = f"{BASE_URL}/_server"
        headers = {
            "Content-Type": "application/json",
            "X-Server-Id": "costs",
        }
        payload = {
            "action": "getCosts",
            "year": year,
            "month": month,
        }

        try:
            resp = await self.client.post(url, json=payload, headers=headers)
            if resp.status_code != 200:
                return None
            return resp.json()
        except httpx.TimeoutException:
            return None
        except httpx.HTTPError:
            return None

    async def close(self) -> None:
        """关闭底层 HTTP 客户端。"""
        await self.client.aclose()
