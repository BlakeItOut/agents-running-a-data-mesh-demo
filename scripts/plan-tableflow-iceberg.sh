#!/usr/bin/env bash
# Plan Tableflow Iceberg for the two Detroit topics. Does not apply.
# Exits 2 when AWS or Confluent credentials are missing, with the names of
# the missing pieces. A plan that creates anything outside the Tableflow
# address list is refused (exit 1) so a missing terraform state cannot
# recreate the cluster.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/terraform"
export PATH="${HOME}/.local/bin:${PATH}"

missing=()
if [[ -z "${CONFLUENT_CLOUD_API_KEY:-}" || -z "${CONFLUENT_CLOUD_API_SECRET:-}" ]]; then
  missing+=("CONFLUENT_CLOUD_API_KEY and CONFLUENT_CLOUD_API_SECRET (GitHub Actions secrets; export them and set TF_VAR_confluent_cloud_api_key / TF_VAR_confluent_cloud_api_secret)")
fi
if [[ -z "${AWS_ACCESS_KEY_ID:-}" || -z "${AWS_SECRET_ACCESS_KEY:-}" ]]; then
  missing+=("AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY for the customer account that will own the us-east-1 bucket (GitHub Actions secrets of the same names; the aws provider reads the environment, not Terraform variables)")
fi
if [[ ${#missing[@]} -gt 0 ]]; then
  echo "FAIL: Tableflow Iceberg plan did not run. Missing:"
  for item in "${missing[@]}"; do
    echo "  - ${item}"
  done
  echo "Bucket: aws_s3_bucket.tableflow_iceberg, name \${tableflow_s3_bucket_prefix}-\${account id}, default prefix detroit-transit-tableflow, region us-east-1."
  echo "Role: aws_iam_role.tableflow_s3_access, name detroit-transit-tableflow-s3-access."
  echo "Integration: confluent_provider_integration.tableflow_iceberg."
  echo "Do not invent these values."
  exit 2
fi

export TF_VAR_confluent_cloud_api_key="$CONFLUENT_CLOUD_API_KEY"
export TF_VAR_confluent_cloud_api_secret="$CONFLUENT_CLOUD_API_SECRET"
export TF_VAR_enable_tableflow_iceberg=true
export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}"

TARGETS=(
  'data.aws_caller_identity.current[0]'
  'aws_s3_bucket.tableflow_iceberg[0]'
  'aws_s3_bucket_public_access_block.tableflow_iceberg[0]'
  'aws_s3_bucket_ownership_controls.tableflow_iceberg[0]'
  'aws_s3_bucket_server_side_encryption_configuration.tableflow_iceberg[0]'
  'aws_iam_role.tableflow_s3_access[0]'
  'aws_iam_policy.tableflow_s3_access[0]'
  'aws_iam_role_policy_attachment.tableflow_s3_access[0]'
  'confluent_provider_integration.tableflow_iceberg[0]'
  'confluent_service_account.tableflow_iceberg[0]'
  'confluent_role_binding.tableflow_iceberg_integration_owner[0]'
  'confluent_api_key.tableflow_iceberg[0]'
  'confluent_tableflow_topic.iceberg["detroit.transit.enriched.vehicle_positions"]'
  'confluent_tableflow_topic.iceberg["detroit.transit.insights"]'
)

target_args=()
for addr in "${TARGETS[@]}"; do
  target_args+=(-target="$addr")
done

terraform init -input=false -no-color
set +e
terraform plan -input=false -no-color -out=tfplan -detailed-exitcode "${target_args[@]}" 2>&1 | tee plan.txt
plan_rc=${PIPESTATUS[0]}
set -e
if [[ "$plan_rc" -eq 1 ]]; then
  echo "FAIL: terraform plan failed"
  exit 1
fi

python3 - <<'PY'
import json, pathlib, subprocess, sys
allowed = {
    "aws_s3_bucket.tableflow_iceberg[0]",
    "aws_s3_bucket_public_access_block.tableflow_iceberg[0]",
    "aws_s3_bucket_ownership_controls.tableflow_iceberg[0]",
    "aws_s3_bucket_server_side_encryption_configuration.tableflow_iceberg[0]",
    "aws_iam_role.tableflow_s3_access[0]",
    "aws_iam_policy.tableflow_s3_access[0]",
    "aws_iam_role_policy_attachment.tableflow_s3_access[0]",
    "confluent_provider_integration.tableflow_iceberg[0]",
    "confluent_service_account.tableflow_iceberg[0]",
    "confluent_role_binding.tableflow_iceberg_integration_owner[0]",
    "confluent_api_key.tableflow_iceberg[0]",
    'confluent_tableflow_topic.iceberg["detroit.transit.enriched.vehicle_positions"]',
    'confluent_tableflow_topic.iceberg["detroit.transit.insights"]',
}
show = subprocess.run(["terraform", "show", "-json", "tfplan"], check=True, capture_output=True, text=True)
plan = json.loads(show.stdout)
creates, other = [], []
for change in plan.get("resource_changes") or []:
    actions = change.get("change", {}).get("actions") or []
    if actions in (["no-op"], ["read"]):
        continue
    addr = change.get("address") or ""
    if actions == ["create"] and addr in allowed:
        creates.append(addr)
    else:
        other.append(f"{addr} {actions}")
pathlib.Path("plan-guard.txt").write_text(
    "creates:\n" + "\n".join(creates) + "\nother:\n" + "\n".join(other) + "\n",
    encoding="utf-8",
)
print(f"plan creates={len(creates)} other={len(other)}")
if other:
    print("REFUSING: plan is not limited to Tableflow Iceberg creates", file=sys.stderr)
    print("\n".join(other), file=sys.stderr)
    sys.exit(1)
PY
echo "Plan logged at terraform/plan.txt. Review it before any apply. This script does not apply."
