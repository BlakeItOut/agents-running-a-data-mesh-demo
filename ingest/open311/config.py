"""Configuration for the Open311 poller (CLI flags + environment variables)."""

from __future__ import annotations

import argparse
import os
from dataclasses import dataclass, field

from .topics import AGENCY_ID, DEFAULT_BASE_URL


DEFAULT_INTERVAL_SECONDS = 60.0
DEFAULT_STATE_PATH = "data/open311/state.json"
DEFAULT_KAFKA_STATE_PATH = "data/open311/kafka-state.json"
DEFAULT_OUTPUT_DIR = "out"
DEFAULT_SINK = "file"
DEFAULT_PAGE_SIZE = 100
DEFAULT_MAX_RETRIES = 5
DEFAULT_TIMEOUT_SECONDS = 30.0


@dataclass(frozen=True)
class Config:
    base_url: str = DEFAULT_BASE_URL
    agency_id: str = AGENCY_ID
    interval_seconds: float = DEFAULT_INTERVAL_SECONDS
    state_path: str = DEFAULT_STATE_PATH
    sink: str = DEFAULT_SINK
    output_dir: str = DEFAULT_OUTPUT_DIR
    page_size: int = DEFAULT_PAGE_SIZE
    max_retries: int = DEFAULT_MAX_RETRIES
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    max_pages: int = 20
    once: bool = False
    status: str | None = None
    verify_kafka: bool = False
    kafka_client_config: dict[str, str] | None = field(default=None, repr=False)


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value


def _kafka_client_config() -> dict[str, str]:
    bootstrap = (
        (_env("KAFKA_BOOTSTRAP_ENDPOINT") or "").strip()
        or (_env("KAFKA_BOOTSTRAP_SERVERS") or "").strip()
        or (_env("BOOTSTRAP_SERVERS") or "").strip()
    )
    if not bootstrap:
        raise ValueError("Kafka sink requires KAFKA_BOOTSTRAP_ENDPOINT or KAFKA_BOOTSTRAP_SERVERS")
    key = (_env("KAFKA_API_KEY") or "").strip()
    secret = (_env("KAFKA_API_SECRET") or "").strip()
    if bool(key) != bool(secret):
        raise ValueError("KAFKA_API_KEY and KAFKA_API_SECRET are required together")

    secured = bool(key)
    protocol = "SASL_SSL" if secured else "PLAINTEXT"
    servers = []
    for server in bootstrap.split(","):
        server = server.strip()
        if "://" in server:
            scheme, server = server.split("://", 1)
            if scheme.upper() != protocol:
                raise ValueError("Kafka bootstrap scheme does not match the Kafka credentials")
        if not server:
            raise ValueError("Kafka bootstrap servers must not be empty")
        host = server.rsplit(":", 1)[0].lower().rstrip(".")
        if not secured and host.endswith(".confluent.cloud"):
            raise ValueError("Confluent Cloud requires KAFKA_API_KEY and KAFKA_API_SECRET")
        servers.append(server)

    config = {"bootstrap.servers": ",".join(servers), "security.protocol": protocol}
    if secured:
        config.update({"sasl.mechanism": "PLAIN", "sasl.username": key, "sasl.password": secret})
    return config


def load_config(argv: list[str] | None = None) -> Config:
    parser = argparse.ArgumentParser(
        prog="python -m ingest.open311",
        description="Poll Improve Detroit / SeeClickFix Open311 and emit normalized records.",
    )
    parser.add_argument(
        "--base-url",
        default=_env("OPEN311_BASE_URL", DEFAULT_BASE_URL),
        help=f"Open311 requests endpoint (default: {DEFAULT_BASE_URL})",
    )
    parser.add_argument(
        "--agency-id",
        default=_env("OPEN311_AGENCY_ID", AGENCY_ID),
        help=f"Agency id stamped on records (default: {AGENCY_ID})",
    )
    parser.add_argument(
        "--interval-seconds",
        type=float,
        default=float(_env("OPEN311_INTERVAL_SECONDS", str(DEFAULT_INTERVAL_SECONDS))),
        help=f"Poll interval in seconds (default: {DEFAULT_INTERVAL_SECONDS})",
    )
    parser.add_argument(
        "--state-path",
        help=f"Checkpoint path (file/stdout default: {DEFAULT_STATE_PATH}; "
        f"Kafka default: {DEFAULT_KAFKA_STATE_PATH})",
    )
    parser.add_argument(
        "--sink",
        choices=("file", "stdout", "kafka"),
        default=_env("OPEN311_SINK", DEFAULT_SINK),
        help=f"Output sink (default: {DEFAULT_SINK})",
    )
    parser.add_argument(
        "--output-dir",
        default=_env("OPEN311_OUTPUT_DIR", DEFAULT_OUTPUT_DIR),
        help=f"Directory for file sink JSONL (default: {DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "--page-size",
        type=int,
        default=int(_env("OPEN311_PAGE_SIZE", str(DEFAULT_PAGE_SIZE))),
        help=f"Open311 page_size (default: {DEFAULT_PAGE_SIZE})",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=int(_env("OPEN311_MAX_RETRIES", str(DEFAULT_MAX_RETRIES))),
        help=f"HTTP retry attempts after the first try (default: {DEFAULT_MAX_RETRIES})",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=float(_env("OPEN311_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS))),
        help=f"HTTP timeout seconds (default: {DEFAULT_TIMEOUT_SECONDS})",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=int(_env("OPEN311_MAX_PAGES", "20")),
        help="Max pages per poll cycle (default: 20)",
    )
    parser.add_argument(
        "--status",
        default=_env("OPEN311_STATUS"),
        help="Optional Open311 status filter (e.g. open, closed)",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single poll cycle and exit",
    )
    parser.add_argument(
        "--verify-kafka",
        action="store_true",
        help="Read back this batch's exact Kafka records (requires --once --sink kafka)",
    )
    args = parser.parse_args(argv)
    if args.sink not in ("file", "stdout", "kafka"):
        parser.error("OPEN311_SINK must be file, stdout, or kafka")
    if args.verify_kafka and (args.sink != "kafka" or not args.once):
        parser.error("--verify-kafka requires --once --sink kafka")
    kafka_config = None
    if args.sink == "kafka":
        try:
            kafka_config = _kafka_client_config()
        except ValueError as exc:
            parser.error(str(exc))
        default_state = _env("OPEN311_KAFKA_STATE_PATH", DEFAULT_KAFKA_STATE_PATH)
    else:
        default_state = _env("OPEN311_STATE_PATH", DEFAULT_STATE_PATH)

    return Config(
        base_url=args.base_url,
        agency_id=args.agency_id,
        interval_seconds=args.interval_seconds,
        state_path=args.state_path or default_state,
        sink=args.sink,
        output_dir=args.output_dir,
        page_size=args.page_size,
        max_retries=args.max_retries,
        timeout_seconds=args.timeout_seconds,
        max_pages=args.max_pages,
        once=args.once,
        status=args.status,
        verify_kafka=args.verify_kafka,
        kafka_client_config=kafka_config,
    )
