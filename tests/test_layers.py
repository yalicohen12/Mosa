"""Layer contract (ADR 019): Controller -> Service -> Repository, checked on every test run.

A plain AST scan instead of a linter dependency: it runs in the existing pytest job, covers lazy imports inside
functions, and the rules sit next to their reasons. app/container.py is the composition root and may import anything;
the engine's own boundary is tracked separately (#243)."""
import ast
import sys
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app"

# data-layer modules that do I/O (network, files, caches); only repositories may call them
DATA_IO = ("app.data.service", "app.data.prices", "app.data.macro", "app.data.beta", "app.data.edgar", "app.data.cache",
           "app.data.peers")
WEB = ("fastapi", "starlette")

RULES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    # layer: (forbidden prefixes, allowed exceptions)
    "api": (("app.data", "numpy", "pandas", "scipy", "yfinance", "httpx", "sqlite3", "app.core.db"), ("app.data.errors",)),
    "services": (WEB + ("app.api", "app.container", "sqlite3", "httpx", "yfinance", "app.core.db") + DATA_IO, ()),
    "repositories": (WEB + ("app.api", "app.services", "app.container"), ()),
    "core": (WEB[1:] + ("app.api", "app.services", "app.repositories", "app.container"), ()),
}


def _imports(path: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(), filename=str(path))
    out: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [(node.lineno, a.name) for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            out.append((node.lineno, node.module))
            out += [(node.lineno, f"{node.module}.{a.name}") for a in node.names]
    return out


def _hits(name: str, prefixes: tuple[str, ...]) -> bool:
    return any(name == p or name.startswith(p + ".") for p in prefixes)


def violations(layer: str) -> list[str]:
    forbidden, allowed = RULES[layer]
    found = []
    for path in sorted((APP / layer).rglob("*.py")):
        for line, name in _imports(path):
            if _hits(name, forbidden) and not _hits(name, allowed):
                found.append(f"{path.relative_to(APP.parent)}:{line} imports {name}")
    return sorted(set(found))


@pytest.mark.parametrize("layer", sorted(RULES))
def test_layer_contract(layer):
    assert violations(layer) == []


def test_contract_catches_a_violation(tmp_path, monkeypatch):
    fake = tmp_path / "app"
    (fake / "services").mkdir(parents=True)
    (fake / "services" / "bad.py").write_text("from fastapi import HTTPException\nfrom app.data import prices\n")
    monkeypatch.setattr(sys.modules[__name__], "APP", fake)
    assert violations("services") == ["app/services/bad.py:1 imports fastapi", "app/services/bad.py:1 imports fastapi.HTTPException",
                                      "app/services/bad.py:2 imports app.data.prices"]
