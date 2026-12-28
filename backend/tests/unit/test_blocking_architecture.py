from __future__ import annotations

import ast
from pathlib import Path


def test_messaging_repository_does_not_import_blocking_repository_anywhere() -> None:
    repo_path = (
        Path(__file__).resolve().parents[2]
        / "app"
        / "modules"
        / "messaging"
        / "infrastructure"
        / "repository.py"
    )
    tree = ast.parse(repo_path.read_text(encoding="utf-8"))

    all_imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            all_imports.append(node.module)
        elif isinstance(node, ast.Import):
            all_imports.extend(alias.name for alias in node.names)

    assert "app.modules.blocking.infrastructure.repository" not in all_imports
    assert "app.modules.blocking.domain.ports" in all_imports


def test_messaging_service_imports_rate_limited_error_from_core() -> None:
    service_path = (
        Path(__file__).resolve().parents[2]
        / "app"
        / "modules"
        / "messaging"
        / "application"
        / "service.py"
    )
    tree = ast.parse(service_path.read_text(encoding="utf-8"))

    imported_from_accounts_errors: list[str] = []
    imported_from_core_errors: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "app.modules.accounts.domain.errors":
            imported_from_accounts_errors.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module == "app.core.errors":
            imported_from_core_errors.extend(alias.name for alias in node.names)

    assert "RateLimitedError" not in imported_from_accounts_errors
    assert "RateLimitedError" in imported_from_core_errors
