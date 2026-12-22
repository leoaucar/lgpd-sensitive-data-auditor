"""Only the adapters may import platform code (constitution, rule 7; R14)."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN = ("databricks", "google.cloud", "google.genai")
ADAPTERS = "src/auditor/adapters/"
# REVIEW: every exception must also be named in the spec's plan.md.
EXCEPTIONS = {"src/auditor/ingest/upload.py", "scripts/platform_check.py"}


def imported_names(source: str) -> set[str]:
    """Return every module a file imports, at any depth in the code."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            # `from google import cloud` must count as google.cloud, so keep both parts.
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def forbidden_imports(root: Path) -> list[str]:
    """List each platform import outside the adapters, as `file: module`."""
    problems = []
    for folder in ("src", "scripts"):
        for path in sorted((root / folder).rglob("*.py")):
            relative = path.relative_to(root).as_posix()
            if relative.startswith(ADAPTERS) or relative in EXCEPTIONS:
                continue
            for name in sorted(imported_names(path.read_text(encoding="utf-8"))):
                if any(name == module or name.startswith(f"{module}.") for module in FORBIDDEN):
                    problems.append(f"{relative}: {name}")
    return problems


def test_only_adapters_import_platform_code() -> None:
    assert (ROOT / "src/auditor/core/models.py").is_file(), "the scan is looking in the wrong place"
    assert forbidden_imports(ROOT) == []


@pytest.mark.parametrize(
    "line",
    [
        "import databricks.sdk",
        "from databricks.sdk import WorkspaceClient",
        "from google.cloud import storage",
        "from google import cloud",
        "from google import genai",
        "from google.genai import types",
        "def f():\n    import databricks",
    ],
)
def test_a_forbidden_import_is_caught(tmp_path: Path, line: str) -> None:
    core = tmp_path / "src/auditor/core"
    adapters = tmp_path / "src/auditor/adapters"
    for folder in (core, adapters):
        folder.mkdir(parents=True)
        (folder / "module.py").write_text(line, encoding="utf-8")
    problems = forbidden_imports(tmp_path)
    assert len(problems) == 1
    assert problems[0].startswith("src/auditor/core/module.py: ")
