#!/usr/bin/env python3
"""Fixtures and edge cases for the assertion-density sensor."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_assertion_density as sensor

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "assertion_density"
REPO = sensor.ROOT


def _rules(violations: list[sensor.Violation]) -> set[str]:
    return {item.rule for item in violations}


class FixtureTests(unittest.TestCase):
    def test_clean_fixture_passes(self) -> None:
        source = (FIXTURES / "clean.py").read_text(encoding="utf-8")
        violations = sensor.lint_source("tools/verify/fixtures/assertion_density/clean.py", source)
        self.assertEqual(
            [item.format() for item in violations],
            [],
        )

    def test_violations_fixture_names_file_rule_and_line(self) -> None:
        path = FIXTURES / "violations.py"
        source = path.read_text(encoding="utf-8")
        relpath = "tools/verify/fixtures/assertion_density/violations.py"
        violations = sensor.lint_source(relpath, source)
        self.assertTrue(
            {sensor.NASA05_ASSERTION_DENSITY, sensor.LOOP_BOUND, sensor.SPECIFIC_ERROR}
            <= _rules(violations)
        )
        lines = source.splitlines()
        for item in violations:
            self.assertEqual(item.path, relpath)
            self.assertGreaterEqual(item.line, 1)
            self.assertRegex(item.format(), r"^[^:]+:\d+: [A-Z0-9_]+: .+")
            self.assertIn(item.rule, item.format())
            self.assertTrue(lines[item.line - 1].strip())

        density = next(
            item
            for item in violations
            if item.rule == sensor.NASA05_ASSERTION_DENSITY and item.qualname == "add_error"
        )
        self.assertIn("def add_error", lines[density.line - 1])
        loop = next(item for item in violations if item.rule == sensor.LOOP_BOUND)
        self.assertIn("for record in records", lines[loop.line - 1])
        specific = [item for item in violations if item.rule == sensor.SPECIFIC_ERROR]
        specific_lines = {lines[item.line - 1].strip() for item in specific}
        self.assertTrue(any("except Exception" in line for line in specific_lines))
        self.assertTrue(any("raise Exception" in line for line in specific_lines))

    def test_fixtures_are_outside_the_production_scope(self) -> None:
        scoped = {path.relative_to(REPO).as_posix() for path in sensor.iter_scope_files(REPO)}
        self.assertNotIn("tools/verify/fixtures/assertion_density/violations.py", scoped)
        self.assertIn("tools/dispatcher/dispatch.py", scoped)
        self.assertIn("ingest/open311/poller.py", scoped)
        self.assertIn("ingest/ddot_gtfsrt/ddot_gtfsrt/sinks/kafka.py", scoped)
        self.assertIn("tools/ops_events/emit.py", scoped)
        self.assertIn(".github/scripts/ops_events.py", scoped)
        self.assertNotIn("tools/dispatcher/test_dispatch.py", scoped)


class RuleTests(unittest.TestCase):
    def test_two_meaningful_asserts_pass(self) -> None:
        source = (
            "def add(value):\n"
            "    assert value is not None, 'value required'\n"
            "    assert isinstance(value, int), 'value must be int'\n"
            "    return value + 1\n"
        )
        self.assertEqual(sensor.lint_source("t.py", source), [])

    def test_vacuous_asserts_do_not_count(self) -> None:
        source = "def vacuous(value):\n    assert True\n    assert 1 == 1\n    return value\n"
        violations = sensor.lint_source("t.py", source)
        self.assertEqual(_rules(violations), {sensor.NASA05_ASSERTION_DENSITY})

    def test_short_waiver_does_not_count(self) -> None:
        source = "def weak(value):\n    # assertion-waiver: later\n    return value\n"
        violations = sensor.lint_source("t.py", source)
        self.assertEqual(_rules(violations), {sensor.NASA05_ASSERTION_DENSITY})

    def test_specific_waiver_clears_density_only(self) -> None:
        source = (
            "def rename(topic):\n"
            "    # assertion-waiver: pure rename of an already validated topic string\n"
            "    return topic.replace('/', '_')\n"
        )
        self.assertEqual(sensor.lint_source("t.py", source), [])

    def test_nested_asserts_do_not_satisfy_the_parent(self) -> None:
        source = (
            "def outer(value):\n"
            "    def inner(item):\n"
            "        assert item is not None, 'item required'\n"
            "        assert isinstance(item, int), 'item must be int'\n"
            "        return item\n"
            "    return inner(value)\n"
        )
        violations = sensor.lint_source("t.py", source)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0].qualname, "outer")
        self.assertEqual(violations[0].rule, sensor.NASA05_ASSERTION_DENSITY)

    def test_lambda_is_not_a_function_for_density(self) -> None:
        source = (
            "def ordered(rows):\n"
            "    assert isinstance(rows, list), 'rows must be a list'\n"
            "    assert len(rows) <= MAX_ROWS, 'rows exceed the bound'\n"
            "    return sorted(rows, key=lambda row: row.get('id') or '')\n"
        )
        # The lambda is not linted. The function itself has two asserts and no loop.
        self.assertEqual(sensor.lint_source("t.py", source), [])

    def test_unbounded_external_loop_fails(self) -> None:
        source = (
            "def consume(records):\n"
            "    assert isinstance(records, list), 'records must be a list'\n"
            "    assert records is not None, 'records required'\n"
            "    for record in records:\n"
            "        assert isinstance(record, dict), 'record must be a mapping'\n"
        )
        violations = sensor.lint_source("t.py", source)
        self.assertEqual(_rules(violations), {sensor.LOOP_BOUND})

    def test_range_of_len_is_not_a_preset_bound(self) -> None:
        source = (
            "def index(records):\n"
            "    assert isinstance(records, list), 'records must be a list'\n"
            "    assert records is not None, 'records required'\n"
            "    for _ in range(len(records)):\n"
            "        pass\n"
        )
        self.assertIn(sensor.LOOP_BOUND, _rules(sensor.lint_source("t.py", source)))

    def test_range_of_cap_slice_tuple_and_preceding_assert_pass(self) -> None:
        samples = [
            "MAX_RECORDS = 10\n"
            "def capped(records):\n"
            "    assert isinstance(records, list), 'records must be a list'\n"
            "    assert len(records) <= MAX_RECORDS, 'batch exceeds bound'\n"
            "    for record in records[:MAX_RECORDS]:\n"
            "        assert isinstance(record, dict), 'record must be a mapping'\n",
            "def retries():\n"
            "    assert MAX_RETRIES >= 1, 'cap must be positive'\n"
            "    total = 0\n"
            "    for _ in range(MAX_RETRIES):\n"
            "        total += 1\n"
            "    assert total <= MAX_RETRIES, 'retries exceeded the cap'\n"
            "    return total\n",
            "def signals():\n"
            "    found = []\n"
            "    for name in ('SIGINT', 'SIGTERM'):\n"
            "        assert isinstance(name, str), 'signal name must be a string'\n"
            "        found.append(name)\n"
            "    assert len(found) == 2, 'fixed pair'\n"
            "    return found\n",
            "MAX_RECORDS = 10\n"
            "def bounded(records):\n"
            "    assert isinstance(records, list), 'records must be a list'\n"
            "    assert len(records) <= MAX_RECORDS, 'batch exceeds bound'\n"
            "    for record in records:\n"
            "        assert isinstance(record, dict), 'record must be a mapping'\n",
        ]
        for source in samples:
            violations = sensor.lint_source("t.py", source)
            self.assertEqual([item.format() for item in violations], [], source)

    def test_loop_comment_alone_is_not_a_bound(self) -> None:
        source = (
            "def consume(records):\n"
            "    assert isinstance(records, list), 'records must be a list'\n"
            "    assert records is not None, 'records required'\n"
            "    # loop-bound: 100\n"
            "    for record in records:\n"
            "        pass\n"
        )
        self.assertIn(sensor.LOOP_BOUND, _rules(sensor.lint_source("t.py", source)))

    def test_in_loop_raise_is_a_bound(self) -> None:
        source = (
            "class BoundError(ValueError):\n"
            "    pass\n"
            "def consume(records):\n"
            "    assert isinstance(records, list), 'records must be a list'\n"
            "    index = 0\n"
            "    for record in records:\n"
            "        if index >= MAX_RECORDS:\n"
            "            raise BoundError('batch exceeded the cap')\n"
            "        index += 1\n"
            "    assert index <= MAX_RECORDS, 'index exceeded the cap'\n"
        )
        self.assertEqual(sensor.lint_source("t.py", source), [])

    def test_specific_errors_pass_and_generic_ones_fail(self) -> None:
        good = (
            "def load(path):\n"
            "    assert isinstance(path, str) and path, 'path required'\n"
            "    assert not path.startswith('/'), 'path must be relative'\n"
            "    try:\n"
            "        text = open(path, encoding='utf-8').read()\n"
            "    except OSError as exc:\n"
            "        raise ValueError(str(exc)) from exc\n"
            "    assert isinstance(text, str), 'file must be text'\n"
            "    return text\n"
        )
        self.assertEqual(sensor.lint_source("t.py", good), [])
        generic = (
            "def load(path):\n"
            "    assert isinstance(path, str), 'path must be str'\n"
            "    assert path, 'path required'\n"
            "    raise Exception('nope')\n"
        )
        self.assertIn(sensor.SPECIFIC_ERROR, _rules(sensor.lint_source("t.py", generic)))
        bare = (
            "def load(path):\n"
            "    assert isinstance(path, str), 'path must be str'\n"
            "    assert path, 'path required'\n"
            "    try:\n"
            "        open(path, encoding='utf-8').read()\n"
            "    except:\n"
            "        return ''\n"
        )
        self.assertIn(sensor.SPECIFIC_ERROR, _rules(sensor.lint_source("t.py", bare)))

    def test_error_waiver_and_translated_exception(self) -> None:
        waived = (
            "def poll():\n"
            "    assert READY is True or READY is False, 'flag must be boolean'\n"
            "    assert STEP >= 1, 'step must be positive'\n"
            "    try:\n"
            "        work()\n"
            "    except Exception:  # error-waiver: poll loop logs and retries the original fault\n"
            "        return None\n"
        )
        self.assertEqual(sensor.lint_source("t.py", waived), [])
        translated = (
            "class FeedError(OSError):\n"
            "    pass\n"
            "def poll():\n"
            "    assert READY is True or READY is False, 'flag must be boolean'\n"
            "    assert STEP >= 1, 'step must be positive'\n"
            "    try:\n"
            "        work()\n"
            "    except Exception as exc:\n"
            "        raise FeedError('feed failed') from exc\n"
        )
        self.assertEqual(sensor.lint_source("t.py", translated), [])

    def test_baseline_exact_match_rejects_growth_and_staleness(self) -> None:
        live = sensor.lint_source(
            "pkg/mod.py",
            "def f(rows):\n"
            "    for row in rows:\n"
            "        row['n'] = 1\n",
        )
        baseline = {("pkg/mod.py", "f", sensor.NASA05_ASSERTION_DENSITY): 1}
        lines = {("pkg/mod.py", "f", sensor.NASA05_ASSERTION_DENSITY): 4}
        problems = sensor.compare_counts(live, baseline, lines, "baseline.txt")
        self.assertTrue(any(item.rule == sensor.LOOP_BOUND for item in problems))
        matched = {
            ("pkg/mod.py", "f", sensor.NASA05_ASSERTION_DENSITY): 1,
            ("pkg/mod.py", "f", sensor.LOOP_BOUND): 1,
        }
        self.assertEqual(
            sensor.compare_counts(live, matched, {key: 1 for key in matched}, "baseline.txt"),
            [],
        )
        stale = sensor.compare_counts(live, {**matched, ("pkg/mod.py", "gone", sensor.LOOP_BOUND): 2}, {**{key: 1 for key in matched}, ("pkg/mod.py", "gone", sensor.LOOP_BOUND): 9}, "baseline.txt")
        self.assertTrue(any(item.rule == sensor.BASELINE_STALE for item in stale))


class ScopeIntegrationTests(unittest.TestCase):
    def test_producers_and_pollers_have_no_violations(self) -> None:
        clean = [
            "ingest/ddot_gtfsrt/ddot_gtfsrt/sinks/kafka.py",
            "ingest/ddot_gtfsrt/ddot_gtfsrt/sinks/file.py",
            "ingest/ddot_gtfsrt/ddot_gtfsrt/sinks/stdout.py",
            "ingest/ddot_gtfsrt/ddot_gtfsrt/sinks/base.py",
            "ingest/ddot_gtfsrt/ddot_gtfsrt/sinks/__init__.py",
            "ingest/ddot_gtfsrt/ddot_gtfsrt/poller.py",
            "ingest/ddot_gtfsrt/ddot_gtfsrt/__main__.py",
            "ingest/open311/sinks/file.py",
            "ingest/open311/sinks/stdout.py",
            "ingest/open311/sinks/base.py",
            "ingest/open311/sinks/__init__.py",
            "ingest/open311/poller.py",
            "ingest/open311/__main__.py",
            "tools/dimensions/publish_gtfs_dims.py",
            "tools/ops_events/emit.py",
        ]
        for relpath in clean:
            violations = sensor.lint_file(REPO, REPO / relpath)
            self.assertEqual([item.format() for item in violations], [], relpath)

    def test_repo_matches_grandfather_baseline(self) -> None:
        problems, grandfathered = sensor.evaluate(REPO)
        self.assertEqual([item.format() for item in problems], [])
        self.assertGreater(grandfathered, 0)
        baseline, _lines = sensor.load_baseline(sensor.BASELINE_PATH)
        self.assertEqual(sensor.baseline_digest(baseline), sensor.BASELINE_SHA256)
        producer_rows = [key for key in baseline if key[0].startswith("ingest/") or key[0].endswith("publish_gtfs_dims.py") or key[0].endswith("ops_events/emit.py")]
        self.assertEqual(producer_rows, [])


if __name__ == "__main__":
    unittest.main()
