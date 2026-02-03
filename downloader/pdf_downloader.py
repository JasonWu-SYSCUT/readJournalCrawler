from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Optional

from http_client import get_default_client


def sanitize_filename(name: str) -> str:
    """
    将 DOI 等字符串转为适合文件名的形式：
    - 替换 / 和 : 等为 _
    - 去掉多余空白
    """
    name = name.strip()
    name = re.sub(r"[\\/:\*\?\"<>\|]", "_", name)
    return name


def download_pdf(pdf_url: str, doi: str, base_dir: Path, delay_before: float = 4.0) -> Optional[Path]:
    """
    下载 PDF 文件。
    - pdf_url: 目标 PDF 的 URL
    - doi: 用于构造文件名
    - base_dir: PDF 存放的根目录，例如 Path("pdfs")
    - delay_before: 发起下载前的等待秒数（学术 PDF 较大，默认 4 秒）

    返回保存路径；如果下载失败，返回 None。
    """
    base_dir.mkdir(parents=True, exist_ok=True)

    filename = sanitize_filename(doi) + ".pdf"
    out_path = base_dir / filename

    # 已存在则直接返回，避免重复下载
    if out_path.exists():
        return out_path

    time.sleep(delay_before)

    ok = get_default_client().download_to_path(pdf_url, out_path)
    return out_path if ok else None

