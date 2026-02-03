"""
HTTP 客户端：模拟浏览器请求、Session 复用、SSL/连接错误重试。
解耦设计，后续可替换为 Playwright/Selenium 实现更复杂交互（点击、滚动等）。
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Optional, Union

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


# 完整浏览器请求头，降低被识别为脚本的概率（服务器部署时更安全）
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "DNT": "1",
}

# PDF 下载用请求头（Accept 不同，Referer 指向 Nature 以降低拦截概率）
PDF_HEADERS = {
    **BROWSER_HEADERS,
    "Accept": "application/pdf,*/*",
    "Referer": "https://www.nature.com/",
}


def _create_session(
    max_retries: int = 5,
    backoff_factor: float = 2.0,
    timeout: float = 30.0,
) -> requests.Session:
    """
    创建带重试的 Session。
    注意：urllib3 Retry 默认不重试 SSLError，需在应用层做额外重试。
    """
    session = requests.Session()
    session.headers.update(BROWSER_HEADERS)

    retry = Retry(
        total=max_retries,
        backoff_factor=backoff_factor,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["HEAD", "GET", "OPTIONS"],
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=10, pool_maxsize=20)
    session.mount("https://", adapter)
    session.mount("http://", adapter)

    return session


class HttpClient:
    """
    统一 HTTP 客户端：完整请求头、Session 复用、SSL/连接错误应用层重试。
    接口设计便于后续扩展为 Playwright/Selenium。
    """

    def __init__(
        self,
        max_retries: int = 5,
        backoff_factor: float = 2.0,
        timeout: float = 30.0,
        pdf_timeout: float = 90.0,
    ):
        self._session = _create_session(max_retries, backoff_factor, timeout)
        self.timeout = timeout
        self.pdf_timeout = pdf_timeout

    def get(
        self,
        url: str,
        *,
        stream: bool = False,
        timeout: Optional[float] = None,
        headers_override: Optional[dict] = None,
    ) -> requests.Response:
        """
        发起 GET 请求，对 SSLError/ConnectionError 做应用层重试。
        """
        timeout = timeout or (self.pdf_timeout if stream else self.timeout)
        headers = dict(self._session.headers)
        if headers_override:
            headers.update(headers_override)

        last_error: Optional[Exception] = None
        for attempt in range(5):
            try:
                resp = self._session.get(
                    url,
                    headers=headers,
                    timeout=timeout,
                    stream=stream,
                )
                resp.raise_for_status()
                return resp
            except (
                requests.exceptions.SSLError,
                requests.exceptions.ConnectionError,
                requests.exceptions.Timeout,
            ) as e:
                last_error = e
                if attempt < 4:
                    wait = 2 ** (attempt + 1)  # 2, 4, 8, 16 秒
                    time.sleep(wait)
                else:
                    raise

        if last_error:
            raise last_error
        raise RuntimeError("Unexpected retry loop exit")

    def get_text(self, url: str) -> str:
        """获取页面 HTML 文本。"""
        resp = self.get(url)
        resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text

    def download_to_path(self, url: str, path: Union[str, Path]) -> bool:
        """
        流式下载到本地文件。
        返回 True 成功，False 失败。
        """
        try:
            resp = self.get(url, stream=True, headers_override=PDF_HEADERS)
            with Path(path).open("wb") as f:
                for chunk in resp.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            return True
        except Exception:
            return False


# 默认单例，避免重复创建 Session
_default_client: Optional[HttpClient] = None


def get_default_client() -> HttpClient:
    global _default_client
    if _default_client is None:
        _default_client = HttpClient()
    return _default_client
