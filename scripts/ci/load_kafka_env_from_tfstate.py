#!/usr/bin/env python3
"""Load Kafka cluster credentials from a Terraform state file into an env file.

Reads sensitive outputs from terraform.tfstate (the GitHub Actions
``terraform-state`` artifact) and writes shell ``KEY=value`` lines suitable for
``set -a; source …; set +a`` or appending to ``$GITHUB_ENV``.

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


REQUIRED_SENSITIVE = (
    "cluster_admin_api_key",
    "cluster_admin_api_secret",
)
OPTIONAL_PLAIN = (
    "kafka_bootstrap_endpoint",
)


def _require_string(outputs: dict[str, Any], name: str, *, sensitive: bool) -> str:
    if name not in outputs:
        raise SystemExit(f"missing terraform output: {name}")
    entry = outputs[name] or {}
    if sensitive and not entry.get("sensitive", False):
        # Still accept if present; warn only.
        print(f"warn: output {name} is not marked sensitive in state", file=sys.stderr)
    value = entry.get("value")
    if not isinstance(value, str) or not value.strip():
        raise SystemExit(f"terraform output {name} missing or empty")
    return value.strip()


def _normalize_bootstrap(raw: str) -> str:
    """Strip SASL_SSL:// (or similar) prefix if Terraform ever adds one."""
    value = raw.strip()
    for prefix in ("SASL_SSL://", "SSL://", "PLAINTEXT://"):
        if value.upper().startswith(prefix.upper()):
            return value[len(prefix) :]
    return value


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
        help="Env file to write (KAFKA_* / BOOTSTRAP). Never commit this file.",
    )
    parser.add_argument(
        "--bootstrap-override",
        default="",
        help="Optional bootstrap servers override (non-secret)",
    )
    args = parser.parse_args(argv)

    state = json.loads(args.state.read_text(encoding="utf-8"))
    outputs = state.get("outputs") or {}
    if not isinstance(outputs, dict) or not outputs:
        raise SystemExit("terraform state has no outputs")

    api_key = _require_string(outputs, "cluster_admin_api_key", sensitive=True)
    api_secret = _require_string(outputs, "cluster_admin_api_secret", sensitive=True)

    if args.bootstrap_override.strip():
        bootstrap = _normalize_bootstrap(args.bootstrap_override)
    elif "kafka_bootstrap_endpoint" in outputs:
        bootstrap = _normalize_bootstrap(
            _require_string(outputs, "kafka_bootstrap_endpoint", sensitive=False)
        )
    else:
        raise SystemExit("kafka_bootstrap_endpoint missing and no --bootstrap-override")

    lines = [
        f"KAFKA_API_KEY={api_key}",
        f"KAFKA_API_SECRET={api_secret}",
        f"KAFKA_BOOTSTRAP_SERVERS={bootstrap}",
        f"BOOTSTRAP_SERVERS={bootstrap}",
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    # Write privately; avoid world-readable secrets on the runner disk.
    fd = os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    os.chmod(args.out, stat.S_IRUSR | stat.S_IWUSR)

    # Diagnostics only — never values.
    print(
        "loaded kafka env from terraform state "
        f"(api_key_len={len(api_key)} api_secret_len={len(api_secret)} "
        f"bootstrap={bootstrap})",
        file=sys.stderr,
    )
    for name in REQUIRED_SENSITIVE + OPTIONAL_PLAIN:
        if name in outputs:
            print(f"ok: found output {name}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
