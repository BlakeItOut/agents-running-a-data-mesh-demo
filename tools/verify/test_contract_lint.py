#!/usr/bin/env python3
"""Fixtures for the ODPS/ODCS domain lint."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_contract_lint as lint

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "contract_lint"
REPO = lint.ROOT


def _rules(violations: list[lint.Violation]) -> set[str]:
    return {item.rule for item in violations}


class FixtureTests(unittest.TestCase):
    def test_clean_fixtures_pass(self) -> None:
        for name in ("clean_contract.yaml", "clean_product.yaml"):
            text = (FIXTURES / name).read_text(encoding="utf-8")
            violations = lint.lint_text(f"tools/verify/fixtures/contract_lint/{name}", text)
            self.assertEqual([item.format() for item in violations], [], name)

    def test_violation_fixture_names_file_rule_and_line(self) -> None:
        name = "violations_contract.yaml"
        text = (FIXTURES / name).read_text(encoding="utf-8")
        relpath = f"tools/verify/fixtures/contract_lint/{name}"
        violations = lint.lint_text(relpath, text)
        self.assertTrue(
            {lint.TOPIC_OWNER, lint.FIELD_TYPE, lint.PII_CLASSIFICATION, lint.PRODUCT_NAME}
            <= _rules(violations)
        )
        lines = text.splitlines()
        for item in violations:
            self.assertEqual(item.path, relpath)
            self.assertRegex(item.format(), rf"^{re.escape(relpath)}:\d+: {item.rule}: .+")
            self.assertGreaterEqual(item.line, 1)
            self.assertLessEqual(item.line, len(lines))
        product = next(item for item in violations if item.rule == lint.PRODUCT_NAME)
        self.assertIn("Demo", lines[product.line - 1])
        field = next(item for item in violations if item.rule == lint.FIELD_TYPE)
        self.assertIn("status", lines[field.line - 1])
        pii = next(item for item in violations if item.rule == lint.PII_CLASSIFICATION)
        self.assertIn("email", lines[pii.line - 1])
        topic = next(item for item in violations if item.rule == lint.TOPIC_OWNER)
        self.assertTrue(topic.line >= 1)

    def test_product_fixture_flags_name_and_unowned_topic(self) -> None:
        text = (FIXTURES / "violations_product.yaml").read_text(encoding="utf-8")
        violations = lint.lint_text("violations_product.yaml", text)
        self.assertIn(lint.PRODUCT_NAME, _rules(violations))
        self.assertIn(lint.TOPIC_OWNER, _rules(violations))

    def test_fixtures_are_not_part_of_the_repo_scan(self) -> None:
        relpaths = {path.relative_to(REPO).as_posix() for path in lint.iter_contract_files(REPO)}
        self.assertTrue(any(path.endswith("mesh.telemetry.odps.yaml") for path in relpaths))
        self.assertFalse(any(path.startswith(lint.FIXTURE_PREFIX) for path in relpaths))

    def test_repo_manifests_pass(self) -> None:
        violations = lint.lint_repo(REPO)
        self.assertEqual([item.format() for item in violations], [])


class LanguageTests(unittest.TestCase):
    def test_demo_language_is_a_word_not_a_substring(self) -> None:
        self.assertIsNotNone(lint.DEMO_LANGUAGE.search("Demo Orders"))
        self.assertIsNotNone(lint.DEMO_LANGUAGE.search("test-feed"))
        self.assertIsNotNone(lint.DEMO_LANGUAGE.search("sample placeholder feed"))
        self.assertIsNone(lint.DEMO_LANGUAGE.search("Streamhouse Build Events"))
        self.assertIsNone(lint.DEMO_LANGUAGE.search("Mesh Telemetry"))
        self.assertIsNone(lint.DEMO_LANGUAGE.search("contest results"))
        self.assertIsNone(lint.DEMO_LANGUAGE.search("latest snapshot"))

    def test_pii_names(self) -> None:
        self.assertTrue(lint._looks_like_pii("email"))
        self.assertTrue(lint._looks_like_pii("email_address"))
        self.assertTrue(lint._looks_like_pii("firstName"))
        self.assertFalse(lint._looks_like_pii("event_id"))
        self.assertFalse(lint._looks_like_pii("name"))
        self.assertFalse(lint._looks_like_pii("actor"))

    def test_classified_pii_passes(self) -> None:
        text = (
            "name: Mesh Orders\n"
            "team:\n"
            "  members:\n"
            "    - role: owner\n"
            "schema:\n"
            "  - physicalType: topic\n"
            "    physicalName: mesh.orders\n"
            "    properties:\n"
            "      - name: email\n"
            "        logicalType: string\n"
            "        classification: restricted\n"
        )
        self.assertEqual(lint.lint_text("inline.odcs.yaml", text), [])


if __name__ == "__main__":
    unittest.main()
