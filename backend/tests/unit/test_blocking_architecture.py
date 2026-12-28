from __future__ import annotations

import ast
from pathlib import Path


def test_messaging_repository_does_not_import_blocking_repository_at_module_level() -> None:
    repo_path = (
        Path(__file__).resolve().parents[2]
        / "app"
        / "modules"
        / "messaging"
        / "infrastructure"
        / "repository.py"
    )
    tree = ast.parse(repo_path.read_text(encoding="utf-8"))

    top_level_imports: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            top_level_imports.append(node.module)
        elif isinstance(node, ast.Import):
            top_level_imports.extend(alias.name for alias in node.names)

    assert "app.modules.blocking.infrastructure.repository" not in top_level_imports
    assert "app.modules.blocking.domain.ports" in top_level_imports
