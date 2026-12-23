from __future__ import annotations

import argparse
import asyncio
import logging
from pathlib import Path

from backend.config import get_settings
from backend.db import CacheDB
from backend.ingest import load_file
from backend.pipeline import run_pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


async def _fetch(args: argparse.Namespace) -> None:
    settings = get_settings()
    cache = CacheDB(settings.db_path)
    await cache.connect()

    if args.refresh:
        logger.info("Clearing cache for tenant '%s'", args.tenant)
        await cache.clear(args.tenant)

    ingest_result = load_file(Path(args.input), args.sheet)

    if ingest_result.warnings:
        for w in ingest_result.warnings:
            logger.warning("Row %d [%s]: %s", w.row, w.field, w.message)

    if ingest_result.is_empty:
        logger.error("No valid entities to process. Check warnings above.")
        await cache.close()
        return

    logger.info(
        "Loaded %d entities from %s (skipped=%d, duplicates=%d, country_normalized=%d)",
        len(ingest_result.entities), args.input,
        ingest_result.skipped_rows, ingest_result.duplicate_count,
        ingest_result.country_normalized_count,
    )

    def progress(step: str, current: int, total: int) -> None:
        logger.info("  [%s] %d/%d", step, current, total)

    result = await run_pipeline(
        ingest_result.entities, settings, cache,
        tenant_id=args.tenant,
        on_progress=progress,
    )

    logger.info(
        "Pipeline complete: %d resolved, %d failed",
        result.resolved_count, result.failed_count,
    )
    await cache.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Compliance Screening Agent CLI")
    sub = parser.add_subparsers(dest="command")

    fetch_p = sub.add_parser("fetch", help="Run Phase 1 batch pipeline")
    fetch_p.add_argument("--input", required=True, type=str, help="Path to CSV or XLSX")
    fetch_p.add_argument("--sheet", default="list_1", help="XLSX sheet name")
    fetch_p.add_argument("--tenant", default="default", help="Tenant ID")
    fetch_p.add_argument("--refresh", action="store_true", help="Clear cache first")

    args = parser.parse_args()
    if args.command == "fetch":
        asyncio.run(_fetch(args))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
