#!/usr/bin/env python3
"""NASA Power-of-10 assertion-density sensor for agent-touched Python.

Turns review advice from Ben O'Mahony's "Hardening Codebases for Agentic
Engineering" into a check agents cannot talk past. Three rules, stdlib only:

* ``NASA05_ASSERTION_DENSITY`` — every function has at least two meaningful
  runtime ``assert`` statements, or an ``# assertion-waiver: <reason>`` comment
  in that function (reason at least 24 characters, not a placeholder).
* ``LOOP_BOUND`` — a ``for`` / ``async for`` over external data has a preset
  upper bound: ``range`` of a positive cap, a slice capped by a positive
  integer or ``UPPER_SNAKE`` name, a fixed literal collection, an immediately
  preceding bound ``assert``, or a bound ``assert`` / stopping ``if`` inside
  the loop.
* ``SPECIFIC_ERROR`` — failures raise a specific exception. ``raise Exception``
  / ``raise BaseException``, a bare ``except:``, and ``except Exception`` are
  violations unless the handler raises a specific type or carries
  ``# error-waiver: <reason>``.

Scope is the repo's producers, pollers, dispatcher, and gardener scripts
(see ``SCOPE``). Lambdas are expressions and are not functions for NASA05.
Vacuous asserts (``assert True``, ``assert 1 == 1``) do not count.

Existing dispatcher and gardener violations are grandfathered in
``assertion_density_baseline.txt``. The grandfather set must match the code
exactly, and its canonical hash must equal ``BASELINE_SHA256``. Adding a row
without that pin fails the gate. Producers and pollers are not grandfathered;
they have to satisfy the rules.
"""

from __future__ import annotations

import ast
import hashlib
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINE_PATH = Path(__file__).resolve().parent / "assertion_density_baseline.txt"

# Pinned hash of the grandfather rows (not the comment header). Growing the
# file fails until this constant changes in the same diff as the row.
BASELINE_SHA256 = "01a2ff25311f9c7708d7adeba4cf523791b2b9f2c8f625c0b6c07dbea4ae53eb"

MIN_ASSERTIONS = 2
MIN_WAIVER_REASON = 24
GENERIC_EXCEPTIONS = frozenset({"Exception", "BaseException"})
VACUOUS_REASONS = frozenset(
    {
        "todo",
        "fixme",
        "later",
        "wip",
        "na",
        "n/a",
        "none",
        "temporary",
        "legacy",
        "because",
        "waiver",
        "tbd",
        "xxx",
        "hack",
    }
)

NASA05_ASSERTION_DENSITY = "NASA05_ASSERTION_DENSITY"
LOOP_BOUND = "LOOP_BOUND"
SPECIFIC_ERROR = "SPECIFIC_ERROR"
BASELINE_PIN = "BASELINE_PIN"
BASELINE_STALE = "BASELINE_STALE"
PARSE_ERROR = "PARSE_ERROR"
CODE_RULES = frozenset({NASA05_ASSERTION_DENSITY, LOOP_BOUND, SPECIFIC_ERROR})

# Relative posix paths or directories. Tests and this tool's fixtures are out.
SCOPE = (
    "ingest/ddot_gtfsrt/ddot_gtfsrt/sinks",
    "ingest/open311/sinks",
    "ingest/ddot_gtfsrt/ddot_gtfsrt/poller.py",
    "ingest/ddot_gtfsrt/ddot_gtfsrt/__main__.py",
    "ingest/open311/poller.py",
    "ingest/open311/__main__.py",
    "tools/dimensions/publish_gtfs_dims.py",
    "tools/ops_events",
    "tools/dispatcher/dispatch.py",
    ".github/scripts/ops_events.py",
)


@dataclass(frozen=True)
class Violation:
    path: str
    line: int
    rule: str
    message: str
    qualname: str

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.path, self.qualname, self.rule)

    def format(self) -> str:
        return f"{self.path}:{self.line}: {self.rule}: {self.message}"


def iter_scope_files(root: Path) -> list[Path]:
    """Return in-scope Python files, relative to ``root``, sorted, de-duplicated."""
    found: set[Path] = set()
    for entry in SCOPE:
        candidate = root / entry
        if candidate.is_file() and candidate.suffix == ".py":
            found.add(candidate)
            continue
        if not candidate.is_dir():
            continue
        for path in candidate.rglob("*.py"):
            if not path.is_file():
                continue
            if _is_test_path(path):
                continue
            found.add(path)
    return sorted(found)


def _is_test_path(path: Path) -> bool:
    if path.name.startswith("test_") or path.name.endswith("_test.py"):
        return True
    return "tests" in path.parts or "__pycache__" in path.parts


def lint_source(relpath: str, source: str) -> list[Violation]:
    """Lint one module. ``relpath`` is the posix path printed in failures."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        line = exc.lineno or 1
        return [
            Violation(
                relpath,
                line,
                PARSE_ERROR,
                f"module does not parse ({exc.msg}); the sensor cannot see its invariants",
                "<module>",
            )
        ]
    lines = source.splitlines()
    parents = _parent_map(tree)
    violations: list[Violation] = []
    for qualname, node in _functions(tree):
        violations.extend(_lint_function(relpath, qualname, node, lines, parents))
    return violations


def lint_file(root: Path, path: Path) -> list[Violation]:
    relpath = path.relative_to(root).as_posix()
    source = path.read_text(encoding="utf-8")
    return lint_source(relpath, source)


def scan_repo(root: Path) -> list[Violation]:
    violations: list[Violation] = []
    for path in iter_scope_files(root):
        violations.extend(lint_file(root, path))
    return violations


def group_counts(violations: list[Violation]) -> dict[tuple[str, str, str], int]:
    counts: dict[tuple[str, str, str], int] = {}
    for violation in violations:
        if violation.rule not in CODE_RULES:
            continue
        counts[violation.key] = counts.get(violation.key, 0) + 1
    return counts


def canonical_baseline(entries: dict[tuple[str, str, str], int]) -> str:
    lines = [
        f"{path}\t{qualname}\t{rule}\t{count}"
        for (path, qualname, rule), count in sorted(entries.items())
    ]
    if not lines:
        return ""
    return "\n".join(lines) + "\n"


def baseline_digest(entries: dict[tuple[str, str, str], int]) -> str:
    return hashlib.sha256(canonical_baseline(entries).encode("utf-8")).hexdigest()


def load_baseline(path: Path) -> tuple[dict[tuple[str, str, str], int], dict[tuple[str, str, str], int]]:
    """Return (counts, source-line-by-key). Raises ``ValueError`` on a bad row."""
    counts: dict[tuple[str, str, str], int] = {}
    lines_by_key: dict[tuple[str, str, str], int] = {}
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    for lineno, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = raw.split("\t")
        if len(parts) != 4:
            raise ValueError(f"{path.as_posix()}:{lineno}: baseline row must be path, qualname, rule, count")
        relpath, qualname, rule, count_text = parts
        if rule not in CODE_RULES:
            raise ValueError(f"{path.as_posix()}:{lineno}: unknown rule {rule}")
        if ".." in Path(relpath).parts or relpath.startswith("/"):
            raise ValueError(f"{path.as_posix()}:{lineno}: baseline path must be relative")
        try:
            count = int(count_text)
        except ValueError as exc:
            raise ValueError(f"{path.as_posix()}:{lineno}: count is not an integer") from exc
        if count < 1:
            raise ValueError(f"{path.as_posix()}:{lineno}: count must be >= 1")
        key = (relpath, qualname, rule)
        if key in counts:
            raise ValueError(f"{path.as_posix()}:{lineno}: duplicate baseline key {relpath} {qualname} {rule}")
        counts[key] = count
        lines_by_key[key] = lineno
    return counts, lines_by_key


def compare_counts(
    live: list[Violation],
    baseline: dict[tuple[str, str, str], int],
    baseline_lines: dict[tuple[str, str, str], int],
    baseline_relpath: str,
) -> list[Violation]:
    """Exact match. New violations and stale grandfather rows both fail."""
    grouped: dict[tuple[str, str, str], list[Violation]] = {}
    for violation in live:
        if violation.rule not in CODE_RULES:
            grouped.setdefault(violation.key, []).append(violation)
            continue
        grouped.setdefault(violation.key, []).append(violation)
    problems: list[Violation] = []
    live_counts = group_counts(live)
    for key, violations in grouped.items():
        if key[2] not in CODE_RULES:
            problems.extend(violations)
            continue
        allowed = baseline.get(key, 0)
        if len(violations) != allowed:
            if allowed == 0:
                problems.extend(violations)
            else:
                problems.extend(violations)
                problems.append(
                    Violation(
                        baseline_relpath,
                        baseline_lines.get(key, 1),
                        BASELINE_STALE,
                        (
                            f"{key[0]} {key[1]} {key[2]} grandfather count is {allowed} "
                            f"but the code has {len(violations)}; keep the file an exact "
                            "match and refresh BASELINE_SHA256 when paying debt down"
                        ),
                        key[1],
                    )
                )
    for key, allowed in baseline.items():
        if key in live_counts:
            continue
        problems.append(
            Violation(
                baseline_relpath,
                baseline_lines.get(key, 1),
                BASELINE_STALE,
                (
                    f"{key[0]} {key[1]} {key[2]} is grandfathered at {allowed} "
                    "but the code no longer has that violation; delete the row "
                    "and refresh BASELINE_SHA256"
                ),
                key[1],
            )
        )
    return problems


def _functions(tree: ast.AST) -> list[tuple[str, ast.AST]]:
    found: list[tuple[str, ast.AST]] = []

    def walk(node: ast.AST, stack: list[str]) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                walk(child, stack + [child.name])
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found.append((".".join(stack + [child.name]), child))
                walk(child, stack + [child.name])
            else:
                walk(child, stack)

    walk(tree, [])
    return found


def _parent_map(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    return parents


def _lint_function(
    relpath: str,
    qualname: str,
    node: ast.AST,
    lines: list[str],
    parents: dict[ast.AST, ast.AST],
) -> list[Violation]:
    assert isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    owned_lines = _owned_source_lines(node, lines)
    waiver = _waiver_reason(owned_lines, "assertion-waiver")
    violations: list[Violation] = []
    if waiver is None:
        count = _meaningful_assert_count(node)
        if count < MIN_ASSERTIONS:
            violations.append(
                Violation(
                    relpath,
                    node.lineno,
                    NASA05_ASSERTION_DENSITY,
                    (
                        f"function {qualname} has {count} meaningful runtime assertions "
                        f"(minimum {MIN_ASSERTIONS}); an agent can ship a broken invariant. "
                        "Add runtime asserts, or `# assertion-waiver: <reason>` of at least "
                        f"{MIN_WAIVER_REASON} characters inside this function"
                    ),
                    qualname,
                )
            )
    elif not _reason_ok(waiver):
        violations.append(
            Violation(
                relpath,
                node.lineno,
                NASA05_ASSERTION_DENSITY,
                (
                    f"function {qualname} assertion-waiver is empty or a placeholder; "
                    f"write a specific reason of at least {MIN_WAIVER_REASON} characters"
                ),
                qualname,
            )
        )
    for loop in _owned_loops(node):
        if _loop_is_bounded(loop, parents):
            continue
        violations.append(
            Violation(
                relpath,
                loop.lineno,
                LOOP_BOUND,
                (
                    f"function {qualname} loops over external data with no preset upper bound; "
                    "a large feed or API page can hang this process. Cap it with range(CAP), "
                    "seq[:CAP], an immediately preceding `assert len(...) <= CAP`, or a bound "
                    "assert / raise inside the loop (CAP is a positive integer or UPPER_SNAKE name)"
                ),
                qualname,
            )
        )
    for problem in _error_problems(node, lines):
        violations.append(
            Violation(
                relpath,
                problem[0],
                SPECIFIC_ERROR,
                f"function {qualname} {problem[1]}",
                qualname,
            )
        )
    return violations


def _owned_source_lines(node: ast.AST, lines: list[str]) -> list[str]:
    """Source lines of ``node`` excluding nested function and class bodies."""
    start = node.lineno
    end = node.end_lineno or node.lineno
    blocked: list[tuple[int, int]] = []
    for child in ast.walk(node):
        if child is node:
            continue
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            blocked.append((child.lineno, child.end_lineno or child.lineno))
    owned: list[str] = []
    for lineno in range(start, end + 1):
        if any(a <= lineno <= b for a, b in blocked):
            continue
        if 1 <= lineno <= len(lines):
            owned.append(lines[lineno - 1])
    return owned


def _waiver_reason(owned_lines: list[str], token: str) -> str | None:
    needle = f"{token}:"
    for line in owned_lines:
        if needle not in line:
            continue
        reason = line.split(needle, 1)[1].strip()
        return reason
    return None


def _reason_ok(reason: str) -> bool:
    text = reason.strip().rstrip(".").strip()
    if len(text) < MIN_WAIVER_REASON:
        return False
    if text.lower() in VACUOUS_REASONS:
        return False
    return True


def _meaningful_assert_count(node: ast.AST) -> int:
    count = 0
    for child in _walk_owned(node):
        if isinstance(child, ast.Assert) and _is_meaningful_assert(child.test):
            count += 1
    return count


def _is_meaningful_assert(test: ast.AST) -> bool:
    return not _is_constant_expr(test)


def _is_constant_expr(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.UnaryOp):
        return _is_constant_expr(node.operand)
    if isinstance(node, ast.BoolOp):
        return all(_is_constant_expr(value) for value in node.values)
    if isinstance(node, ast.Compare):
        return _is_constant_expr(node.left) and all(_is_constant_expr(item) for item in node.comparators)
    return False


def _owned_loops(node: ast.AST) -> list[ast.AST]:
    loops: list[ast.AST] = []
    for child in _walk_owned(node):
        if isinstance(child, (ast.For, ast.AsyncFor)):
            loops.append(child)
    return loops


def _walk_owned(node: ast.AST) -> list[ast.AST]:
    """Nodes in ``node`` excluding nested functions and classes."""
    owned: list[ast.AST] = []

    def walk(current: ast.AST, skip_root: bool) -> None:
        iterator = current.body if skip_root and hasattr(current, "body") else [current]
        # For the function root, walk its body statements. For other nodes, walk themselves.
        if skip_root and hasattr(current, "body"):
            statements = list(current.body)
            if hasattr(current, "orelse"):
                statements.extend(current.orelse)
            for stmt in statements:
                walk(stmt, False)
            return
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        owned.append(current)
        for child in ast.iter_child_nodes(current):
            walk(child, False)

    walk(node, True)
    return owned


def _loop_is_bounded(loop: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    assert isinstance(loop, (ast.For, ast.AsyncFor))
    if _iter_is_bounded(loop.iter):
        return True
    if _preceded_by_bound_assert(loop, parents):
        return True
    return _loop_body_has_bound(loop)


def _iter_is_bounded(iterator: ast.AST) -> bool:
    if isinstance(iterator, ast.Call) and _call_name(iterator.func) == "range":
        return _range_stop_is_cap(iterator)
    if isinstance(iterator, ast.Subscript):
        slice_node = iterator.slice
        return isinstance(slice_node, ast.Slice) and slice_node.upper is not None and _is_cap(slice_node.upper)
    if isinstance(iterator, (ast.List, ast.Tuple, ast.Set)):
        return not any(isinstance(elt, ast.Starred) for elt in iterator.elts)
    if isinstance(iterator, ast.Dict):
        return not any(key is None for key in iterator.keys)
    if isinstance(iterator, ast.Constant) and isinstance(iterator.value, (str, bytes, tuple)):
        return True
    return False


def _range_stop_is_cap(call: ast.Call) -> bool:
    if not call.args:
        return False
    stop = call.args[0] if len(call.args) == 1 else call.args[1]
    return _is_cap(stop)


def _call_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _is_cap(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant) and type(node.value) is int and node.value >= 1:
        return True
    if isinstance(node, ast.Name) and _is_upper_name(node.id):
        return True
    if isinstance(node, ast.Attribute) and _is_upper_name(node.attr):
        return True
    return False


def _is_upper_name(name: str) -> bool:
    return len(name) >= 2 and name.isupper()


def _is_measured(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant) or _is_cap(node):
        return False
    return isinstance(node, (ast.Name, ast.Call, ast.Attribute, ast.Subscript, ast.BinOp))


def _compare_is_bound(node: ast.AST) -> bool:
    if isinstance(node, ast.BoolOp):
        return any(_compare_is_bound(value) for value in node.values)
    if not isinstance(node, ast.Compare) or _is_constant_expr(node):
        return False
    sides = [node.left, *node.comparators]
    return any(_is_cap(side) for side in sides) and any(_is_measured(side) for side in sides)


def _preceded_by_bound_assert(loop: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    parent = parents.get(loop)
    if parent is None:
        return False
    for body_name in ("body", "orelse"):
        body = getattr(parent, body_name, None)
        if not body or loop not in body:
            continue
        index = body.index(loop)
        if index == 0:
            return False
        previous = body[index - 1]
        return isinstance(previous, ast.Assert) and _compare_is_bound(previous.test)
    return False


def _loop_body_has_bound(loop: ast.AST) -> bool:
    assert isinstance(loop, (ast.For, ast.AsyncFor))
    for stmt in loop.body:
        if isinstance(stmt, ast.Assert) and _compare_is_bound(stmt.test):
            return True
        if isinstance(stmt, ast.If) and _compare_is_bound(stmt.test):
            if any(isinstance(inner, (ast.Raise, ast.Break, ast.Return)) for inner in stmt.body):
                return True
    return False


def _error_problems(node: ast.AST, lines: list[str]) -> list[tuple[int, str]]:
    problems: list[tuple[int, str]] = []
    for child in _walk_owned(node):
        if isinstance(child, ast.Raise) and _raise_is_generic(child):
            problems.append(
                (
                    child.lineno,
                    "raises generic Exception; distinct faults become one undifferentiated error. "
                    "Raise a specific exception type",
                )
            )
        if isinstance(child, ast.ExceptHandler) and _handler_is_generic(child):
            handler_lines = _span_lines(child, lines)
            reason = _waiver_reason(handler_lines, "error-waiver")
            if reason is not None and _reason_ok(reason):
                continue
            if _handler_raises_specific(child):
                continue
            if reason is not None:
                detail = "error-waiver is empty or a placeholder"
            else:
                detail = (
                    "catches Exception or uses a bare except, which swallows distinct faults. "
                    "Catch a specific type, raise a specific error, or add "
                    "`# error-waiver: <reason>` on the handler"
                )
            problems.append((child.lineno, detail))
    return problems


def _span_lines(node: ast.AST, lines: list[str]) -> list[str]:
    start = node.lineno
    end = node.end_lineno or node.lineno
    return [lines[i - 1] for i in range(start, end + 1) if 1 <= i <= len(lines)]


def _raise_is_generic(node: ast.Raise) -> bool:
    if node.exc is None:
        return False
    name = _expr_name(node.exc)
    return name in GENERIC_EXCEPTIONS


def _expr_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Call):
        return _call_name(node.func)
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _handler_is_generic(handler: ast.ExceptHandler) -> bool:
    if handler.type is None:
        return True
    return any(name in GENERIC_EXCEPTIONS for name in _exception_names(handler.type))


def _exception_names(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Attribute):
        return [node.attr]
    if isinstance(node, ast.Tuple):
        names: list[str] = []
        for elt in node.elts:
            names.extend(_exception_names(elt))
        return names
    return []


def _handler_raises_specific(handler: ast.ExceptHandler) -> bool:
    for child in ast.walk(handler):
        if isinstance(child, ast.Raise) and child.exc is not None and not _raise_is_generic(child):
            return True
    return False


def write_baseline(root: Path, path: Path) -> str:
    counts = group_counts(scan_repo(root))
    header = (
        "# Grandfathered Power-of-10 violations (path, qualname, rule, count).\n"
        "# Do not add rows. Pay debt down by fixing code, deleting rows, and\n"
        "# updating BASELINE_SHA256 in tools/verify/check_assertion_density.py.\n"
        "# Producers and pollers are expected to contribute zero rows.\n"
    )
    body = canonical_baseline(counts)
    path.write_text(header + body, encoding="utf-8")
    return baseline_digest(counts)


def evaluate(root: Path) -> tuple[list[Violation], int]:
    """Return (problems, grandfathered_count). Problems include pin and code failures."""
    live = scan_repo(root)
    try:
        baseline, baseline_lines = load_baseline(BASELINE_PATH)
    except ValueError as exc:
        return [Violation(BASELINE_PATH.name, 1, BASELINE_PIN, str(exc), "<baseline>")], 0
    problems: list[Violation] = []
    digest = baseline_digest(baseline)
    if digest != BASELINE_SHA256:
        problems.append(
            Violation(
                "tools/verify/assertion_density_baseline.txt",
                1,
                BASELINE_PIN,
                (
                    f"grandfather hash {digest} does not match pinned BASELINE_SHA256 "
                    f"{BASELINE_SHA256}; do not add rows to silence a new violation"
                ),
                "<baseline>",
            )
        )
    baseline_relpath = "tools/verify/assertion_density_baseline.txt"
    problems.extend(compare_counts(live, baseline, baseline_lines, baseline_relpath))
    grandfathered = sum(baseline.values())
    return problems, grandfathered


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    assert all(isinstance(arg, str) for arg in args), "arguments must be strings"
    assert ROOT.is_dir(), "repo root must exist"
    if "--write-baseline" in args:
        digest = write_baseline(ROOT, BASELINE_PATH)
        print(f"WROTE {BASELINE_PATH.relative_to(ROOT).as_posix()}")
        print(f"BASELINE_SHA256={digest}")
        return 0
    problems, grandfathered = evaluate(ROOT)
    files = iter_scope_files(ROOT)
    if problems:
        for problem in problems:
            print(f"FAIL {problem.format()}")
        print(
            f"FAIL assertion-density: {len(problems)} problem(s) "
            f"across {len(files)} scoped files"
        )
        return 1
    print(
        "PASS assertion-density: "
        f"scanned {len(files)} files, 0 new violations "
        f"(grandfathered {grandfathered} on dispatcher and gardener scripts)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
