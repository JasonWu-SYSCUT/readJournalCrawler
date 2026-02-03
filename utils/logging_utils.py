"""执行日志：同时输出到控制台和带时间戳的日志文件，并记录执行时间。"""
from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path


def setup_run_logger(log_dir: Path) -> tuple[logging.Logger, Path]:
    """
    为单次执行创建 logger，输出到控制台和日志文件。
    - log_dir: 日志目录，如 Path("logs")
    - 返回: (logger, 本次日志文件路径)
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_path = log_dir / f"crawl_{stamp}.log"

    logger = logging.getLogger(f"crawl_{stamp}")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S")

    fh = logging.FileHandler(log_path, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)

    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)

    logger.addHandler(fh)
    logger.addHandler(ch)

    return logger, log_path
