#!/usr/bin/env bash
# SUBMISSION.md fences must match the captured artifacts.
# The business-problem field must match Blake's paragraph character for character.
# Job title, company, and work email must stay UNVERIFIED until a live read fills them.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

python3 - <<'PY'
import hashlib
import re
import sys
from pathlib import Path

doc = Path("SUBMISSION.md").read_text(encoding="utf-8")
live_sql_path = Path("submission/evidence/enrich-statement.live.sql")
schema_path = Path("submission/evidence/enriched-vehicle-positions-value.avsc")


def fence_after(marker: str, lang: str) -> str:
    idx = doc.find(marker)
    if idx < 0:
        raise SystemExit(f"FAIL: missing marker {marker}")
    match = re.search(rf"```{lang}\n(.*?)```", doc[idx:], re.S)
    if not match:
        raise SystemExit(f"FAIL: missing {lang} fence after {marker}")
    return match.group(1).rstrip("\n")


def strip_comments(text: str) -> str:
    kept = []
    for line in text.splitlines():
        if re.match(r"^\s*--", line):
            continue
        kept.append(line)
    return "\n".join(kept).strip()


query = fence_after("<!-- submission-flink-query -->", "sql")
expected = live_sql_path.read_text(encoding="utf-8")
if expected.endswith("\n"):
    expected = expected[:-1]
if query != expected:
    print("FAIL: Flink query fence does not match submission/evidence/enrich-statement.live.sql")
    sys.exit(1)
digest = hashlib.sha256(query.encode("utf-8")).hexdigest()
if digest not in doc:
    print("FAIL: SUBMISSION.md does not record the query sha256")
    sys.exit(1)

schema = fence_after("<!-- submission-schema -->", "json")
expected_schema = schema_path.read_text(encoding="utf-8").rstrip("\n")
if schema != expected_schema:
    print("FAIL: schema fence does not match submission/evidence/enriched-vehicle-positions-value.avsc")
    sys.exit(1)

owner = doc.split("## Business-problem paragraph", 1)
if len(owner) != 2:
    print("FAIL: missing business-problem section")
    sys.exit(1)
section = owner[1].split("\n## ", 1)[0]
expected_owner = (
    "The business problem we are solving is the classic limited resources to produce "
    "the maximum benefit for the greatest number of individuals by making the right "
    "strategic decisions on the city scale specifically Detroit. The people of Detroit "
    "would benefit as well as likely the people of Michigan. The benefit would be better "
    "quality of life by better utilization of resources"
)
if not section.startswith("\n\n"):
    print("FAIL: business-problem field is not a single paragraph under the heading")
    sys.exit(1)
field = section[2:]
if field.endswith("\n"):
    field = field[:-1]
if field != expected_owner:
    print("FAIL: business-problem field does not match the owner paragraph")
    print(f"expected_len={len(expected_owner)} actual_len={len(field)}")
    sys.exit(1)
owner_digest = hashlib.sha256(field.encode("utf-8")).hexdigest()

for heading in ("## Job title", "## Company", "## Work email"):
    part = doc.split(heading, 1)
    if len(part) != 2:
        print(f"FAIL: missing {heading}")
        sys.exit(1)
    block = part[1].split("\n## ", 1)[0]
    if "UNVERIFIED" not in block:
        print(f"FAIL: {heading} is missing UNVERIFIED")
        sys.exit(1)
    if "@" in block:
        print(f"FAIL: {heading} contains an email address")
        sys.exit(1)

if "https://raw.githubusercontent.com/BlakeItOut/agents-running-a-data-mesh-demo/cursor/submission-final-assembly-form-ready-887a/submission/lineage-export.json" not in doc:
    print("FAIL: form lineage link is missing")
    sys.exit(1)

print(f"PASS: submission paste sha256={digest} bytes={len(query.encode())}")
print(
    f"PASS: business-problem field matches character-for-character "
    f"sha256={owner_digest} chars={len(field)}"
)
PY
