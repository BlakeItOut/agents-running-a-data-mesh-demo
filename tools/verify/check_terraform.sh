#!/usr/bin/env bash
# Run terraform validate on every Terraform root in the repo.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

if ! command -v terraform >/dev/null 2>&1; then
  echo "FAIL: terraform CLI not found (required for terraform validate)"
  exit 1
fi

mapfile -t TF_DIRS < <(
  find . -type f -name '*.tf' ! -path './.git/*' -printf '%h\n' \
    | sed 's|^\./||' \
    | sort -u
)

if [[ ${#TF_DIRS[@]} -eq 0 ]]; then
  echo "SKIP: no Terraform (.tf) found"
  exit 0
fi

failed=0
for dir in "${TF_DIRS[@]}"; do
  echo "==> terraform validate: $dir"
  (
    cd "$ROOT/$dir"
    terraform init -backend=false -input=false -no-color >/tmp/tf-init-$$.log 2>&1 \
      || { echo "FAIL: terraform init in $dir"; cat /tmp/tf-init-$$.log; exit 1; }
    terraform validate -no-color \
      || { echo "FAIL: terraform validate in $dir"; exit 1; }
  ) || failed=1
done

if [[ $failed -ne 0 ]]; then
  echo "FAIL: terraform validate"
  exit 1
fi
echo "PASS: terraform validate"
