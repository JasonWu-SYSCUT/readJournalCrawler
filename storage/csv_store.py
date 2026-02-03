from __future__ import annotations

import csv
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Dict, Any, Set, Collection

from datetime import date, datetime

from storage.models import Article


def _parse_date(s: str) -> date | None:
    """解析 CSV 中的日期字符串（支持 2026-02-02 或 2026-02-02T13:53:22 等）。"""
    s = (s or "").strip()
    if not s:
        return None
    # ISO 格式取前 10 位
    for fmt in ("%Y-%m-%d",):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            continue
    return None


def load_failed_articles(csv_path: Path) -> list[Article]:
    """
    从 CSV 中加载 downloaded=0 的文章，用于 retry_failed 模式。
    按 DOI 去重，保留首次出现的记录。
    """
    if not csv_path.exists():
        return []

    seen_dois: set[str] = set()
    articles: list[Article] = []

    with csv_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            doi = (row.get("doi") or "").strip()
            if not doi:
                continue
            if doi in seen_dois:
                continue
            downloaded = (row.get("downloaded") or "").strip()
            if downloaded in ("1", "true", "True"):
                continue

            seen_dois.add(doi)
            pub_date = _parse_date(row.get("pub_date") or "")
            if not pub_date:
                pub_date = date.today()

            articles.append(
                Article(
                    doi=doi,
                    journal_name=(row.get("journal_name") or "").strip(),
                    title=(row.get("title") or "").strip(),
                    article_type=(row.get("article_type") or "").strip(),
                    pub_date=pub_date,
                    article_url=(row.get("article_url") or "").strip(),
                    pdf_url=(row.get("pdf_url") or "").strip(),
                    downloaded=False,
                )
            )

    return articles


def ensure_parent_dir(path: Path) -> None:
    if not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)


def load_existing_dois(csv_path: Path, only_downloaded: bool = False) -> Set[str]:
    """
    从记录 CSV 中读出已存在的 DOI，用于去重。
    如果文件不存在，返回空集合。
    """
    if not csv_path.exists():
        return set()

    dois: Set[str] = set()
    with csv_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if only_downloaded:
                downloaded_flag = (row.get("downloaded") or "").strip()
                if downloaded_flag not in ("1", "true", "True"):
                    # 只把已经成功下载过的 DOI 视为“已完成”，失败的留给后续重试
                    continue
            doi = (row.get("doi") or "").strip()
            if doi:
                dois.add(doi)
    return dois


def append_articles(csv_path: Path, articles: Iterable[Article]) -> None:
    """将新的 Article 追加写入 CSV，如果文件不存在则写入表头。"""
    articles = list(articles)
    if not articles:
        return

    ensure_parent_dir(csv_path)

    fieldnames = [
        "doi",
        "journal_name",
        "title",
        "article_type",
        "pub_date",
        "article_url",
        "pdf_url",
        "downloaded",
        "created_at",
    ]

    file_exists = csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()

        for a in articles:
            data: Dict[str, Any] = asdict(a)
            # 序列化日期
            if isinstance(a.pub_date, date):
                data["pub_date"] = a.pub_date.isoformat()
            else:
                data["pub_date"] = ""

            data["downloaded"] = "1" if a.downloaded else "0"
            data["created_at"] = a.created_at.isoformat()

            writer.writerow(data)


def update_downloaded_status_batch(csv_path: Path, dois: Collection[str], downloaded: bool) -> None:
    """
    批量更新指定 DOI 的 downloaded 状态（用于重试成功后更新记录）。
    dois: 要更新的 DOI 集合或列表。
    """
    if not csv_path.exists() or not dois:
        return

    dois_set = {d.strip() for d in dois if d and str(d).strip()}

    rows: list[Dict[str, Any]] = []
    fieldnames: list[str] = []
    with csv_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        for row in reader:
            if (row.get("doi") or "").strip() in dois_set:
                row["downloaded"] = "1" if downloaded else "0"
            rows.append(row)

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

