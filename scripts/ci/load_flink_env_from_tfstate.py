#!/usr/bin/env python3
"""Load Flink credentials and IDs from a Terraform state file into an env file.

Reads sensitive outputs from terraform.tfstate (the GitHub Actions
``terraform-state`` artifact) after Flink IAM has been applied, and writes
shell ``KEY=value`` lines suitable for ``set -a; source …; set +a``.

Security rules (enforced here):
  - Never print API key/secret values to stdout/stderr.
  - Only emit presence / length diagnostics to stderr.
  - Restrict the output file mode to 0600 when creating it.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path
from typing import Any


REQUIRED_PLAIN = (
    "environment_id",
    "flink_compute_pool_id",
    "flink_rest_endpoint",
    "organization_id",
)
REQUIRED_SENSITIVE = (
    "flink_api_key",
    "flink_api_secret",
)
OPTIONAL_PLAIN = (
    "flink_statements_runner_id",
    "environment_name",
    "kafka_cluster_name",
    "flink_enrich_statement_name",
)


def _require_string(outputs: dict[str, Any], name: str, *, sensitive: bool) -> str:
    if name not in outputs:
        raise SystemExit(f"missing terraform output: {name}")
    entry = outputs[name] or {}
    if sensitive and not entry.get("sensitive", False):
        print(f"warn: output {name} is not marked sensitive in state", file=sys.stderr)
    value = entry.get("value")
    if value is None:
        raise SystemExit(f"terraform output {name} is null (enable_flink_statements?)")
    if not isinstance(value, str) or not value.strip():
        raise SystemExit(f"terraform output {name} missing or empty")
    return value.strip()


def _optional_string(outputs: dict[str, Any], name: str) -> str | None:
    if name not in outputs:
        return None
    value = (outputs[name] or {}).get("value")
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value or None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--state",
        required=True,
        type=Path,
        help="Path to terraform.tfstate (from the terraform-state artifact)",
    )
    parser.add_argument(
        "--out",
        required=True,
        type=Path,
        help="Env file to write (FLINK_*). Never commit this file.",
    )
    args = parser.parse_args(argv)

    state = json.loads(args.state.read_text(encoding="utf-8"))
    outputs = state.get("outputs") or {}
    if not isinstance(outputs, dict) or not outputs:
        raise SystemExit("terraform state has no outputs")

    env_id = _require_string(outputs, "environment_id", sensitive=False)
    pool_id = _require_string(outputs, "flink_compute_pool_id", sensitive=False)
    rest = _require_string(outputs, "flink_rest_endpoint", sensitive=False)
    org_id = _require_string(outputs, "organization_id", sensitive=False)
    api_key = _require_string(outputs, "flink_api_key", sensitive=True)
    api_secret = _require_string(outputs, "flink_api_secret", sensitive=True)

    catalog = _optional_string(outputs, "environment_name") or "detroit-transit-mesh"
    database = _optional_string(outputs, "kafka_cluster_name") or "detroit-transit-cluster"

    lines = [
        f"FLINK_ENV_ID={env_id}",
        f"FLINK_COMPUTE_POOL_ID={pool_id}",
        f"FLINK_REST_ENDPOINT={rest.rstrip('/')}",
        f"FLINK_ORG_ID={org_id}",
        f"FLINK_API_KEY={api_key}",
        f"FLINK_API_SECRET={api_secret}",
        f"FLINK_CATALOG_NAME={catalog}",
        f"FLINK_DATABASE_NAME={database}",
        "FLINK_CLOUD=AWS",
        "FLINK_REGION=us-east-1",
    ]

    runner = _optional_string(outputs, "flink_statements_runner_id")
    if runner:
        lines.append(f"FLINK_PRINCIPAL_ID={runner}")
    enrich = _optional_string(outputs, "flink_enrich_statement_name")
    if enrich:
        lines.append(f"FLINK_ENRICH_STATEMENT_NAME={enrich}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    os.chmod(args.out, stat.S_IRUSR | stat.S_IWUSR)

    print(
        "loaded flink env from terraform state "
        f"(api_key_len={len(api_key)} api_secret_len={len(api_secret)} "
        f"env={env_id} pool={pool_id} rest={rest})",
        file=sys.stderr,
    )
    for name in REQUIRED_PLAIN + REQUIRED_SENSITIVE + OPTIONAL_PLAIN:
        if name in outputs and (outputs[name] or {}).get("value") is not None:
            print(f"ok: found output {name}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
