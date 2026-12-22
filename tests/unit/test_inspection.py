"""The weekly run: the agent's small role, the job and the issue (V16, V18, V20 to V22, V24)."""

import json
from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from unittest.mock import MagicMock
from urllib.error import HTTPError

import pytest
from databricks.sdk.errors.base import DatabricksError
from databricks.sdk.service.jobs import Run, RunLifeCycleState, RunResultState, RunState
from detector_cases import CPF, DOTTED
from scripted_llm import HOSTILE, READERS, ObedientClient, library

from auditor import cli
from auditor.adapters.databricks import job
from auditor.adapters.databricks.job import JobFailed, run_audit_job
from auditor.adapters.github import issues
from auditor.adapters.github.issues import GitHubFailed, GitHubIssues
from auditor.config import ROOT
from auditor.core.comparison import NotComparable
from auditor.core.contract import load_contract
from auditor.core.evaluation import RunRecord
from auditor.core.history import Change, Changes, Exposure, FindingKey, State
from auditor.core.models import Finding, FindingType, TableRef
from auditor.core.notice import Failure, Notice, failures_in, safe_name, write_notice

TODAY = datetime(2026, 12, 28, 10, tzinfo=UTC)
LIBRARY = load_contract(ROOT / "tests" / "fixtures" / "contracts" / "biblioteca.yaml")


def change(state: str, status: str = "pending", changed: bool = False, column: str = "a") -> Change:
    return Change(
        key=FindingKey(
            contract_id="teste",
            table=TableRef(schema_name="demo.silver", table="pessoas"),
            column=column,
            finding_type=FindingType.UNDECLARED,
        ),
        article_id="LGPD-art46",
        state=State(state),
        age_days=7,
        status=status,
        changed=changed,
    )


def changes(*findings: Change, checked: int = 5) -> Changes:
    now = Exposure(
        run_id="run-2",
        findings={FindingType.UNDECLARED: 1},
        undeclared_columns=4,
        tables_checked=checked,
        tables_total=5,
    )
    before = now.model_copy(update={"run_id": "run-1", "findings": None})
    return Changes(findings=list(findings), from_agent=[], now=now, before=before)


def notice(found: Changes | None, *failures: Failure) -> Notice | None:
    return write_notice(found, list(failures), TODAY, "777")


def written(found: Changes | None, *failures: Failure) -> Notice:
    result = notice(found, *failures)
    assert result is not None
    return result


# --- When there is an issue ---


@pytest.mark.parametrize(
    ("finding", "opens"),
    [
        (change("new"), True),
        (change("reopened"), True),
        (change("reopened", "accepted"), True),
        (change("open"), False),
        (change("resolved"), False),
        (change("not_checked"), False),
        (change("open", "rejected"), False),
        (change("open", "rejected", changed=True), True),
        # A person said that it is no problem, and it came back the same.
        (change("reopened", "rejected"), False),
        (change("reopened", "Rejeitado "), False),
        (change("reopened", "rejected", changed=True), True),
    ],
)
def test_v20_only_what_needs_a_person_opens_an_issue(finding: Change, opens: bool) -> None:
    assert (notice(changes(finding)) is not None) is opens


@pytest.mark.parametrize("failure", list(Failure))
def test_v20_every_failure_opens_an_issue(failure: Failure) -> None:
    assert failure in written(changes(change("open")), failure).body


def test_v24_each_way_to_fail_is_named() -> None:
    fine = changes(change("open"))
    assert failures_in(fine, audit_ok=True, agent_ok=True) == []
    assert failures_in(None, audit_ok=False, agent_ok=False) == [Failure.AUDIT]
    assert failures_in(None, audit_ok=True, agent_ok=True) == [Failure.COMPARISON]
    gaps = changes(change("not_checked"), checked=4)
    assert failures_in(gaps, True, False) == [Failure.UNCHECKED, Failure.AGENT]
    assert written(None, Failure.AUDIT).title == "[SYNTHETIC] Inspection 2026-12-28: FAILED"


def test_the_issue_shows_the_counts_and_every_finding() -> None:
    found = changes(change("new", column="b"), change("open"), change("resolved", column="c"))
    text = written(found)
    assert text.title == "[SYNTHETIC] Inspection 2026-12-28: 1 new, 0 reopened, 1 open"
    assert "synthetic" in text.body
    assert "| `silver.pessoas.b` | undeclared | `LGPD-art46` | 7 | pending |" in text.body
    assert "### Resolved (1)" in text.body and "### Still open (1)" in text.body
    assert "| undeclared | 1 | not recorded |" in text.body


# --- What it may say ---


@pytest.mark.parametrize(
    "name",
    [
        "x` @octocat `",
        "a | b\n# title",
        "<img src=x>",
        "[link](https://example.test)",
        "--> <!-- auditor:other -->",
        f"cpf_{CPF}",
        DOTTED,
        "(23) 91234-5678",
    ],
)
def test_v22_a_hostile_name_adds_no_markdown_mention_or_number(name: str) -> None:
    clean = safe_name(name)
    assert clean.startswith("`") and clean.endswith("`")
    assert not set(clean[1:-1]) & set("`@|<>\n()")
    assert CPF not in clean and DOTTED not in clean and "91234" not in clean
    body = written(changes(change("new", column=name))).body
    assert len(body.splitlines()) == len(written(changes(change("new"))).body.splitlines())


def test_v22_a_decision_is_published_only_as_a_known_word() -> None:
    body = written(changes(change("new", "rejected by Maria, call 91234-5678"))).body
    assert "Maria" not in body and "91234" not in body
    assert "| decided |" in body


# --- Only once ---


def test_v21_findings_are_marked_by_audit_and_failures_by_workflow() -> None:
    assert written(changes(change("new"))).marker == "<!-- auditor:audit-run-2 -->"
    assert written(changes(change("new")), Failure.AGENT).marker == "<!-- auditor:audit-run-2 -->"
    assert written(None, Failure.AUDIT).marker == "<!-- auditor:workflow-777 -->"
    assert written(changes(change("open")), Failure.AGENT).marker == "<!-- auditor:workflow-777 -->"


class FakeGitHub:
    """Keeps issues in a list, and answers like GitHub."""

    def __init__(self) -> None:
        self.issues: list[dict[str, Any]] = [{"body": None}]
        self.asked: list[str] = []

    def __call__(self, request: Any, timeout: int) -> BytesIO:
        self.asked.append(request.full_url)
        assert request.headers["Authorization"] == "Bearer token"
        if request.data is None:
            return BytesIO(json.dumps(self.issues).encode())
        self.issues.append(json.loads(request.data))
        return BytesIO(b"{}")


def test_v21_the_same_run_never_opens_a_second_issue(monkeypatch: pytest.MonkeyPatch) -> None:
    github = FakeGitHub()
    monkeypatch.setattr(issues, "urlopen", github)
    client = GitHubIssues("someone/repo", "token")
    first = written(changes(change("new")))
    assert [client.open_once(first), client.open_once(first)] == [True, False]
    assert client.open_once(written(None, Failure.AUDIT))
    assert len(github.issues) == 3
    assert github.issues[1]["labels"] == ["inspection"]
    # Closed issues count, and a stranger can't add the label.
    assert "state=all" in github.asked[0] and "labels=inspection" in github.asked[0]


def test_an_error_of_github_keeps_only_its_status(monkeypatch: pytest.MonkeyPatch) -> None:
    error = HTTPError("https://example.test/token", 403, "secret text", MagicMock(), None)
    monkeypatch.setattr(issues, "urlopen", MagicMock(side_effect=error))
    with pytest.raises(GitHubFailed) as caught:
        GitHubIssues("someone/repo", "token").open_once(written(None, Failure.AUDIT))
    assert str(caught.value) == "look for the issue: HTTP 403"
    with pytest.raises(ValueError):
        GitHubIssues("someone/repo/../../other", "token")


# --- The last step of the workflow ---


@pytest.fixture
def on_github(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    for name, value in {"REPOSITORY": "someone/repo", "TOKEN": "token", "RUN_ID": "777"}.items():
        monkeypatch.setenv(f"GITHUB_{name}", value)
    monkeypatch.setattr(cli, "load_settings", MagicMock())
    monkeypatch.setattr(cli, "restricted_client", MagicMock())
    client = MagicMock()
    monkeypatch.setattr(cli, "GitHubIssues", MagicMock(return_value=client))
    return client


def test_v24_a_failed_audit_never_shows_last_weeks_result(
    on_github: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    read = MagicMock(return_value=changes(change("new")))
    monkeypatch.setattr(cli, "read_changes", read)
    with pytest.raises(SystemExit) as stopped:
        cli.notify(audit_ok=False, agent_ok=False)
    assert stopped.value.code  # so the workflow fails too
    read.assert_not_called()
    assert on_github.open_once.call_args.args[0].title.endswith("FAILED")


def test_v24_a_run_that_cannot_be_compared_is_told(
    on_github: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "read_changes", MagicMock(side_effect=NotComparable("x")))
    with pytest.raises(SystemExit):
        cli.notify(audit_ok=True, agent_ok=True)
    assert Failure.COMPARISON in on_github.open_once.call_args.args[0].body


def test_a_quiet_week_opens_nothing_and_succeeds(
    on_github: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "read_changes", MagicMock(return_value=changes(change("open"))))
    cli.notify(audit_ok=True, agent_ok=True)
    on_github.open_once.assert_not_called()


# --- The job ---


def job_client(*states: RunState, found: int = 1) -> MagicMock:
    client = MagicMock()
    client.jobs.list.return_value = [MagicMock(job_id=5)] * found
    client.jobs.get_run.side_effect = [Run(state=state) for state in states]
    return client


RUNNING = RunState(life_cycle_state=RunLifeCycleState.RUNNING)
DONE = RunState(life_cycle_state=RunLifeCycleState.TERMINATED, result_state=RunResultState.SUCCESS)


def test_the_job_is_started_without_parameters(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(job, "WAIT_SECONDS", 0)
    client = job_client(RUNNING, DONE)
    run_audit_job(client)
    client.jobs.run_now.assert_called_once_with(5)


@pytest.mark.parametrize(
    "state",
    [
        RunState(life_cycle_state=RunLifeCycleState.TERMINATED, result_state=RunResultState.FAILED),
        RunState(life_cycle_state=RunLifeCycleState.SKIPPED),
        RunState(life_cycle_state=RunLifeCycleState.INTERNAL_ERROR),
    ],
)
def test_v24_a_job_that_does_not_succeed_is_a_failure(state: RunState) -> None:
    with pytest.raises(JobFailed):
        run_audit_job(job_client(state))


def test_v24_a_job_that_never_starts_or_never_ends_is_a_failure() -> None:
    with pytest.raises(JobFailed, match="found 0 jobs"):
        run_audit_job(job_client(found=0))
    refused = job_client()
    refused.jobs.run_now.side_effect = DatabricksError("a secret", error_code="PERMISSION_DENIED")
    with pytest.raises(JobFailed, match="^PERMISSION_DENIED$"):
        run_audit_job(refused)
    slow = job_client(RUNNING)
    with pytest.raises(JobFailed, match="cancelled"):
        run_audit_job(slow, max_seconds=-1)
    slow.jobs.cancel_run.assert_called_once()


# --- The agent's weekly role ---


def test_v18_with_nothing_to_explain_no_model_is_reached(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("load_settings", "restricted_client", "read_latest_run"):
        monkeypatch.setattr(cli, name, MagicMock())
    monkeypatch.setattr(cli, "read_unexplained", lambda *_: set())
    never = MagicMock(side_effect=AssertionError("a model was reached"))
    monkeypatch.setattr(cli, "VertexClient", never)
    monkeypatch.setattr(cli, "check_google_login", never)
    cli.explain_missing()


def test_v16_only_the_missing_explanations_are_asked_for(monkeypatch: pytest.MonkeyPatch) -> None:
    findings = [
        Finding(
            contract_id="biblioteca_teste",
            table=READERS,
            column="bairro",
            finding_type=kind,
            contract_ref="x",
            article_id="LGPD-art46",
            summary="Teste.",
            profile_id="p",
        )
        for kind in (FindingType.UNPROTECTED, FindingType.WRONG_LAYER)
    ]
    audited = RunRecord("run", "completed", "abc", "now", findings, [], {})
    monkeypatch.setattr(cli, "load_contracts", lambda _: {"biblioteca_teste": LIBRARY})
    monkeypatch.setattr(cli, "read_latest_run", lambda _: audited)
    monkeypatch.setattr(cli, "read_snapshot", lambda *_: library())

    def worked_on(only: set[FindingKey] | None) -> list[tuple[str, str, str]]:
        done = cli.explain(MagicMock(), ObedientClient(set()), "fake", only=only).done
        return [(w.item.kind, w.item.column, w.item.finding_type) for w in done]

    # The undeclared column is looked at in a normal run, and never in the weekly one.
    assert ("look", HOSTILE, "undeclared") in worked_on(None)
    assert len(worked_on(None)) == 3
    key = FindingKey(
        contract_id="biblioteca_teste",
        table=READERS,
        column="bairro",
        finding_type=FindingType.UNPROTECTED,
    )
    assert worked_on({key}) == [("explain", "bairro", "unprotected")]


@pytest.mark.parametrize(("status", "stops"), [("completed", False), ("incomplete", True)])
def test_v17_an_agent_that_does_not_finish_fails_its_step(
    monkeypatch: pytest.MonkeyPatch, status: str, stops: bool
) -> None:
    for name in ("load_settings", "restricted_client", "read_latest_run", "VertexClient"):
        monkeypatch.setattr(cli, name, MagicMock())
    monkeypatch.setattr(cli, "check_google_login", MagicMock())
    monkeypatch.setattr(cli, "read_unexplained", lambda *_: {change("open").key})
    monkeypatch.setattr(cli, "explain", MagicMock(return_value=MagicMock(status=status, done=[])))
    if stops:
        with pytest.raises(SystemExit):
            cli.explain_missing()
    else:
        cli.explain_missing()
