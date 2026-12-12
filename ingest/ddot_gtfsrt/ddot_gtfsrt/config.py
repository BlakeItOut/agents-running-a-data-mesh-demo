"""Runtime configuration for the DDOT GTFS-RT poller."""

from __future__ import annotations

import argparse
import os
from dataclasses import dataclass, field
from typing import Sequence

from .topics import DEFAULT_FEED_URLS, FEED_ALERTS, FEED_TRIPS, FEED_VEHICLES


@dataclass(frozen=True)
class PollerConfig:
    """Configurable poller settings (env + CLI)."""

    interval_seconds: float = 30.0
    feeds: tuple[str, ...] = (FEED_VEHICLES, FEED_TRIPS, FEED_ALERTS)
    feed_urls: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_FEED_URLS))
    sink: str = "stdout"  # stdout | file | kafka
    output_dir: str = "out"
    http_timeout_seconds: float = 15.0
    max_retries: int = 5
    backoff_base_seconds: float = 1.0
    backoff_max_seconds: float = 60.0
    kafka_bootstrap: str | None = None
    kafka_api_key: str | None = None
    kafka_api_secret: str | None = None
    kafka_client_id: str = "ddot-gtfsrt-poller"
    kafka_acks: str = "all"
    # When True, Kafka sink also publishes provisional trip-updates topic
    kafka_include_trip_updates: bool = False
    once: bool = False
    user_agent: str = "ddot-gtfsrt-poller/0.1 (+streamhouse-builders-day)"

    def url_for(self, feed: str) -> str:
        try:
            return self.feed_urls[feed]
        except KeyError as exc:
            raise KeyError(f"No URL configured for feed {feed!r}") from exc


def _parse_feeds(raw: str | None) -> tuple[str, ...]:
    if not raw:
        return (FEED_VEHICLES, FEED_TRIPS, FEED_ALERTS)
    feeds = tuple(part.strip() for part in raw.split(",") if part.strip())
    unknown = [f for f in feeds if f not in DEFAULT_FEED_URLS]
    if unknown:
        raise argparse.ArgumentTypeError(
            f"Unknown feed(s): {', '.join(unknown)}. "
            f"Choose from: {', '.join(DEFAULT_FEED_URLS)}"
        )
    return feeds


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ddot-gtfsrt",
        description=(
            "Poll DDOT GTFS-Realtime protobuf feeds, decode entities, and emit "
            "normalized JSON records for Detroit transit Kafka topics."
        ),
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=float(os.environ.get("DDOT_POLL_INTERVAL", "30")),
        help="Poll interval in seconds (default: 30, env DDOT_POLL_INTERVAL)",
    )
    parser.add_argument(
        "--feeds",
        type=_parse_feeds,
        default=_parse_feeds(os.environ.get("DDOT_FEEDS")),
        help="Comma-separated feeds: vehicles,trips,alerts (default: all)",
    )
    parser.add_argument(
        "--sink",
        choices=("stdout", "file", "kafka"),
        default=os.environ.get("DDOT_SINK", "stdout"),
        help="Output sink (default: stdout, env DDOT_SINK)",
    )
    parser.add_argument(
        "--output-dir",
        default=os.environ.get("DDOT_OUTPUT_DIR", "out"),
        help="Directory for --sink file (default: out, env DDOT_OUTPUT_DIR)",
    )
    parser.add_argument(
        "--http-timeout",
        type=float,
        default=float(os.environ.get("DDOT_HTTP_TIMEOUT", "15")),
        help="HTTP timeout seconds (default: 15)",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=int(os.environ.get("DDOT_MAX_RETRIES", "5")),
        help="Max HTTP retries per poll with exponential backoff (default: 5)",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Poll each feed once and exit (useful for smoke tests)",
    )
    parser.add_argument(
        "--kafka-bootstrap",
        default=os.environ.get("KAFKA_BOOTSTRAP_SERVERS")
        or os.environ.get("BOOTSTRAP_SERVERS"),
        help="Kafka bootstrap servers (env KAFKA_BOOTSTRAP_SERVERS)",
    )
    parser.add_argument(
        "--kafka-api-key",
        default=os.environ.get("KAFKA_API_KEY"),
        help="Confluent Cloud Kafka API key (env KAFKA_API_KEY)",
    )
    parser.add_argument(
        "--kafka-api-secret",
        default=os.environ.get("KAFKA_API_SECRET"),
        help="Confluent Cloud Kafka API secret (env KAFKA_API_SECRET)",
    )
    parser.add_argument(
        "--kafka-include-trip-updates",
        action="store_true",
        default=os.environ.get("DDOT_KAFKA_INCLUDE_TRIP_UPDATES", "").lower()
        in {"1", "true", "yes"},
        help=(
            "Also publish trip updates to provisional topic "
            "detroit.transit.raw.trip_updates (not in terraform yet)"
        ),
    )
    return parser


def config_from_args(argv: Sequence[str] | None = None) -> PollerConfig:
    args = build_arg_parser().parse_args(argv)
    return PollerConfig(
        interval_seconds=args.interval,
        feeds=tuple(args.feeds),
        sink=args.sink,
        output_dir=args.output_dir,
        http_timeout_seconds=args.http_timeout,
        max_retries=args.max_retries,
        kafka_bootstrap=args.kafka_bootstrap,
        kafka_api_key=args.kafka_api_key,
        kafka_api_secret=args.kafka_api_secret,
        kafka_include_trip_updates=args.kafka_include_trip_updates,
        once=args.once,
    )
