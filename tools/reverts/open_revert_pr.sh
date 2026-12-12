#!/usr/bin/env bash
# Open an automated-revert PR for a target SHA on main.
# Never force-pushes; never pushes to main. Creates a branch + PR only.
set -euo pipefail

TARGET_SHA="${1:?target sha required}"
GATE_RUN_URL="${2:?failing gate run URL required}"
CONFIDENCE="${3:-low}"
LIMITATION="${4:-}"
KIND="${5:-unknown}"
PR_NUMBER="${6:-}"

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$REPO_ROOT"

SHORT_SHA="$(git rev-parse --short=8 "$TARGET_SHA")"
BRANCH="automated-revert/${SHORT_SHA}"
SUBJECT="$(git log -1 --pretty=format:%s "$TARGET_SHA")"

if [[ "$SUBJECT" == Revert\ * ]]; then
  echo "Target is already a revert commit; skipping."
  exit 0
fi

# Skip if an open PR already targets this automated-revert branch or SHA.
if [[ "$(gh pr list --state open --head "$BRANCH" --json number --jq 'length')" != "0" ]]; then
  echo "Open automated-revert PR already exists for branch $BRANCH"
  exit 0
fi
EXISTING="$(gh pr list --state open --label automated-revert --json number,body \
  --jq ".[] | select(.body != null and (.body | contains(\"${TARGET_SHA}\"))) | .number" || true)"
if [[ -n "${EXISTING}" ]]; then
  echo "Open automated-revert PR already references $TARGET_SHA: #${EXISTING}"
  exit 0
fi

gh label create automated-revert --color B60205 --description "Opened by verify-main auto-revert workflow" 2>/dev/null || true

git fetch origin main
git checkout -B "$BRANCH" origin/main

set +e
if [[ "$KIND" == "merge" ]]; then
  git revert --no-edit -m 1 "$TARGET_SHA"
  REVERT_RC=$?
else
  git revert --no-edit "$TARGET_SHA"
  REVERT_RC=$?
fi
set -e

if [[ "$REVERT_RC" -ne 0 ]]; then
  echo "git revert failed (conflicts or empty). Aborting without push to main."
  git revert --abort 2>/dev/null || true
  git checkout --force origin/main
  exit 1
fi

# Ensure we never push to main from this script.
CURRENT_BRANCH="$(git branch --show-current)"
if [[ "$CURRENT_BRANCH" == "main" ]]; then
  echo "Refusing to continue on main"
  exit 1
fi

git push -u origin "$BRANCH"

BODY_FILE="$(mktemp)"
{
  echo "## Automated revert"
  echo
  echo "Main failed the verification gate after a merge. This PR reverts the"
  echo "identified offending PR landing — **no force-push and no direct push to main**."
  echo
  echo "| Field | Value |"
  echo "| --- | --- |"
  echo "| Target SHA | \`$TARGET_SHA\` |"
  echo "| Target subject | ${SUBJECT} |"
  echo "| Kind | ${KIND} |"
  echo "| Confidence | ${CONFIDENCE} |"
  if [[ -n "$PR_NUMBER" ]]; then
    echo "| Original PR | #${PR_NUMBER} |"
  fi
  echo "| Failing gate run | ${GATE_RUN_URL} |"
  echo
  echo "### Evidence"
  echo
  echo "- Failing verify-on-main run: ${GATE_RUN_URL}"
  echo "- Label: \`automated-revert\`"
  echo
  if [[ -n "$LIMITATION" ]]; then
    echo "### Attribution limitation"
    echo
    echo "$LIMITATION"
    echo
  fi
  echo "### VERIFY gate (this PR)"
  echo
  echo "Will be filled by \`verify-gate\` on this PR:"
  echo
  echo "- ODPS / ODCS: PENDING"
  echo "- Terraform: PENDING"
  echo "- DDOT feeds: PENDING"
  echo
  echo "### Logging (same cycle)"
  echo
  echo "After this revert merges, append matching rows to \`REVERTS.md\` and"
  echo "\`CYCLELOG.md\` in the same cycle (see STEERING.md revert rules)."
} >"$BODY_FILE"

TITLE="revert: automated revert of ${SHORT_SHA}"
if [[ -n "$PR_NUMBER" ]]; then
  TITLE="revert: automated revert of #${PR_NUMBER} (${SHORT_SHA})"
fi

PR_URL="$(gh pr create \
  --base main \
  --head "$BRANCH" \
  --title "$TITLE" \
  --label automated-revert \
  --body-file "$BODY_FILE")"

rm -f "$BODY_FILE"

# Emit revert.opened into the build-events stream (sibling contracts absorb the type).
NEW_PR_NUMBER="$(echo "$PR_URL" | grep -oE '[0-9]+$' || true)"
PAYLOAD_JSON="$(
  TARGET_SHA="$TARGET_SHA" \
  SUBJECT="$SUBJECT" \
  KIND="$KIND" \
  CONFIDENCE="$CONFIDENCE" \
  GATE_RUN_URL="$GATE_RUN_URL" \
  PR_URL="$PR_URL" \
  LIMITATION="$LIMITATION" \
  BRANCH="$BRANCH" \
  python3 -c 'import json,os; print(json.dumps({
    "sha": os.environ["TARGET_SHA"],
    "subject": os.environ["SUBJECT"],
    "kind": os.environ["KIND"],
    "is_revert_landing": False,
    "automated": True,
    "confidence": os.environ["CONFIDENCE"],
    "evidence_url": os.environ["GATE_RUN_URL"],
    "gate_run_url": os.environ["GATE_RUN_URL"],
    "reverted_sha": os.environ["TARGET_SHA"],
    "revert_pr_url": os.environ["PR_URL"],
    "limitation": os.environ.get("LIMITATION", ""),
    "branch": os.environ["BRANCH"],
  }))'
)"
PR_ARGS=()
if [[ -n "${NEW_PR_NUMBER}" ]]; then
  PR_ARGS+=(--pr-number "${NEW_PR_NUMBER}")
fi
python3 "${REPO_ROOT}/tools/reverts/emit_named_event.py" \
  --type revert.opened \
  "${PR_ARGS[@]}" \
  --payload-json "$PAYLOAD_JSON"

echo "Opened automated-revert PR for $TARGET_SHA: $PR_URL"
