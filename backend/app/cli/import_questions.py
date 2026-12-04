"""Usage: python -m app.cli.import_questions [PATH ...]   (default: ../content)

Validates every file first; nothing is written if any file is invalid.
"""

import argparse
import asyncio
import sys
from pathlib import Path

from pydantic import ValidationError

from app.db import get_engine, get_sessionmaker
from app.services.content_import import (
    ImportReport,
    find_content_files,
    import_content,
    load_content_file,
)


async def run(paths: list[Path]) -> int:
    files = [f for p in paths for f in find_content_files(p)]
    if not files:
        print("No content files found.", file=sys.stderr)
        return 1

    loaded = []
    failed = False
    for f in files:
        try:
            loaded.append((f, load_content_file(f)))
        except (ValidationError, ValueError) as exc:
            failed = True
            print(f"INVALID {f}:\n{exc}", file=sys.stderr)
    if failed:
        return 1

    total = ImportReport()
    async with get_sessionmaker()() as session, session.begin():
        for f, content in loaded:
            report = await import_content(session, content)
            print(
                f"{f}: created={report.created} updated={report.updated} "
                f"unchanged={report.unchanged} protected_differs={len(report.protected_differs)}"
            )
            for external_id in report.protected_differs:
                print(f"  WARNING {external_id}: not draft, file differs from database; skipped")
            total.created += report.created
            total.updated += report.updated
            total.unchanged += report.unchanged
    print(f"Done: created={total.created} updated={total.updated} unchanged={total.unchanged}")
    await get_engine().dispose()
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Import questions from content files as drafts.")
    parser.add_argument("paths", nargs="*", type=Path, default=[Path("../content")])
    args = parser.parse_args()
    sys.exit(asyncio.run(run(args.paths)))


if __name__ == "__main__":
    main()
