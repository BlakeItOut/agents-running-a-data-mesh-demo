#!/usr/bin/env bash
# Wrapper for credential inventory reconciliation.
# Local / verify-gate: exits 0 with SKIP when Confluent cloud creds and terraform
# state are unavailable. Actions credential-inventory workflow sets
# CREDENTIAL_INVENTORY_REQUIRE_LIVE=1 so missing inputs / orphans fail the job.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

ARGS=()
if [[ -n "${CREDENTIAL_INVENTORY_STATE:-}" && -f "${CREDENTIAL_INVENTORY_STATE}" ]]; then
  ARGS+=(--state "${CREDENTIAL_INVENTORY_STATE}")
elif [[ -f /tmp/tf-state-restore/terraform.tfstate ]]; then
  ARGS+=(--state /tmp/tf-state-restore/terraform.tfstate)
elif [[ -f terraform/terraform.tfstate ]]; then
  ARGS+=(--state terraform/terraform.tfstate)
fi

if [[ "${CREDENTIAL_INVENTORY_REQUIRE_LIVE:-0}" == "1" ]]; then
  ARGS+=(--require-live)
fi

exec python3 tools/verify/check_credential_inventory.py "${ARGS[@]}"
