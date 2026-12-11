# Terraform validate and plan

Operators (and agents) prove the Detroit-transit stack is syntactically valid and see exactly what Confluent Cloud would gain or lose before any apply.

## Sub-features

- `tf-init` initializes providers when needed.
- `tf-validate` confirms configuration is valid.
- `tf-plan` shows create/change/destroy against remote state (or greenfield creates).
- `tf-plan-empty` after a correct apply shows no unexpected drift.

## How to get to it (user POV)

- From the repo: run Terraform in `terraform/`.
- From an agent: follow the `confluent-terraform` skill, then this recipe for proof.

## Driving it with terraform

Preconditions:

- `TF_VAR_confluent_cloud_api_key` and `TF_VAR_confluent_cloud_api_secret` (or `terraform.tfvars`) set.
- Network can reach `api.confluent.cloud` for plan refreshes.

- **Init.** Run `terraform -chdir=terraform init -input=false`. Exit code `0`; providers installed.
- **Validate.** Run `terraform -chdir=terraform validate`. Exit code `0`; stdout reports success.
- **Plan.** Run `terraform -chdir=terraform plan -no-color -input=false -out=tfplan`. Exit code `0`. Capture the plan summary (resources to add/change/destroy) into `artifacts/verify-confluent/terraform-plan/plan.txt` (redact secrets if any appear).
- **Review gate.** A human or explicit approval must review `tfplan` before `terraform apply tfplan`. Apply is not part of this proof.
- **Proof.** Evidence is validate success **plus** the plan artifact. Empty plan after intended apply proves declared state matches Terraform's view of remote state — still confirm critical resources with CLI/MCP features.

## Gotchas

- Missing API keys fail plan during refresh; that is a doctor failure, not a green HCL-only pass.
- `terraform apply` exit 0 without a saved plan review does **not** complete this feature.
- Local state may lag Console edits; non-empty plan after manual Console changes is drift — fix via code or intentional import, then re-plan.
