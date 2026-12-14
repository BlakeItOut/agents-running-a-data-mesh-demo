#!/usr/bin/env python3
"""Domain lint for ODPS / ODCS manifests.

Forbidden-pattern sensor in the spirit of Ben O'Mahony's domain linting:
agents cannot merge a contract that breaks a mesh rule by arguing in the PR.
The check is local YAML (no network), and every failure names the file, the
rule, and the line. Fixture files under ``tools/verify/fixtures/contract_lint/``
use a plain ``.yaml`` suffix so ``check_odps_odcs.py`` does not schema-check
intentional violations.

* ``TOPIC_OWNER`` — a Kafka topic (schema ``physicalType: topic``, a server
  ``type: kafka``, or a topic-shaped custom property such as ``kafkaTopic``)
  has no owner. An owner is a non-empty ``owner`` field or ``team.members``
  entry with ``role: owner`` on that node or an ancestor, including the document.
* ``FIELD_TYPE`` — a schema ``properties`` entry has neither ``logicalType``
  nor ``physicalType``.
* ``PII_CLASSIFICATION`` — a field whose name looks like PII has no
  ``classification`` tag.
* ``PRODUCT_NAME`` — a product, contract, dataProduct, or synonym name contains
  demo/test language (demo, test, sample, placeholder, dummy, fake) as a word.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
FIXTURE_PREFIX = "tools/verify/fixtures/"

TOPIC_OWNER = "TOPIC_OWNER"
FIELD_TYPE = "FIELD_TYPE"
PII_CLASSIFICATION = "PII_CLASSIFICATION"
PRODUCT_NAME = "PRODUCT_NAME"
CONTRACT_PARSE = "CONTRACT_PARSE"
RULES = frozenset({TOPIC_OWNER, FIELD_TYPE, PII_CLASSIFICATION, PRODUCT_NAME, CONTRACT_PARSE})

TOPIC_PROPERTY = re.compile(r"(?i)^(kafka[_ ]?topic|intended[_ ]?kafka[_ ]?topic|topic)$")
TOPIC_VALUE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+)+$")
DEMO_LANGUAGE = re.compile(
    r"(?i)(?:^|[^A-Za-z0-9])(demo|test|sample|placeholder|dummy|fake)(?:[^A-Za-z0-9]|$)"
)
PII_TOKENS = frozenset(
    {
        "email",
        "phone",
        "mobile",
        "fax",
        "ssn",
        "dob",
        "passport",
        "address",
        "street",
        "zip",
        "zipcode",
        "password",
        "passwd",
        "secret",
        "firstname",
        "lastname",
        "fullname",
        "givenname",
        "familyname",
        "birthdate",
    }
)
PII_COMPACT = frozenset(
    {
        "email",
        "emailaddress",
        "phonenumber",
        "socialsecurity",
        "dateofbirth",
        "birthdate",
        "creditcard",
        "cardnumber",
        "ipaddress",
        "firstname",
        "lastname",
        "fullname",
        "givenname",
        "familyname",
        "streetaddress",
        "postalcode",
        "zipcode",
    }
)


@dataclass(frozen=True)
class Violation:
    path: str
    line: int
    rule: str
    message: str

    def format(self) -> str:
        return f"{self.path}:{self.line}: {self.rule}: {self.message}"


def iter_contract_files(root: Path) -> list[Path]:
    found: list[Path] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        relpath = path.relative_to(root).as_posix()
        if relpath.startswith(FIXTURE_PREFIX):
            continue
        name = path.name.lower()
        if name.endswith((".odcs.yaml", ".odcs.yml", ".odps.yaml", ".odps.yml")):
            found.append(path)
    return found


def lint_text(relpath: str, text: str) -> list[Violation]:
    try:
        node = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        line = (mark.line + 1) if mark is not None else 1
        return [
            Violation(
                relpath,
                line,
                CONTRACT_PARSE,
                f"YAML did not parse ({exc}); the contract sensor cannot see fields or topics",
            )
        ]
    if node is None:
        return [Violation(relpath, 1, CONTRACT_PARSE, "document is empty")]
    if not isinstance(node, yaml.MappingNode):
        return [
            Violation(relpath, _line(node), CONTRACT_PARSE, "document root must be a mapping")
        ]
    violations: list[Violation] = []
    _walk(node, relpath, ancestors=[], parent_key=None, violations=violations)
    return violations


def lint_file(root: Path, path: Path) -> list[Violation]:
    relpath = path.relative_to(root).as_posix()
    return lint_text(relpath, path.read_text(encoding="utf-8"))


def lint_repo(root: Path) -> list[Violation]:
    violations: list[Violation] = []
    for path in iter_contract_files(root):
        violations.extend(lint_file(root, path))
    return violations


def _walk(
    node: yaml.Node,
    relpath: str,
    ancestors: list[yaml.Node],
    parent_key: str | None,
    violations: list[Violation],
) -> None:
    if isinstance(node, yaml.MappingNode):
        _check_mapping(node, relpath, ancestors, parent_key, violations)
        for key_node, value_node in node.value:
            key = key_node.value if isinstance(key_node, yaml.ScalarNode) else None
            next_key = key if isinstance(key, str) else parent_key
            _walk(value_node, relpath, ancestors + [node], next_key, violations)
        return
    if isinstance(node, yaml.SequenceNode):
        for item in node.value:
            _walk(item, relpath, ancestors, parent_key, violations)


def _check_mapping(
    node: yaml.MappingNode,
    relpath: str,
    ancestors: list[yaml.Node],
    parent_key: str | None,
    violations: list[Violation],
) -> None:
    if not ancestors:
        _check_product_name(node, relpath, "name", violations)
        _check_product_name(node, relpath, "dataProduct", violations)
    if parent_key == "synonyms":
        _check_product_name(node, relpath, "synonym", violations)
    if parent_key == "properties":
        _check_field(node, relpath, violations)
    topic = _topic_label(node)
    if topic is not None and not _scope_has_owner(node, ancestors):
        violations.append(
            Violation(
                relpath,
                _line(node),
                TOPIC_OWNER,
                f"topic {topic} has no owner; set team.members[].role to owner or an owner field "
                "on the topic or the product",
            )
        )


def _check_product_name(
    node: yaml.MappingNode,
    relpath: str,
    key: str,
    violations: list[Violation],
) -> None:
    value = _get(node, key)
    text = _text(value)
    if text is None or value is None:
        return
    match = DEMO_LANGUAGE.search(text)
    if match is None:
        return
    violations.append(
        Violation(
            relpath,
            _line(value),
            PRODUCT_NAME,
            f"{key} {text!r} contains demo/test language {match.group(1)!r}; "
            "product and contract names must read as governed data, not a fixture",
        )
    )


def _check_field(node: yaml.MappingNode, relpath: str, violations: list[Violation]) -> None:
    name_node = _get(node, "name")
    name = _text(name_node) or "<unnamed>"
    logical = _text(_get(node, "logicalType"))
    physical = _text(_get(node, "physicalType"))
    line = _line(name_node or node)
    if logical is None and physical is None:
        violations.append(
            Violation(
                relpath,
                line,
                FIELD_TYPE,
                f"field {name} has no logicalType or physicalType; consumers cannot decode it",
            )
        )
    if _looks_like_pii(name) and _text(_get(node, "classification")) is None:
        violations.append(
            Violation(
                relpath,
                line,
                PII_CLASSIFICATION,
                f"field {name} looks like PII and has no classification tag "
                "(public, internal, confidential, restricted, or another explicit class)",
            )
        )


def _topic_label(node: yaml.MappingNode) -> str | None:
    physical_type = _text(_get(node, "physicalType"))
    if physical_type is not None and physical_type.lower() == "topic":
        return _text(_get(node, "physicalName")) or _text(_get(node, "name")) or "<unnamed topic>"
    server_type = _text(_get(node, "type"))
    if server_type is not None and server_type.lower() == "kafka":
        return _text(_get(node, "server")) or "<kafka server>"
    property_name = _text(_get(node, "property"))
    property_value = _text(_get(node, "value"))
    if property_name and property_value and TOPIC_PROPERTY.match(property_name):
        if TOPIC_VALUE.match(property_value):
            return property_value
    return None


def _scope_has_owner(node: yaml.Node, ancestors: list[yaml.Node]) -> bool:
    for candidate in [node, *reversed(ancestors)]:
        if isinstance(candidate, yaml.MappingNode) and _mapping_has_owner(candidate):
            return True
    return False


def _mapping_has_owner(node: yaml.MappingNode) -> bool:
    owner = _text(_get(node, "owner"))
    if owner:
        return True
    team = _get(node, "team")
    if not isinstance(team, yaml.MappingNode):
        return False
    members = _get(team, "members")
    if not isinstance(members, yaml.SequenceNode):
        return False
    for item in members.value:
        if not isinstance(item, yaml.MappingNode):
            continue
        role = _text(_get(item, "role"))
        if role is not None and role.lower() == "owner":
            return True
    return False


def _looks_like_pii(name: str) -> bool:
    if name == "<unnamed>":
        return False
    spaced = re.sub(r"([a-z])([A-Z])", r"\1_\2", name)
    tokens = {part.lower() for part in re.split(r"[^A-Za-z0-9]+", spaced) if part}
    if tokens & PII_TOKENS:
        return True
    compact = re.sub(r"[^A-Za-z0-9]", "", name).lower()
    return compact in PII_COMPACT


def _get(node: yaml.MappingNode, key: str) -> yaml.Node | None:
    for key_node, value_node in node.value:
        if isinstance(key_node, yaml.ScalarNode) and key_node.value == key:
            return value_node
    return None


def _text(node: yaml.Node | None) -> str | None:
    if not isinstance(node, yaml.ScalarNode) or node.value is None:
        return None
    text = str(node.value).strip()
    return text or None


def _line(node: yaml.Node) -> int:
    mark = getattr(node, "start_mark", None)
    if mark is None:
        return 1
    return int(mark.line) + 1


def main(argv: list[str] | None = None) -> int:
    _ = argv
    assert ROOT.is_dir(), "repo root must exist"
    files = iter_contract_files(ROOT)
    if not files:
        print("SKIP: no ODPS/ODCS manifests")
        return 0
    violations = lint_repo(ROOT)
    if violations:
        for violation in violations:
            print(f"FAIL {violation.format()}")
        print(f"FAIL contract-lint: {len(violations)} violation(s) in {len(files)} manifests")
        return 1
    print(f"PASS contract-lint: {len(files)} manifests, 0 violations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
