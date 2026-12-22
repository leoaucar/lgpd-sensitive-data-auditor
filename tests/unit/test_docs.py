"""The documentation covers all the code, and its links work (R16)."""

import ast
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GUIDE = (ROOT / "docs" / "code-guide.md").read_text(encoding="utf-8")
READMES = ["README.en.md", "README.pt.md"]
PAGES = ["README.md", *READMES, "DATA_NOTICE.md", "docs/architecture.md", "docs/code-guide.md"]
PAGES += [f"docs/learning/{name}.md" for name in ("day1", "day2", "review-questions")]


def defined_names(path: Path) -> set[str]:
    """Return every class and function in a file, except special methods such as __init__."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    kinds = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    names = {node.name for node in ast.walk(tree) if isinstance(node, kinds)}
    return {name for name in names if not name.startswith("__")}


def test_the_code_guide_covers_every_class_and_function() -> None:
    documented = set(re.findall(r"`(?:\w+\.)?(\w+)`", GUIDE))
    files = [*(ROOT / "src").rglob("*.py"), *(ROOT / "scripts").rglob("*.py")]
    assert len(files) > 10
    missing = {f"{p.name}: {n}" for p in files for n in defined_names(p) if n not in documented}
    assert missing == set()


def test_the_code_guide_names_every_test_file() -> None:
    files = [p for p in (ROOT / "tests").rglob("test_*.py")]
    assert [p.name for p in files if f"{p.parent.name}/{p.name}" not in GUIDE] == []


@pytest.mark.parametrize("page", PAGES)
def test_links_between_files_work(page: str) -> None:
    text = (ROOT / page).read_text(encoding="utf-8")
    targets = re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", text) + re.findall(r'src="([^"]+)"', text)
    local = [target for target in targets if not target.startswith("http")]
    assert [t for t in local if not (ROOT / page).parent.joinpath(t).exists()] == []


def test_every_review_point_has_a_question_that_links_to_it() -> None:
    """The links hold line numbers, so this fails when code above a point moves it."""
    page = ROOT / "docs" / "learning" / "review-questions.md"
    links = re.findall(r"\]\(\.\./\.\./([^)#]+)#L(\d+)\)", page.read_text(encoding="utf-8"))
    done = subprocess.run(
        ["git", "grep", "-nE", "(#|--) REVIEW:", "--", ".", ":!tests", ":!*.md"],
        cwd=ROOT,
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    marked = [tuple(line.split(":", 2)[:2]) for line in done.stdout.splitlines()]
    assert len(marked) > 50
    assert sorted(links) == sorted(marked)


def test_both_readmes_have_the_same_commands_links_and_scores() -> None:
    """A change to one language must not be forgotten in the other."""
    shared = [
        r"```(?:bash|ini)\n.*?```",
        r"`uv run [^`]+`",
        r"\]\(((?!README)[^)]+)\)",
        r"\b\d+/\d+\b",
    ]
    english, portuguese = ((ROOT / name).read_text(encoding="utf-8") for name in READMES)
    for pattern in shared:
        found = re.findall(pattern, english, re.DOTALL)
        assert found and found == re.findall(pattern, portuguese, re.DOTALL)


def test_the_architecture_names_tests_that_exist() -> None:
    page = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
    code = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "tests").rglob("*.py"))
    names = re.findall(r"`(test_\w+)`", page)
    assert names
    assert [name for name in names if f"def {name}(" not in code] == []
