from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass
class Article:
    doi: str
    journal_name: str
    title: str
    article_type: str
    pub_date: date
    article_url: str
    pdf_url: str
    downloaded: bool = False
    created_at: datetime = field(default_factory=datetime.utcnow)

