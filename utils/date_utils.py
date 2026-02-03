from __future__ import annotations

from datetime import datetime, timedelta, date
from typing import Optional


def parse_nature_date(text: str, fallback: Optional[date] = None) -> Optional[date]:
    """
    解析 Nature 系列页面上的日期文本，例如：
    - '21 January 2026'
    - '21 Jan 2026'
    如果解析失败，返回 fallback。
    """
    text = (text or "").strip()
    if not text:
        return fallback

    # 常见的两种格式
    for fmt in ("%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue

    return fallback


def is_within_last_n_days(d: date, n: int) -> bool:
    """判断日期 d 是否在 [今天 - n 天, 今天] 区间内。"""
    today = date.today()
    return today - timedelta(days=n) <= d <= today


def today_date() -> date:
    return date.today()

