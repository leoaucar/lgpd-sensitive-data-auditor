"""The state of each finding, and what changed since a decision (V1, V2, V4, V6 to V10).

Each test writes the weeks as a short list, and asks what the last one looks like.
"""

import json
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest

from auditor import cli
from auditor.adapters.databricks.history import read_history
from auditor.adapters.databricks.sink import AuditLog
from auditor.core.comparison import NotComparable
from auditor.core.history import (
    Change,
    Exposure,
    FindingKey,
    PastRun,
    QueueEntry,
    SeenFinding,
    State,
    compare,
    exposure,
    waiting_from_agent,
)
from auditor.core.models import Finding, FindingType, Identifier, TableRef

START = datetime(2026, 1, 5, 10, tzinfo=UTC)
PEOPLE = TableRef(schema_name="demo.silver", table="pessoas")
OTHER = TableRef(schema_name="demo.silver", table="familias")


def key(column: str, table: TableRef = PEOPLE, kind: str = "undeclared") -> FindingKey:
    return FindingKey(
        contract_id="teste", table=table, column=column, finding_type=FindingType(kind)
    )


A, B = key("a"), key("b", OTHER)
STALE = key("c", kind="stale_declaration")


def seen(
    what: FindingKey, status: str = "pending", kinds: tuple[Identifier, ...] = ("phone",)
) -> SeenFinding:
    return SeenFinding(key=what, article_id="LGPD-art46", kinds=list(kinds), status=status)


def week(
    number: int,
    *findings: SeenFinding,
    unchecked: TableRef | None = None,
    gone: TableRef | None = None,
    finished: bool = True,
) -> PastRun:
    """One weekly run. Both tables are checked unless the test says otherwise."""
    return PastRun(
        run_id=f"run-{number}",
        started_at=START + timedelta(weeks=number),
        finished=finished,
        tables={t.full_name: t != unchecked for t in (PEOPLE, OTHER) if t != gone},
        findings=list(findings),
    )


def in_queue(
    what: FindingKey,
    first: int = 0,
    last: int = 0,
    status: str = "pending",
    source: str = "rules",
    agent_first: bool = False,
) -> QueueEntry:
    return QueueEntry(
        key=what,
        article_id="LGPD-art46",
        status=status,
        source=source,
        first_seen_run=f"run-{first}",
        last_seen_run=f"run-{last}",
        agent_first=agent_first,
    )


def states(runs: list[PastRun], queue: list[QueueEntry]) -> dict[str, tuple[State, int]]:
    """The state and age in days of each finding, by column."""
    return {c.key.column: (c.state, c.age_days) for c in compare(runs, queue)}


def only(runs: list[PastRun], queue: list[QueueEntry]) -> Change:
    (change,) = compare(runs, queue)
    return change


@pytest.mark.parametrize(
    ("runs", "state", "age"),
    [
        ([week(0, seen(B)), week(1, seen(A), seen(B))], State.NEW, 0),
        ([week(0, seen(A)), week(1, seen(A)), week(2, seen(A))], State.OPEN, 14),
        ([week(0, seen(A)), week(1)], State.RESOLVED, 7),
        ([week(0, seen(A)), week(1), week(2, seen(A))], State.REOPENED, 0),
        # The age counts from the week it came back.
        ([week(0, seen(A)), week(1), week(2, seen(A)), week(3, seen(A))], State.OPEN, 7),
        ([week(0, seen(A)), week(1, gone=PEOPLE)], State.RESOLVED, 7),
    ],
)
def test_v1_each_state_and_its_age(runs: list[PastRun], state: State, age: int) -> None:
    weeks = [i for i, run in enumerate(runs) if any(f.key == A for f in run.findings)]
    queue = [in_queue(A, weeks[0], weeks[-1])]
    assert states(runs, queue)["a"] == (state, age)


def test_v1_a_resolved_finding_is_listed_only_once() -> None:
    runs = [week(0, seen(A), seen(B)), week(1, seen(B)), week(2, seen(B))]
    assert set(states(runs, [in_queue(A), in_queue(B, 0, 2)])) == {"b"}


def test_v1_the_first_recorded_run_calls_nothing_new_by_mistake() -> None:
    """Runs from before run_findings existed have no rows, but the queue remembers them."""
    runs = [week(0), week(1), week(2, seen(A), seen(B))]
    queue = [in_queue(A, 0, 2), in_queue(B, 2, 2)]
    assert states(runs, queue) == {"a": (State.OPEN, 14), "b": (State.NEW, 0)}


def test_v1_an_older_finding_that_is_gone_from_the_first_recorded_run() -> None:
    queue = [in_queue(A, 0, 0), in_queue(B, 0, 1)]
    assert states([week(0), week(1, seen(B))], queue)["a"] == (State.RESOLVED, 7)
    # Also when nothing at all is left.
    assert states([week(0), week(1)], [in_queue(A)]) == {"a": (State.RESOLVED, 7)}
    not_checked = [week(0), week(1, seen(B), unchecked=PEOPLE)]
    assert states(not_checked, queue)["a"][0] == State.NOT_CHECKED


def test_a_run_that_did_not_save_its_findings_is_refused() -> None:
    """Otherwise every finding of a run from before this feature would look resolved."""
    with pytest.raises(NotComparable, match="auditor audit"):
        compare([week(0)], [in_queue(A, 0, 0)])


def test_a_finding_that_the_agent_saw_first_is_new_to_the_rules() -> None:
    runs = [week(0), week(1, seen(B)), week(2, seen(A), seen(B))]
    queue = [in_queue(A, 0, 2, agent_first=True), in_queue(B, 0, 2)]
    assert states(runs, queue)["a"] == (State.NEW, 0)


def test_v2_an_unchecked_week_is_never_resolved_and_then_not_reopened() -> None:
    runs = [week(0, seen(A)), week(1, unchecked=PEOPLE), week(2, seen(A))]
    assert states(runs[:2], [in_queue(A)]) == {"a": (State.NOT_CHECKED, 7)}
    assert states(runs, [in_queue(A, 0, 2)]) == {"a": (State.OPEN, 14)}
    # It was fixed during the unchecked week, so it is resolved in the next one.
    assert states([*runs[:2], week(2)], [in_queue(A)]) == {"a": (State.RESOLVED, 14)}


def test_v2_a_resolved_finding_stays_resolved_in_an_unchecked_week() -> None:
    runs = [week(0, seen(A)), week(1), week(2, unchecked=PEOPLE), week(3, seen(A))]
    assert states(runs[:3], [in_queue(A)]) == {}
    assert states(runs, [in_queue(A, 0, 3)])["a"][0] == State.REOPENED


def test_v2_a_stale_declaration_needs_no_measurement() -> None:
    runs = [week(0, seen(STALE)), week(1, unchecked=PEOPLE)]
    assert states(runs, [in_queue(STALE)])["c"][0] == State.RESOLVED


def test_v2_a_finding_made_without_a_measurement_counts() -> None:
    """A column in the wrong layer is found even when its table can't be measured."""
    moved = key("a", kind="wrong_layer")
    runs = [week(0, seen(moved), unchecked=PEOPLE), week(1, seen(moved), unchecked=PEOPLE)]
    assert states(runs, [in_queue(moved, 0, 1)])["a"] == (State.OPEN, 7)


def test_v4_a_run_that_stopped_halfway_is_never_compared() -> None:
    runs = [week(0, seen(A)), week(1, finished=False), week(2, seen(A))]
    assert states(runs, [in_queue(A, 0, 2)]) == {"a": (State.OPEN, 14)}
    with pytest.raises(NotComparable, match="didn't finish"):
        compare(runs[:2], [in_queue(A)])
    with pytest.raises(NotComparable):
        compare([], [])


@pytest.mark.parametrize(
    ("kinds", "changed"),
    [
        (("cpf", "phone"), True),
        (("cpf",), True),
        # A different count of the same kind doesn't show in the kinds.
        (("phone",), False),
        ((), False),
    ],
)
def test_v7_only_another_kind_of_data_is_a_change(
    kinds: tuple[Identifier, ...], changed: bool
) -> None:
    runs = [week(0, seen(A)), week(1, seen(A, "rejected")), week(2, seen(A, "rejected", kinds))]
    found = only(runs, [in_queue(A, 0, 2, "rejected")])
    assert (found.changed, found.status, found.state) == (changed, "rejected", State.OPEN)


def test_v7_data_that_changed_right_after_the_decision_is_noticed() -> None:
    """The person saw week 0. The first run that knows the decision already has other data."""
    runs = [week(0, seen(A)), week(1, seen(A, "rejected", ("cpf", "phone")))]
    queue = [in_queue(A, 0, 1, "rejected")]
    assert only(runs, queue).changed
    # It stays marked for as long as nobody decides again.
    runs.append(week(2, seen(A, "rejected", ("cpf", "phone"))))
    assert only(runs, queue).changed


def test_v7_a_pending_finding_is_never_marked() -> None:
    runs = [week(0, seen(A)), week(1, seen(A, kinds=("cpf",)))]
    assert not only(runs, [in_queue(A, 0, 1)]).changed


def test_v7_a_change_is_noticed_when_the_finding_comes_back() -> None:
    runs = [week(0, seen(A)), week(1, seen(A, "accepted")), week(2)]
    runs.append(week(3, seen(A, "accepted", ("cpf",))))
    found = only(runs, [in_queue(A, 0, 3, "accepted")])
    assert (found.state, found.changed) == (State.REOPENED, True)


def test_v8_the_mark_goes_away_after_a_new_decision() -> None:
    both: tuple[Identifier, ...] = ("cpf", "phone")
    runs = [week(0, seen(A)), week(1, seen(A, "rejected")), week(2, seen(A, "rejected", both))]
    # Decided after the latest run, so the person saw it.
    assert not only(runs, [in_queue(A, 0, 2, "accepted")]).changed
    runs.append(week(3, seen(A, "accepted", both)))
    assert not only(runs, [in_queue(A, 0, 3, "accepted")]).changed


def test_v8_the_same_decision_counts_again_after_a_run_as_pending() -> None:
    both: tuple[Identifier, ...] = ("cpf", "phone")
    runs = [week(0, seen(A)), week(1, seen(A, "rejected")), week(2, seen(A, "pending", both))]
    runs.append(week(3, seen(A, "rejected", both)))
    assert not only(runs, [in_queue(A, 0, 3, "rejected")]).changed


def test_v9_agent_findings_are_listed_apart_and_never_resolved() -> None:
    mine = in_queue(A, 0, 0, source="agent", agent_first=True)
    decided = in_queue(key("d"), 0, 0, "rejected", "agent", True)
    queue = [mine, decided, in_queue(B, 0, 1)]
    assert set(states([week(0, seen(B)), week(1, seen(B))], queue)) == {"b"}
    assert waiting_from_agent(queue) == [mine]


def test_v10_the_exposure_of_two_runs() -> None:
    before = week(0, seen(A), seen(B), seen(STALE))
    now = week(1, seen(A), unchecked=OTHER)
    assert exposure(before, undeclared_columns=5) == Exposure(
        run_id="run-0",
        findings={"undeclared": 2, "stale_declaration": 1},
        undeclared_columns=5,
        tables_checked=2,
        tables_total=2,
    )
    after = exposure(now, undeclared_columns=4)
    assert (after.findings, after.undeclared_columns) == ({"undeclared": 1}, 4)
    assert (after.tables_checked, after.tables_total) == (1, 2)


def test_v10_a_run_from_before_this_feature_has_unknown_findings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Its findings were never saved. Showing 0 would look like a clean lakehouse."""
    history = ([week(0), week(1, seen(A))], [in_queue(A, 0, 1)])
    monkeypatch.setattr(cli, "read_history", lambda _runner: history)
    monkeypatch.setattr(cli, "read_columns", lambda _runner, _run_id: [])
    changes = cli.read_changes(MagicMock())
    assert changes.before is not None
    assert changes.before.findings is None
    assert changes.now.findings == {"undeclared": 1}


def test_v6_nothing_new_writes_a_human_column_or_deletes() -> None:
    """The new code only adds rows to its own table. Everything else is a SELECT."""
    runner = MagicMock()
    runner.run.return_value = []
    found = Finding(
        contract_id="teste",
        table=PEOPLE,
        column="a",
        finding_type=FindingType.UNDECLARED,
        contract_ref="tables.pessoas",
        article_id="LGPD-art46",
        summary="Found",
        kinds=["cpf", "phone"],
        profile_id="p",
    )
    AuditLog(runner, "run").save_findings([found])
    (saved,) = runner.run.call_args_list
    assert saved.args[0].startswith("INSERT INTO audit.run_findings ")
    assert json.loads(saved.kwargs["rows"])[0]["kinds"] == "cpf+phone"
    runner.reset_mock()
    read_history(runner)
    statements = [call.args[0] for call in runner.run.call_args_list]
    assert statements and all(text.startswith("SELECT ") for text in statements)
