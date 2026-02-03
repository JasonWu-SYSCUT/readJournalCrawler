from __future__ import annotations

import random
import time
from dataclasses import dataclass
from datetime import date
from typing import List, Set

from bs4 import BeautifulSoup

from http_client import get_default_client
from storage.models import Article
from utils.date_utils import parse_nature_date, is_within_last_n_days


@dataclass
class RawArticleItem:
    title: str
    article_type: str
    pub_date: date
    article_url: str


def fetch_latest_page(url: str) -> str:
    """
    获取 latest 页面 HTML。使用 http_client 的完整浏览器头、Session、SSL 重试。
    请求前随机暂停 1~3 秒，减缓访问频率。
    """
    time.sleep(random.uniform(1.0, 3.0))
    return get_default_client().get_text(url)


def parse_latest_list(html: str) -> List[RawArticleItem]:
    """
    解析 Nature 系列 latest / research-articles / reviews-and-analysis 页面。
    主要依赖当前常见结构：
    - 每篇文章在 <article class="c-card ..."> 中
    - 标题在 <h3 class="c-card__title"> 里的 <a>
    - 类型在 <span class="c-meta__type"> 中
    - 日期在 <time> 标签中
    """
    soup = BeautifulSoup(html, "html.parser")
    items: List[RawArticleItem] = []

    for art in soup.find_all("article"):
        # 标题 & 链接
        title_tag = art.find(["h3", "h2"], class_="c-card__title")
        if not title_tag:
            # 有些页面可能使用不同 class，再宽松一点
            title_tag = art.find(["h3", "h2"])
        if not title_tag:
            continue

        link_tag = title_tag.find("a", href=True)
        if not link_tag:
            continue

        title = link_tag.get_text(strip=True)
        article_url = link_tag["href"]
        if article_url.startswith("/"):
            article_url = "https://www.nature.com" + article_url

        # 文章类型
        type_tag = art.find(class_="c-meta__type")
        article_type = type_tag.get_text(strip=True) if type_tag else ""

        # 日期
        time_tag = art.find("time")
        pub_date: date | None = None
        if time_tag:
            if time_tag.has_attr("datetime"):
                # 例如 2026-01-21
                text = time_tag["datetime"].split("T")[0]
                try:
                    from datetime import datetime as _dt

                    pub_date = _dt.strptime(text, "%Y-%m-%d").date()
                except ValueError:
                    pass
            if pub_date is None:
                pub_date = parse_nature_date(time_tag.get_text(strip=True))

        if not pub_date:
            # 如果没有日期，直接跳过，避免影响“最近 3 天”的筛选
            continue

        items.append(
            RawArticleItem(
                title=title,
                article_type=article_type,
                pub_date=pub_date,
                article_url=article_url,
            )
        )

    return items


def normalize_allowed_types(article_type_field: str) -> Set[str]:
    """
    journal_to_crawl.csv 中 article_type 可能是:
    - 'Article'
    - 'Article,Letter,Resource'
    转为规范集合，统一大小写和空格。
    """
    parts = [p.strip() for p in (article_type_field or "").split(",") if p.strip()]
    return set(parts)


def build_doi_from_url(article_url: str) -> str:
    """
    对于 Nature 系列：
    https://www.nature.com/articles/xxxxxx -> 10.1038/xxxxxx
    """
    base = "https://www.nature.com/articles"
    if article_url.startswith(base):
        suffix = article_url[len(base) :]
        return "10.1038" + suffix
    # 回退策略：如果不是标准结构，就直接返回原链接（不建议，但保证不崩）
    return article_url


def build_pdf_url_from_article_url(article_url: str) -> str:
    """
    Nature 系列 PDF 规则：在 article_url 后面直接加 '.pdf'。
    """
    return article_url.rstrip("/") + ".pdf"


def crawl_nature_journal(
    journal_name: str,
    web_link: str,
    allowed_types_field: str,
    existing_dois: Set[str],
    days_window: int = 3,
) -> List[Article]:
    """
    针对单个 Nature 期刊配置进行爬取，返回「尚未记录过」的 Article 列表。
    - journal_name: CSV 中的 Journal name
    - web_link: latest / research-articles / reviews-and-analysis 页面链接
    - allowed_types_field: CSV 中的 article_type 字段
    - existing_dois: 已存在的 DOI 集合，用于去重
    """
    html = fetch_latest_page(web_link)
    raw_items = parse_latest_list(html)
    allowed_types = normalize_allowed_types(allowed_types_field)

    results: List[Article] = []
    for item in raw_items:
        # 类型过滤（如果 allowed_types 为空，表示不过滤）
        if allowed_types:
            if item.article_type not in allowed_types:
                continue

        # 日期过滤
        if not is_within_last_n_days(item.pub_date, days_window):
            continue

        doi = build_doi_from_url(item.article_url)
        if doi in existing_dois:
            continue

        pdf_url = build_pdf_url_from_article_url(item.article_url)
        article = Article(
            doi=doi,
            journal_name=journal_name,
            title=item.title,
            article_type=item.article_type,
            pub_date=item.pub_date,
            article_url=item.article_url,
            pdf_url=pdf_url,
        )
        results.append(article)

    return results

