"""HTTP 客户端模块：模拟浏览器、Session、SSL 重试。可扩展为 Playwright/Selenium。"""
from http_client.client import HttpClient, get_default_client

__all__ = ["HttpClient", "get_default_client"]
