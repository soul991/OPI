"""Prevent unfrozen host-local dates from entering test fixtures and assertions."""

import ast
from pathlib import Path


def unfrozen_today_lines(source):
    tree = ast.parse(source)
    imports = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports[alias.asname or alias.name] = alias.name
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                imports[alias.asname or alias.name] = f"{node.module}.{alias.name}"

    def qualified(node):
        name = ast.unparse(node)
        root, dot, rest = name.partition(".")
        return imports.get(root, root) + dot + rest

    def freezes_clock(expr):
        return isinstance(expr, ast.Call) and qualified(expr.func) in {
            "freezegun.freeze_time", "time_machine.travel",
        }

    frozen = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            active = any(freezes_clock(expr) for expr in node.decorator_list)
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            active = any(freezes_clock(item.context_expr) for item in node.items)
        else:
            continue
        if active:
            for statement in node.body:
                frozen.update(ast.walk(statement))

    return sorted(node.lineno for node in ast.walk(tree)
                  if isinstance(node, ast.Call) and node not in frozen
                  and qualified(node.func) == "datetime.date.today")


def test_no_unfrozen_host_date_in_tests():
    root = Path(__file__).resolve().parent
    hits = [f"{path.relative_to(root)}:{line}" for path in sorted(root.rglob("*.py"))
            for line in unfrozen_today_lines(path.read_text(encoding="utf-8"))]
    assert not hits, f"Use an explicit date, the IST fixture or a frozen clock: {hits}"


def test_clock_guard_checks_aliases_and_freeze_scope():
    source = """\
import datetime as dt
from datetime import date as day
from time_machine import travel as freeze

@freeze("2026-12-04")
def frozen():
    return dt.date.today()

def partly_frozen():
    with freeze("2026-12-04"):
        day.today()
    return day.today(), dt.date.today()
"""
    assert unfrozen_today_lines(source) == [12, 12]
