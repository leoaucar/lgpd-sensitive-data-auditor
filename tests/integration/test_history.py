"""Checks V3 and V5 of routine_inspections: three audits in a row, on Databricks.

Run from the owner's machine, with the demo loaded:
    uv run pytest tests/integration/test_history.py

Between the audits, one planted problem is fixed, another one is planted, and a test table first
can't be measured and then holds another kind of data. At the end the demo is put back as it was,
including the queue and its decisions. Don't decide on findings while this runs.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass

import pytest
from detector_cases import CPF

from auditor.adapters.databricks.history import read_history
from auditor.adapters.databricks.sql_runner import QueryFailed, SqlRunner
from auditor.cli import audit, read_changes
from auditor.config import CATALOG
from auditor.core.history import Change, Changes, State
from auditor.core.models import FindingType

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")

QUEUE = "gold.review_queue"
CONTACT = "silver.teste_contato"
PHONE = "Contato pelo telefone (23) 91234-5678"
ROWS = "FROM (SELECT explode(sequence(1, 10)) AS n)"
COLUMN = "ALTER TABLE silver.pessoas ALTER COLUMN"


@dataclass
class ThreeAudits:
    """What each audit said had changed, and the decisions left in the queue."""

    first: Changes
    second: Changes
    third: Changes
    decisions: list[list[str]]


def set_contact(owner: SqlRunner, value: str) -> None:
    """Replace the test view, which has one column of free text."""
    owner.run(
        f"CREATE OR REPLACE VIEW {CONTACT} COMMENT 'SYNTHETIC DATA ONLY. Test.' "
        f"AS SELECT {value} AS contato {ROWS}",
        "create the test view",
    )


@pytest.fixture(scope="module")
def audits(owner: SqlRunner, restricted: SqlRunner, restored: None) -> Iterator[ThreeAudits]:
    is_planted = owner.count(
        "SELECT count(*) FROM information_schema.column_tags WHERE schema_name = 'silver' "
        "AND table_name = 'pessoas' AND column_name = 'deficiencia'",
        "look for the planted problem",
    )
    assert is_planted == 0, "the demo isn't in its starting state, so it could not be restored"
    undo: list[Callable[[], object]] = [
        lambda: owner.run(f"{COLUMN} cep SET TAGS ('lgpd_class' = 'quasi_identificador')", "undo"),
        lambda: owner.run(f"{COLUMN} deficiencia UNSET TAGS ('lgpd_class')", "undo"),
        lambda: owner.run(f"{COLUMN} deficiencia DROP MASK", "undo"),
        lambda: owner.run(f"DROP VIEW IF EXISTS {CONTACT}", "undo"),
    ]
    try:
        set_contact(owner, f"'{PHONE}'")
        audit()
        first = read_changes(restricted)
        owner.run(
            f"UPDATE {QUEUE} SET status = 'rejected', decided_by = 'pessoa de teste', "
            "decision_note = 'decisão de teste' WHERE table_name IN "
            f"('{CATALOG}.{CONTACT}', '{CATALOG}.silver.pessoas') "
            "AND column_name IN ('contato', 'deficiencia')",
            "decide",
        )

        # Fix one problem, plant another, and make the test table impossible to measure.
        owner.run(f"{COLUMN} deficiencia SET TAGS ('lgpd_class' = 'sensivel')", "fix the tag")
        owner.run(f"{COLUMN} deficiencia SET MASK audit.mask_text", "fix the mask")
        # `cep` never had a finding. `sexo` had one in a real inspection, so it would be reopened.
        owner.run(f"{COLUMN} cep UNSET TAGS ('lgpd_class')", "plant a problem")
        set_contact(owner, "CAST(concat('x', n) AS INT)")
        audit()
        second = read_changes(restricted)

        # Undo both, and let the test table hold a CPF as well.
        for step in undo[:3]:
            step()
        set_contact(owner, f"'{PHONE}, CPF {CPF}'")
        audit()
        third = read_changes(restricted)
        decisions = owner.run(
            f"SELECT column_name, status, decided_by, decision_note FROM {QUEUE} "
            "WHERE decided_by = 'pessoa de teste' ORDER BY column_name",
            "read the decisions",
        )
        yield ThreeAudits(first, second, third, decisions)
    finally:
        for step in undo:
            try:
                step()
            except QueryFailed as error:
                print(f"undo: {error}")  # some may be undone already
        left = owner.run(
            "SELECT column_name, tag_value FROM information_schema.column_tags "
            "WHERE schema_name = 'silver' AND table_name = 'pessoas' "
            "AND column_name IN ('cep', 'deficiencia')",
            "check the tags",
        )
        assert left == [["cep", "quasi_identificador"]]


def find(changes: Changes, column: str) -> Change:
    (change,) = [c for c in changes.findings if c.key.column == column]
    return change


def others(changes: Changes) -> list[Change]:
    """The planted problems of the demo that this test doesn't touch."""
    return [c for c in changes.findings if c.key.column not in ("contato", "deficiencia", "cep")]


def test_v5_the_first_recorded_run_calls_nothing_old_new(audits: ThreeAudits) -> None:
    assert find(audits.first, "contato").state == State.NEW
    assert find(audits.first, "deficiencia").state == State.OPEN
    assert {c.state for c in others(audits.first)} == {State.OPEN}


def test_v5_one_is_resolved_one_is_new_and_the_rest_are_open(audits: ThreeAudits) -> None:
    assert find(audits.second, "deficiencia").state == State.RESOLVED
    planted = [c.key.column for c in audits.second.findings if c.state == State.NEW]
    assert planted == ["cep"]
    assert len(others(audits.second)) == 6
    assert {c.state for c in others(audits.second)} == {State.OPEN}


def test_v5_undoing_the_fix_reopens_it_with_its_decision(audits: ThreeAudits) -> None:
    back = find(audits.third, "deficiencia")
    assert (back.state, back.status, back.changed) == (State.REOPENED, "rejected", False)
    assert find(audits.third, "cep").state == State.RESOLVED
    note = ["rejected", "pessoa de teste", "decisão de teste"]
    assert audits.decisions == [["contato", *note], ["deficiencia", *note]]


def test_v3_a_table_that_cannot_be_measured_is_not_checked(audits: ThreeAudits) -> None:
    assert find(audits.second, "contato").state == State.NOT_CHECKED
    now = audits.second.now
    assert now.tables_checked == now.tables_total - 1
    assert find(audits.third, "contato").state == State.OPEN


def test_v7_another_kind_of_data_marks_the_decision(audits: ThreeAudits) -> None:
    found = find(audits.third, "contato")
    assert (found.status, found.changed) == ("rejected", True)


def test_v10_the_exposure_is_shown_side_by_side(audits: ThreeAudits) -> None:
    assert audits.third.before == audits.second.now
    assert audits.second.now.findings == {
        **(audits.first.now.findings or {}),
        FindingType.UNDECLARED: (audits.first.now.findings or {})[FindingType.UNDECLARED] - 1,
    }


def test_the_restricted_identity_cannot_change_the_history(restricted: SqlRunner) -> None:
    runs, _queue = read_history(restricted)
    assert runs
    with pytest.raises(QueryFailed, match="PERMISSION"):
        restricted.run("DELETE FROM audit.run_findings WHERE run_id = 'none'", "delete")
