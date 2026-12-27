import argparse
import json
import sys

from datetime import datetime, timezone

from app.database.repositories import WhoopWriteRepository
from app.database.sync_state import SyncStateRepository

from app.sync.backfill import run_backfill
from app.sync.incremental import (
    run_incremental,
    run_reconciliation,
)
from app.sync.sync_service import SyncService
from app.sync.whoop_client import WhoopClient
from app.sync.whoop_endpoints import WhoopEndpoints
from app.database.sync_lock import SyncLease


def parse_timestamp(value: str) -> datetime:
    """Parse a UTC date or timezone-aware ISO timestamp."""

    try:
        result = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

    except ValueError:
        raise argparse.ArgumentTypeError(
            "Expected an ISO date or timestamp."
        ) from None

    if result.tzinfo is None:
        if len(value) == 10:
            result = result.replace(tzinfo=timezone.utc)

        else:
            raise argparse.ArgumentTypeError(
                "Timestamp must include a timezone."
            )

    return result.astimezone(timezone.utc)


def positive_int(value: str) -> int:
    """Validate positive integer command-line options."""

    try:
        number = int(value)

    except ValueError:
        raise argparse.ArgumentTypeError(
            "Expected an integer."
        ) from None

    if number <= 0:
        raise argparse.ArgumentTypeError(
            "Value must be positive."
        )

    return number


def make_parser() -> argparse.ArgumentParser:
    """Construct the synchronization command-line interface."""

    parser = argparse.ArgumentParser(
        description="WHOOP performance data synchronization"
    )

    parser.add_argument(
        "--execute",
        action="store_true",
        help="Explicitly enable live synchronization.",
    )

    commands = parser.add_subparsers(
        dest="command",
        required=True,
    )

    backfill = commands.add_parser(
        "backfill",
        help="Import historical WHOOP records.",
    )

    backfill.add_argument(
        "--start",
        type=parse_timestamp,
        required=True,
    )

    backfill.add_argument(
        "--end",
        type=parse_timestamp,
        required=True,
    )

    backfill.add_argument(
        "--window-days",
        type=positive_int,
        default=30,
    )

    incremental = commands.add_parser(
        "incremental",
        help="Synchronize recent and missed WHOOP records.",
    )

    incremental.add_argument(
        "--lookback-hours",
        type=positive_int,
        default=72,
    )

    incremental.add_argument(
        "--window-days",
        type=positive_int,
        default=30,
    )

    reconciliation = commands.add_parser(
        "reconcile",
        help="Recheck historical records for revisions.",
    )

    reconciliation.add_argument(
        "--lookback-days",
        type=positive_int,
        default=30,
    )

    reconciliation.add_argument(
        "--window-days",
        type=positive_int,
        default=30,
    )

    return parser


def run_job(args: argparse.Namespace) -> dict:
    """Construct the application services and execute a job."""

    with SyncLease(), WhoopClient() as client:
        endpoints = WhoopEndpoints(client)

        service = SyncService(
            endpoints=endpoints,
            repository=WhoopWriteRepository(),
            state=SyncStateRepository(),
        )

        if args.command == "backfill":
            return run_backfill(
                service,
                start=args.start,
                end=args.end,
                window_days=args.window_days,
            )

        if args.command == "incremental":
            return run_incremental(
                service,
                lookback_hours=args.lookback_hours,
                window_days=args.window_days,
            )

        if args.command == "reconcile":
            return run_reconciliation(
                service,
                lookback_days=args.lookback_days,
                window_days=args.window_days,
            )

        raise ValueError("Unsupported synchronization command.")


def main(argv: list[str] | None = None) -> int:
    """Run the requested job and return a process exit code."""

    parser = make_parser()
    args = parser.parse_args(argv)

    if not args.execute:
        parser.error(
            "Live synchronization requires --execute."
        )

    if args.command == "backfill":
        if args.start >= args.end:
            parser.error("Start must be earlier than end.")

    try:
        report = run_job(args)

    except Exception as exc:
        # Avoid exposing credentials or raw API response bodies.
        print(
            json.dumps({
                "ok": False,
                "error": type(exc).__name__,
            }),
            file=sys.stderr,
        )

        return 1

    print(json.dumps(report, indent=2))

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())