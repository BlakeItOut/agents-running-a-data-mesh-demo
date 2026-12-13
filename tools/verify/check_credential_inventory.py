#!/usr/bin/env python3
"""Reconcile Confluent API keys + GitHub Actions secrets against an allowlist.

Prints names / key ids / owner metadata only. Never prints secret values.

Exit codes:
  0 — PASS (or SKIP when required live inputs are unavailable)
  1 — FAIL (unregistered key/secret, missing required secret, or state mismatch)
  2 — usage / unexpected error
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EXPECTED = Path(__file__).resolve().parent / "credential_inventory.expected.json"
CONFLUENT_API_KEYS_URL = "https://api.confluent.cloud/iam/v2/api-keys"


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _redact_url(url: str) -> str:
    return url.split("?")[0]


def _basic_auth_header(key: str, secret: str) -> str:
    token = base64.b64encode(f"{key}:{secret}".encode("utf-8")).decode("ascii")
    return f"Basic {token}"


def list_confluent_api_keys(cloud_key: str, cloud_secret: str) -> list[dict[str, Any]]:
    """Return API key metadata (id, display_name, owner) — never secrets."""
    req = urllib.request.Request(
        CONFLUENT_API_KEYS_URL + "?page_size=100",
        headers={
            "Authorization": _basic_auth_header(cloud_key, cloud_secret),
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:200]
        raise SystemExit(
            f"FAIL: Confluent API keys list HTTP {exc.code} from {_redact_url(CONFLUENT_API_KEYS_URL)} "
            f"(body redacted, len={len(body)})"
        ) from exc

    out: list[dict[str, Any]] = []
    for item in payload.get("data") or []:
        spec = item.get("spec") or {}
        owner = spec.get("owner") or {}
        managed = spec.get("resource") or spec.get("managed_resource") or {}
        # Never read or emit spec.secret even if present.
        out.append(
            {
                "id": item.get("id"),
                "display_name": spec.get("display_name") or item.get("display_name"),
                "owner_id": owner.get("id"),
                "owner_kind": owner.get("kind"),
                "resource_id": managed.get("id"),
                "resource_kind": managed.get("kind"),
            }
        )
    return out


def list_github_secret_names(*, repo: str, token: str | None) -> list[str] | None:
    """Return repo secret names, or None if listing is not permitted."""
    env = os.environ.copy()
    if token:
        env["GH_TOKEN"] = token
        env["GITHUB_TOKEN"] = token
    try:
        proc = subprocess.run(
            ["gh", "secret", "list", "--repo", repo, "--json", "name"],
            check=False,
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )
    except FileNotFoundError:
        print("WARN: gh CLI not found; cannot list GitHub secrets", file=sys.stderr)
        return None
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip().splitlines()[:3]
        print(
            "WARN: cannot list GitHub secrets "
            f"(rc={proc.returncode}; likely missing admin/secrets:read). "
            f"detail={err!r}",
            file=sys.stderr,
        )
        return None
    rows = json.loads(proc.stdout or "[]")
    return sorted({row["name"] for row in rows if isinstance(row, dict) and row.get("name")})


def load_state_key_ids(state_path: Path) -> dict[str, str | None]:
    state = _load_json(state_path)
    outputs = state.get("outputs") or {}
    result: dict[str, str | None] = {}
    for name in ("cluster_admin_api_key", "flink_api_key"):
        entry = outputs.get(name) or {}
        val = entry.get("value")
        result[name] = val if isinstance(val, str) and val.strip() else None
    return result


def check_github_secrets(
    expected: dict[str, Any],
    actual_names: list[str] | None,
    *,
    require_presence_env: bool,
) -> list[str]:
    failures: list[str] = []
    gh = expected.get("github_secrets") or {}
    required = list(gh.get("required") or [])
    optional = list(gh.get("optional") or [])
    allow = set(required) | set(optional)
    policies = ((expected.get("confluent_api_keys") or {}).get("policies") or {})

    if require_presence_env and policies.get("fail_on_missing_required_github_secret", True):
        for name in required:
            # Presence only — never print values.
            present = bool(os.environ.get(name))
            print(f"github_secret_env {name}: {'present' if present else 'MISSING'}")
            if not present:
                failures.append(f"required GitHub secret env {name} is empty/missing in this run")

    if actual_names is None:
        print("github_secrets_list: SKIP (no permission or gh unavailable)")
        return failures

    print(f"github_secrets_list: {len(actual_names)} name(s)")
    for name in actual_names:
        print(f"  - {name}")
    unexpected = sorted(set(actual_names) - allow)
    missing = sorted(set(required) - set(actual_names))
    if missing and policies.get("fail_on_missing_required_github_secret", True):
        for name in missing:
            failures.append(f"required GitHub secret {name} not present in repo secret list")
    if unexpected and policies.get("fail_on_unknown_github_secret", True):
        for name in unexpected:
            failures.append(f"unregistered GitHub secret name: {name}")
    return failures


def check_confluent_keys(
    expected: dict[str, Any],
    live_keys: list[dict[str, Any]] | None,
    state_ids: dict[str, str | None] | None,
) -> list[str]:
    failures: list[str] = []
    cfg = expected.get("confluent_api_keys") or {}
    policies = cfg.get("policies") or {}
    managed_ids = set(cfg.get("terraform_managed_ids") or [])
    managed_names = set(cfg.get("terraform_managed_display_names") or [])
    cloud_ids = set(cfg.get("cloud_control_plane_ids") or [])
    registered = managed_ids | cloud_ids

    if state_ids is not None and policies.get("fail_on_state_key_mismatch", True):
        for out_name, sid in state_ids.items():
            print(f"terraform_state_output {out_name}: {'set' if sid else 'null'} id={sid or '-'}")
            if sid and sid not in managed_ids:
                failures.append(
                    f"terraform state output {out_name} id={sid} is not in terraform_managed_ids allowlist"
                )
            if out_name == "cluster_admin_api_key" and not sid:
                failures.append("terraform state missing cluster_admin_api_key")
        state_present = {v for v in state_ids.values() if v}
        missing_in_state = managed_ids - state_present
        # flink key may be absent when statements disabled — only fail if allowlist has it and state lacks it while live expects it
        for mid in sorted(missing_in_state):
            failures.append(f"allowlisted terraform_managed_id {mid} not present in terraform state outputs")

    if live_keys is None:
        print("confluent_api_keys_live: SKIP (no cloud credentials)")
        return failures

    print(f"confluent_api_keys_live: {len(live_keys)} key(s) (ids/names only)")
    for key in live_keys:
        kid = key.get("id") or ""
        dname = key.get("display_name") or ""
        owner_kind = key.get("owner_kind") or ""
        print(
            f"  - id={kid} display_name={dname!r} owner_kind={owner_kind} "
            f"owner_id={key.get('owner_id')} resource_id={key.get('resource_id')}"
        )
        is_sa = owner_kind in ("ServiceAccount", "service_account") or str(owner_kind).endswith(
            "ServiceAccount"
        )
        if kid in registered:
            continue
        if is_sa and policies.get("fail_on_unknown_service_account_key", True):
            failures.append(
                f"unregistered Confluent service-account API key id={kid} display_name={dname!r}"
            )
            continue
        if (not is_sa) and policies.get("fail_on_unknown_cloud_key", False):
            failures.append(
                f"unregistered Confluent cloud/user API key id={kid} display_name={dname!r}"
            )
            continue
        if dname in managed_names and kid not in managed_ids:
            failures.append(
                f"Confluent key display_name={dname!r} matches Terraform naming but id={kid} "
                "is not in terraform_managed_ids (possible orphan from failed apply)"
            )
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--expected",
        type=Path,
        default=DEFAULT_EXPECTED,
        help="Allowlist JSON (names/ids only)",
    )
    parser.add_argument(
        "--state",
        type=Path,
        default=None,
        help="Optional terraform.tfstate path (PR #52 artifact pattern)",
    )
    parser.add_argument(
        "--repo",
        default=os.environ.get("GITHUB_REPOSITORY", "BlakeItOut/agents-running-a-data-mesh-demo"),
        help="GitHub repo owner/name for secret listing",
    )
    parser.add_argument(
        "--skip-confluent",
        action="store_true",
        help="Do not call Confluent IAM API",
    )
    parser.add_argument(
        "--skip-github",
        action="store_true",
        help="Do not list GitHub secrets",
    )
    parser.add_argument(
        "--require-live",
        action="store_true",
        help="FAIL instead of SKIP when live Confluent or GitHub listing is unavailable",
    )
    args = parser.parse_args(argv)

    if not args.expected.is_file():
        print(f"FAIL: expected allowlist missing: {args.expected}", file=sys.stderr)
        return 2

    expected = _load_json(args.expected)
    failures: list[str] = []

    state_ids = None
    if args.state:
        if not args.state.is_file():
            print(f"FAIL: terraform state not found: {args.state}", file=sys.stderr)
            return 1
        state_ids = load_state_key_ids(args.state)

    live_keys = None
    cloud_key = os.environ.get("CONFLUENT_CLOUD_API_KEY", "").strip()
    cloud_secret = os.environ.get("CONFLUENT_CLOUD_API_SECRET", "").strip()
    if not args.skip_confluent:
        if cloud_key and cloud_secret:
            live_keys = list_confluent_api_keys(cloud_key, cloud_secret)
        elif args.require_live:
            failures.append("require-live set but CONFLUENT_CLOUD_API_KEY/SECRET missing")
        else:
            print("SKIP: Confluent live list (cloud credentials not in env)")

    actual_secrets = None
    if not args.skip_github:
        inventory_token = os.environ.get("INVENTORY_GITHUB_TOKEN", "").strip()
        token = (
            inventory_token
            or os.environ.get("GH_TOKEN")
            or os.environ.get("GITHUB_TOKEN")
        )
        actual_secrets = list_github_secret_names(repo=args.repo, token=token or None)
        if actual_secrets is None and inventory_token:
            failures.append(
                "INVENTORY_GITHUB_TOKEN is set but GitHub secret listing failed "
                "(token needs secrets:read / admin on the repo)"
            )
        elif actual_secrets is None:
            print(
                "WARN: GitHub secret orphan detection skipped "
                "(default GITHUB_TOKEN cannot list secrets; set INVENTORY_GITHUB_TOKEN)",
                file=sys.stderr,
            )

    require_presence = bool(
        (cloud_key and cloud_secret)
        or os.environ.get("CREDENTIAL_INVENTORY_REQUIRE_LIVE") == "1"
        or args.require_live
    )
    failures.extend(
        check_github_secrets(
            expected,
            actual_secrets,
            require_presence_env=require_presence,
        )
    )
    failures.extend(check_confluent_keys(expected, live_keys, state_ids))

    print()
    if failures:
        print("=== FAIL: credential inventory ===")
        for item in failures:
            print(f"- {item}")
        return 1

    if live_keys is None and state_ids is None and actual_secrets is None:
        print("=== SKIP: credential inventory (no live inputs) ===")
        return 0

    print("=== PASS: credential inventory ===")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001 — top-level CLI guard
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
