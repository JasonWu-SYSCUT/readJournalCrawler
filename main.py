from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
from typing import List

import pandas as pd

from crawler.nature_crawler import crawl_nature_journal
from downloader.pdf_downloader import download_pdf
from storage.csv_store import (
    load_existing_dois,
    load_failed_articles,
    append_articles,
    update_downloaded_status_batch,
)
from storage.models import Article
from utils.logging_utils import setup_run_logger


ROOT_DIR = Path(__file__).resolve().parent
TARGET_JOURNAL_CSV = ROOT_DIR / "TargetJournal" / "journal_to_crawl.csv"
ARTICLES_RECORD_CSV = ROOT_DIR / "data" / "articles_record.csv"
PDF_DIR = ROOT_DIR / "pdfs"
LOG_DIR = ROOT_DIR / "logs"

MAX_RETRIES = 3
DOWNLOAD_DELAY_MAIN = 4  # 主程序首次下载前等待（秒）
RETRY_DELAYS = [8, 10, 15]  # 第 1/2/3 轮重试前等待（秒）


def crawl_nature_from_config(
    days_window: int,
    logger,
) -> List[Article]:
    """
    从 TargetJournal/journal_to_crawl.csv 读取配置，针对 Nature 系列期刊进行爬取。
    返回本轮所有新抓取的文章（含下载成功与失败）。
    """
    if not TARGET_JOURNAL_CSV.exists():
        raise FileNotFoundError(f"配置文件不存在: {TARGET_JOURNAL_CSV}")

    df = pd.read_csv(TARGET_JOURNAL_CSV, encoding="utf-8")

    required_cols = ["Journal name", "web_link", "article_type"]
    for col in required_cols:
        if col not in df.columns:
            raise ValueError(f"配置文件缺少必要列: {col}")

    existing_dois = load_existing_dois(ARTICLES_RECORD_CSV, only_downloaded=True)

    all_new_articles: List[Article] = []
    for _, row in df.iterrows():
        journal_name = str(row["Journal name"])
        web_link = str(row["web_link"])
        article_type_field = str(row["article_type"]) if not pd.isna(row["article_type"]) else ""

        if not isinstance(web_link, str) or not web_link.startswith("http"):
            continue

        logger.info(f"开始爬取期刊: {journal_name} | {web_link}")
        try:
            new_articles = crawl_nature_journal(
                journal_name=journal_name,
                web_link=web_link,
                allowed_types_field=article_type_field,
                existing_dois=existing_dois,
                days_window=days_window,
            )
        except Exception as e:
            logger.warning(f"爬取 {journal_name} 失败: {e}")
            continue

        if not new_articles:
            logger.info(f"  无新文章（满足类型且在最近 {days_window} 天内）。")
            continue

        logger.info(f"  发现新文章 {len(new_articles)} 篇，开始下载 PDF...")
        for art in new_articles:
            pdf_path = download_pdf(art.pdf_url, art.doi, PDF_DIR, delay_before=DOWNLOAD_DELAY_MAIN)
            if pdf_path is not None:
                art.downloaded = True
                logger.info(f"    已下载: {art.title} -> {pdf_path.name}")
            else:
                logger.warning(f"    下载失败: {art.title} ({art.pdf_url})")

            if art.downloaded:
                existing_dois.add(art.doi)

        append_articles(ARTICLES_RECORD_CSV, new_articles)
        all_new_articles.extend(new_articles)

    logger.info(f"本次共记录新文章 {len(all_new_articles)} 篇。")
    return all_new_articles


def retry_failed_downloads(
    failed_articles: List[Article],
    logger,
) -> None:
    """对下载失败的文章自动重试，最多 3 轮，每轮前递增等待时长。"""
    if not failed_articles:
        return

    still_failed = list(failed_articles)
    for round_num in range(MAX_RETRIES):
        delay = RETRY_DELAYS[round_num]
        logger.info(f"第 {round_num + 1}/{MAX_RETRIES} 轮重试，共 {len(still_failed)} 篇，每次下载前等待 {delay}s...")

        succeeded_dois: List[str] = []
        for art in still_failed:
            pdf_path = download_pdf(art.pdf_url, art.doi, PDF_DIR, delay_before=delay)
            if pdf_path is not None:
                art.downloaded = True
                succeeded_dois.append(art.doi)
                logger.info(f"    重试成功: {art.title}")

        if succeeded_dois:
            update_downloaded_status_batch(ARTICLES_RECORD_CSV, succeeded_dois, True)

        still_failed = [a for a in still_failed if not a.downloaded]
        if not still_failed:
            logger.info("所有失败文章已重试成功。")
            return

        logger.warning(f"第 {round_num + 1} 轮重试后仍有 {len(still_failed)} 篇失败。")

    if still_failed:
        logger.error(f"重试 {MAX_RETRIES} 轮后仍有 {len(still_failed)} 篇无法下载:")
        for art in still_failed:
            logger.error(f"  - {art.doi} | {art.title} | {art.pdf_url}")


def main() -> None:
    parser = argparse.ArgumentParser(description="CNS 生物医学期刊 PDF 定期爬取脚本")
    parser.add_argument(
        "--days",
        type=int,
        default=3,
        help="抓取最近 N 天内发表的论文（默认 3 天）",
    )
    parser.add_argument(
        "--mode",
        type=str,
        default="nature",
        choices=["nature", "retry_failed"],
        help="nature: 爬取新文章；retry_failed: 仅重试 articles_record.csv 中 downloaded=0 的条目",
    )
    args = parser.parse_args()

    logger, log_path = setup_run_logger(LOG_DIR)
    start_time = datetime.now()
    logger.info(f"========== 执行开始 {start_time.strftime('%Y-%m-%d %H:%M:%S')} ==========")
    logger.info(f"日志文件: {log_path}")

    try:
        if args.mode == "nature":
            all_new = crawl_nature_from_config(days_window=args.days, logger=logger)
            failed = [a for a in all_new if not a.downloaded]
            if failed:
                logger.info(f"首轮下载完成，{len(failed)} 篇失败，开始自动重试（最多 {MAX_RETRIES} 次）...")
                retry_failed_downloads(failed, logger)
        elif args.mode == "retry_failed":
            failed = load_failed_articles(ARTICLES_RECORD_CSV)
            if not failed:
                logger.info("articles_record.csv 中无 downloaded=0 的条目，无需重试。")
            else:
                logger.info(f"从 CSV 加载 {len(failed)} 篇未下载文章，开始重试（最多 {MAX_RETRIES} 轮）...")
                retry_failed_downloads(failed, logger)
        else:
            raise ValueError(f"不支持的模式: {args.mode}")
    except Exception as e:
        logger.exception(f"执行异常: {e}")
        raise
    finally:
        end_time = datetime.now()
        elapsed = (end_time - start_time).total_seconds()
        logger.info(f"========== 执行结束 {end_time.strftime('%Y-%m-%d %H:%M:%S')} ==========")
        logger.info(f"总耗时: {elapsed:.1f} 秒")


if __name__ == "__main__":
    main()
