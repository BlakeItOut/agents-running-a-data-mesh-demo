#!/usr/bin/env bash
# SUBMISSION.md fences must match the captured artifacts.
# The Flink query fence must match the enrich SQL with comment lines removed.
# The schema fence must match the captured Avro artifact, not a paraphrase.
# The business-problem section must stay empty under OWNER TO WRITE.
# Job title, company, and work email must stay UNVERIFIED until a live read fills them.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

python3 - <<'PY'
import hashlib
import re
import sys
from pathlib import Path

doc_path = Path("SUBMISSION.md")
sql_path = Path("flink/sql/03_enrich_vehicle_positions.sql")
schema_path = Path("submission/evidence/enriched-vehicle-positions-value.avsc")
if not doc_path.is_file():
    print("FAIL: SUBMISSION.md is missing")
    sys.exit(1)
if not sql_path.is_file():
    print("FAIL: flink/sql/03_enrich_vehicle_positions.sql is missing")
    sys.exit(1)
if not schema_path.is_file():
    print("FAIL: submission/evidence/enriched-vehicle-positions-value.avsc is missing")
    sys.exit(1)

doc = doc_path.read_text(encoding="utf-8")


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
expected = strip_comments(sql_path.read_text(encoding="utf-8"))
if query != expected:
    print("FAIL: Flink query fence does not match the comment-stripped enrich SQL")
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
if "OWNER TO WRITE" not in section:
    print("FAIL: business-problem section is missing OWNER TO WRITE")
    sys.exit(1)
body = section.split("OWNER TO WRITE", 1)[1]
body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
if body.strip():
    print("FAIL: business-problem section has text after OWNER TO WRITE")
    sys.exit(1)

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
PY
