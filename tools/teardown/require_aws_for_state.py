#!/usr/bin/env python3
"""Fail when Terraform state has managed AWS resources and AWS keys are unset.

A Confluent-only destroy leaves an S3 bucket and IAM role in place. Prints
addresses only. Does not print credential values.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any


def _address(base: str, index_key: Any) -> str:
    if index_key is None:
        return base
    if isinstance(index_key, str):
        return f'{base}["{index_key}"]'
    return f"{base}[{index_key}]"


def managed_aws_addresses(state: dict[str, Any]) -> list[str]:
    found: list[str] = []
    for resource in state.get("resources") or []:
        if not isinstance(resource, dict) or resource.get("mode") != "managed":
            continue
        type_name = str(resource.get("type") or "")
        if not type_name.startswith("aws_"):
            continue
        base = f"{type_name}.{resource.get('name')}"
        for instance in resource.get("instances") or []:
            if isinstance(instance, dict):
                found.append(_address(base, instance.get("index_key", None)))
    return sorted(found)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    args = parser.parse_args(argv)
    state = json.loads(args.state.read_text(encoding="utf-8"))
    addresses = managed_aws_addresses(state)
    if not addresses:
        print("no managed aws resources in state")
        return 0
    print(f"managed aws resources: {len(addresses)}")
    for address in addresses:
        print(address)
    key = (os.environ.get("AWS_ACCESS_KEY_ID") or "").strip()
    secret = (os.environ.get("AWS_SECRET_ACCESS_KEY") or "").strip()
    if not key or not secret:
        print(
            "FAIL: state has AWS resources and AWS_ACCESS_KEY_ID / "
            "AWS_SECRET_ACCESS_KEY are unset. A Confluent-only destroy would "
            "leave the bucket and IAM role.",
            file=sys.stderr,
        )
        return 1
    print("AWS credentials present (values not logged).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
