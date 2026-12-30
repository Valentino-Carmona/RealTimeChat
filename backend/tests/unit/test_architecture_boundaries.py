from __future__ import annotations

import ast
from pathlib import Path

MODULES_ROOT = Path(__file__).resolve().parent.parent.parent / "app" / "modules"


def _imported_modules(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            imports.append(node.module)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
    return imports


def test_domain_layer_stays_pure() -> None:
    violations: list[str] = []
    for module_dir in MODULES_ROOT.iterdir():
        domain_dir = module_dir / "domain"
        if not domain_dir.is_dir():
            continue
        for py_file in domain_dir.rglob("*.py"):
            for imported in _imported_modules(py_file):
                if (
                    imported.startswith("fastapi")
                    or imported.startswith("sqlalchemy")
                    or ".infrastructure." in imported
                    or ".api." in imported
                    or imported.endswith(".infrastructure")
                    or imported.endswith(".api")
                ):
                    violations.append(f"{py_file.name}: imports {imported}")
    assert not violations, f"Domain layer violations: {violations}"


def test_application_does_not_import_api() -> None:
    violations: list[str] = []
    for module_dir in MODULES_ROOT.iterdir():
        app_dir = module_dir / "application"
        if not app_dir.is_dir():
            continue
        for py_file in app_dir.rglob("*.py"):
            for imported in _imported_modules(py_file):
                if ".api." in imported or imported.endswith(".api"):
                    violations.append(f"{py_file.relative_to(MODULES_ROOT)}: imports {imported}")
    assert not violations, f"Application->API violations: {violations}"


def test_infrastructure_does_not_import_application() -> None:
    violations: list[str] = []
    for module_dir in MODULES_ROOT.iterdir():
        infra_dir = module_dir / "infrastructure"
        if not infra_dir.is_dir():
            continue
        for py_file in infra_dir.rglob("*.py"):
            for imported in _imported_modules(py_file):
                if ".application." in imported or imported.endswith(".application"):
                    violations.append(f"{py_file.relative_to(MODULES_ROOT)}: imports {imported}")
    assert not violations, f"Infrastructure->Application violations: {violations}"


def test_module_dependency_graph_is_acyclic() -> None:
    module_names = {d.name for d in MODULES_ROOT.iterdir() if d.is_dir()}
    graph: dict[str, set[str]] = {name: set() for name in module_names}
    prefix = "app.modules."
    for mod in module_names:
        for py_file in (MODULES_ROOT / mod).rglob("*.py"):
            for imported in _imported_modules(py_file):
                if imported.startswith(prefix):
                    target = imported[len(prefix) :].split(".", 1)[0]
                    if target in module_names and target != mod:
                        graph[mod].add(target)

    visited: set[str] = set()
    in_stack: set[str] = set()
    cycles: list[list[str]] = []

    def _dfs(node: str, path: list[str]) -> None:
        visited.add(node)
        in_stack.add(node)
        for neighbor in sorted(graph[node]):
            if neighbor in in_stack:
                cycle_start = path.index(neighbor)
                cycles.append([*path[cycle_start:], neighbor])
            elif neighbor not in visited:
                _dfs(neighbor, [*path, neighbor])
        in_stack.remove(node)

    for mod in sorted(module_names):
        if mod not in visited:
            _dfs(mod, [mod])

    assert not cycles, f"Module dependency cycles detected: {cycles}"
