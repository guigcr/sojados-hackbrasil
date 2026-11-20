import argparse
import json
import logging
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import func, select, text

from .config import Settings
from .db import Document, engine, transaction
from .logging import configure_logging


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sojarag")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    sub.add_parser("doctor")
    sub.add_parser("collect")
    sub.add_parser("index")
    sub.add_parser("stats")
    legacy = sub.add_parser("import-legacy")
    legacy.add_argument("source", type=Path)
    search = sub.add_parser("search")
    search.add_argument("query")
    search.add_argument("--as-of", required=True, help="ISO timestamp with timezone")
    search.add_argument("-k", type=int, default=5)
    signals = sub.add_parser("signals")
    signals.add_argument("--start", type=date.fromisoformat, default=date.today())
    signals.add_argument("--end", type=date.fromisoformat)
    signals.add_argument("--force", action="store_true")
    signals.add_argument(
        "--identified", action="store_true", help="Prospective extraction without name masking"
    )
    model = sub.add_parser("model")
    model.add_argument("--prices", required=True, type=Path)
    model.add_argument("--features", nargs="+", required=True)
    model.add_argument("--output", type=Path, default=Path("evaluation.json"))
    model.add_argument("--min-train", type=int, default=120)
    model.add_argument("--news-run")
    ingest_parser = sub.add_parser("ingest")
    ingest_parser.add_argument(
        "--catalog", type=Path, default=Path(__file__).resolve().parent.parent / "sources.yaml"
    )
    ingest_parser.add_argument("--source", required=True)
    ingest_parser.add_argument("--start", type=date.fromisoformat, required=True)
    ingest_parser.add_argument("--end", type=date.fromisoformat, required=True)
    reparse = sub.add_parser("reprocess")
    reparse.add_argument("doc_id")
    quality = sub.add_parser("quality")
    quality.add_argument("--start", type=date.fromisoformat, required=True)
    quality.add_argument("--end", type=date.fromisoformat, required=True)
    quality.add_argument("--output", type=Path, default=Path("data/quality.json"))
    args = parser.parse_args(argv)
    configure_logging()
    try:
        settings = Settings()
        result: object
        if args.cmd == "migrate":
            from .migrate import upgrade

            upgrade(settings)
            result = {"migration": "head"}
        elif args.cmd == "ingest":
            from .ingest import ingest, load_source

            result = ingest(load_source(args.catalog, args.source), args.start, args.end, settings)
        elif args.cmd == "reprocess":
            from .ingest import reprocess

            result = reprocess(args.doc_id, settings)
        elif args.cmd == "quality":
            from .quality import quality_report

            result = quality_report(settings, args.start, args.end, args.output)
        elif args.cmd == "collect":
            from .collect import collect

            result = collect(settings)
        elif args.cmd == "index":
            from .index import index_new

            result = {"chunks": index_new(settings=settings)}
        elif args.cmd == "search":
            from .retrieve import retrieve

            result = retrieve(
                args.query, datetime.fromisoformat(args.as_of), args.k, settings=settings
            )
        elif args.cmd == "signals":
            from .signals import run as run_signals

            if args.identified and args.start < datetime.now(UTC).date():
                raise ValueError("Historical signal extraction requires anonymous mode")
            result = run_signals(
                args.start,
                args.end or args.start,
                args.force,
                settings=settings,
                anonymous=not args.identified,
            )
        elif args.cmd == "model":
            from .model import run as run_model

            result = run_model(
                args.prices, args.features, args.output, args.min_train, args.news_run, settings
            )
        else:
            db = engine(settings)
            try:
                if args.cmd == "import-legacy":
                    from .migrate import import_legacy

                    result = import_legacy(args.source, db, settings)
                else:
                    with transaction(db) as session:
                        if args.cmd == "doctor":
                            from .migrate import schema_head

                            revision = session.execute(
                                text("SELECT version_num FROM alembic_version")
                            ).scalar_one()
                            if revision != schema_head():
                                raise ValueError("Database schema is outdated; run sojarag migrate")
                            result = {
                                "database": db.dialect.name,
                                "schema": "ready",
                                "revision": revision,
                            }
                        else:
                            result = {
                                "documents": session.scalar(
                                    select(func.count()).select_from(Document)
                                )
                            }
            finally:
                db.dispose()
        print(json.dumps(result, default=str, ensure_ascii=False))
        if (
            args.cmd == "ingest"
            and isinstance(result, dict)
            and (result.get("errors") or result.get("limit_reached") or result.get("truncated"))
        ):
            return 2
        return 0
    except Exception as exc:
        # Never print raw provider/database exception strings, which may contain credentials.
        logging.getLogger(__name__).error(
            "command_failed", extra={"error_type": type(exc).__name__}
        )
        print(
            json.dumps(
                {
                    "error": type(exc).__name__,
                    "command": args.cmd,
                    "detail": str(exc)
                    if type(exc) is ValueError
                    else "See structured logs; check configuration and dependencies.",
                }
            )
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
