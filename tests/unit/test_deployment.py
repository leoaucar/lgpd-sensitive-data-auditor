"""The weekly job and workflow: what they contain, and what they refuse (V12 to V14, in part)."""

import base64
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import yaml

from auditor import job
from auditor.adapters.databricks import job as adapter
from auditor.config import ROOT, Settings

WORKFLOW = ROOT / ".github" / "workflows" / "inspection.yml"
CLIENT_ID = "00000000-0000-0000-0000-000000000000"


def read(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def wheel(tmp_path_factory: pytest.TempPathFactory) -> zipfile.ZipFile:
    folder = tmp_path_factory.mktemp("wheel")
    subprocess.run(["uv", "build", "--wheel", "-q", "-o", str(folder)], cwd=ROOT, check=True)
    [file] = folder.glob("*.whl")
    return zipfile.ZipFile(file)


def test_the_wheel_has_every_file_that_the_audit_reads(wheel: zipfile.ZipFile) -> None:
    names = set(wheel.namelist())
    for folder in ("contracts", "policy", "sql"):
        files = [p for p in (ROOT / folder).rglob("*") if p.is_file()]
        assert files
        for file in files:
            packed = f"auditor/_repo/{file.relative_to(ROOT).as_posix()}"
            assert packed in names
            assert wheel.read(packed) == file.read_bytes()


def test_the_wheel_names_its_commit_and_holds_nothing_else(wheel: zipfile.ZipFile) -> None:
    assert re.fullmatch(r"[0-9a-f]{40}(-dirty)?", wheel.read("auditor/_repo/VERSION").decode())
    kinds = {Path(name).suffix for name in wheel.namelist() if name.startswith("auditor/")}
    assert kinds == {".py", ".yaml", ".sql", ""}
    assert not [n for n in wheel.namelist() if ".env" in n or "ground_truth" in n]


def test_the_job_installs_the_locked_versions() -> None:
    command = "uv export --no-dev --no-hashes --no-emit-project --no-annotate --no-header --frozen"
    done = subprocess.run(command.split(), cwd=ROOT, capture_output=True, text=True, check=True)
    lines = (ROOT / "deploy" / "job-requirements.txt").read_text(encoding="utf-8").splitlines()
    assert [line for line in lines if not line.startswith("#")] == done.stdout.splitlines()


def test_v13_the_restricted_identity_may_only_start_the_job() -> None:
    bundle = read(ROOT / "databricks.yml")
    [weekly] = bundle["resources"]["jobs"].values()
    assert weekly["name"] == adapter.JOB_NAME
    assert [p["level"] for p in weekly["permissions"]] == ["CAN_MANAGE_RUN"]
    assert weekly["max_concurrent_runs"] == 1
    assert "run_as" not in weekly and "schedule" not in weekly
    assert "parameters" not in weekly["tasks"][0]["python_wheel_task"]


def test_the_job_refuses_parameters(monkeypatch: pytest.MonkeyPatch) -> None:
    connect = MagicMock()
    monkeypatch.setattr(job, "connect_inside_job", connect)
    monkeypatch.setattr(sys, "argv", ["audit-job", "--anything"])
    with pytest.raises(SystemExit, match="no parameters"):
        job.main()
    connect.assert_not_called()


def test_the_job_finds_the_settings_that_were_saved(monkeypatch: pytest.MonkeyPatch) -> None:
    saved: dict[str, str] = {}
    client = MagicMock()
    client.secrets.put_secret.side_effect = lambda _scope, key, string_value: saved.update(
        {key: base64.b64encode(string_value.encode()).decode()}
    )
    client.secrets.get_secret.side_effect = lambda _scope, key: MagicMock(value=saved[key])
    adapter.save_job_settings(client, Settings("host", "warehouse", CLIENT_ID, "s", "", ""))
    monkeypatch.setattr(adapter, "WorkspaceClient", lambda: client)
    runner, lakehouse = adapter.connect_inside_job()
    assert (runner._warehouse_id, lakehouse._restricted_id) == ("warehouse", CLIENT_ID)


# --- The workflow ---


def test_v14_no_pull_request_can_start_the_inspection() -> None:
    # YAML reads the word `on` as true.
    assert set(read(WORKFLOW)[True]) <= {"schedule", "workflow_dispatch"}
    [inspect] = read(WORKFLOW)["jobs"].values()
    assert inspect["if"] == "github.ref == 'refs/heads/main'"
    assert inspect["environment"] == "inspection"


def test_v14_the_workflow_has_few_permissions_and_no_google_key() -> None:
    workflow = read(WORKFLOW)
    [inspect] = workflow["jobs"].values()
    assert workflow["permissions"] == {}
    assert inspect["permissions"] == {
        "contents": "read",
        "id-token": "write",
        "issues": "write",
    }
    assert "credentials_json" not in WORKFLOW.read_text(encoding="utf-8")


def test_v24_people_are_told_even_when_a_step_fails() -> None:
    [inspect] = read(WORKFLOW)["jobs"].values()
    steps = {step.get("name"): step for step in inspect["steps"]}
    assert steps["Tell people, if needed"]["if"] == "always()"
    assert "continue-on-error" not in steps["Audit, inside Databricks"]
    assert steps["Explain what has no explanation"]["continue-on-error"] is True


@pytest.mark.parametrize("path", sorted(WORKFLOW.parent.glob("*.yml")), ids=lambda p: p.name)
def test_every_action_is_pinned_to_a_commit(path: Path) -> None:
    used = [
        step["uses"] for j in read(path)["jobs"].values() for step in j["steps"] if "uses" in step
    ]
    assert used
    assert [name for name in used if not re.search(r"@[0-9a-f]{40}$", name)] == []
