#!/usr/bin/env bash
# Run all verification gate checks. Prints a summary suitable for PR descriptions.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

declare -a NAMES=("ODPS/ODCS" "Container" "Assertion density" "Contract lint" "Terraform" "DDOT feeds" "Credential inventory" "Submission paste" "Materialized tables")
declare -a SCRIPTS=(
  "tools/verify/check_odps_odcs.sh"
  "tools/verify/check_container.sh"
  "tools/verify/check_assertion_density.sh"
  "tools/verify/check_contract_lint.sh"
  "tools/verify/check_terraform.sh"
  "tools/verify/check_ddot_feeds.sh"
  "tools/verify/check_credential_inventory.sh"
  "tools/verify/check_submission_paste.sh"
  "tools/verify/check_materialized_spot.sh"
)
declare -a RESULTS=()

overall=0
echo "=== Verification gate ==="
echo

for i in "${!SCRIPTS[@]}"; do
  name="${NAMES[$i]}"
  script="${SCRIPTS[$i]}"
  echo "--- $name ---"
  set +e
  out="$("$script" 2>&1)"
  rc=$?
  set -e
  printf '%s\n' "$out"
  if [[ $rc -eq 0 ]]; then
    if printf '%s\n' "$out" | grep -q '^SKIP:'; then
      status="SKIP"
    else
      status="PASS"
    fi
  else
    status="FAIL"
    overall=1
  fi
  RESULTS+=("$name: $status")
  echo
done

echo "=== Summary (paste into PR) ==="
for line in "${RESULTS[@]}"; do
  echo "- $line"
done

exit $overall
