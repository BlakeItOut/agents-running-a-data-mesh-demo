#!/usr/bin/env python3
"""Replace Terraform state secrets and Cloud API env values in a plan log.

Prints counts only. Does not print the secret values or the plan body.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.teardown.render_destroy_plan import collect_secret_values  # noqa: E402

ENV_NAMES = (
    "CONFLUENT_CLOUD_API_KEY",
    "CONFLUENT_CLOUD_API_SECRET",
    "TF_VAR_confluent_cloud_api_key",
    "TF_VAR_confluent_cloud_api_secret",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
)


def redact(text: str, secrets: set[str]) -> tuple[str, int]:
    count = 0
    for secret in sorted(secrets, key=len, reverse=True):
        if len(secret) < 8 or secret not in text:
            continue
        hits = text.count(secret)
        text = text.replace(secret, "[redacted]")
        count += hits
    return text, count


def load_secrets(state_path: Path | None) -> set[str]:
    secrets: set[str] = set()
    if state_path is not None:
        import json

        state = json.loads(state_path.read_text(encoding="utf-8"))
        collect_secret_values(state, secrets)
    for name in ENV_NAMES:
        value = os.environ.get(name) or ""
        if len(value) >= 8:
            secrets.add(value)
    return secrets


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--state", type=Path)
    args = parser.parse_args(argv)
    secrets = load_secrets(args.state)
    original = args.plan.read_text(encoding="utf-8")
    redacted, count = redact(original, secrets)
    leftover = [secret for secret in secrets if secret in redacted]
    if leftover:
        print(f"FAIL: {len(leftover)} secret value(s) still in the plan log", file=sys.stderr)
        return 1
    args.plan.write_text(redacted, encoding="utf-8")
    print(f"redacted {count} secret occurrence(s); candidates={len(secrets)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
