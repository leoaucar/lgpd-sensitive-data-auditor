"""Checks V15, V16 and V17 of deterministic_audit: two audits in a row, on Databricks.

Run from the owner's machine, with any dataset loaded:
    uv run pytest tests/integration/test_review_queue.py
"""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from auditor.adapters.databricks.sink import read_latest_run
from auditor.adapters.databricks.sql_runner import QueryFailed, SqlRunner
from auditor.cli import CONTRACTS, audit
from auditor.config import CATALOG, ROOT
from auditor.core.contract import load_contracts
from auditor.core.evaluation import RunRecord
from auditor.core.models import FindingType
from auditor.core.rules import load_articles

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")

ONE_FINDING = (
    f"WHERE table_name = '{CATALOG}.silver.pessoas' AND column_name = 'deficiencia' "
    "AND finding_type = 'unprotected'"
)
HUMAN = "status, decided_by, decision_note"
DECISION = ["aceito", "pessoa de teste", "decisão de teste"]


@dataclass
class TwoAudits:
    """What two audits left behind, with a decision made by hand in between."""

    first: RunRecord
    second: RunRecord
    rows_before: int
    rows_after: int
    decision_after: list[str]
    seen_after: list[str]


@pytest.fixture(scope="module")
def audits(owner: SqlRunner) -> Iterator[TwoAudits]:
    count = "SELECT count(*) FROM gold.review_queue"
    audit()
    first = read_latest_run(owner)
    rows_before = owner.count(count, "count the queue")
    original = owner.run(f"SELECT {HUMAN} FROM gold.review_queue {ONE_FINDING}", "read")[0]
    try:
        decide(owner, DECISION)
        audit()
        yield TwoAudits(
            first=first,
            second=read_latest_run(owner),
            rows_before=rows_before,
            rows_after=owner.count(count, "count the queue"),
            decision_after=owner.run(
                f"SELECT {HUMAN} FROM gold.review_queue {ONE_FINDING}", "read the decision"
            )[0],
            seen_after=owner.run(
                f"SELECT first_seen_run, last_seen_run FROM gold.review_queue {ONE_FINDING}",
                "read the runs",
            )[0],
        )
    finally:
        decide(owner, original)  # whatever a person had decided before the test


def decide(owner: SqlRunner, decision: list[str]) -> None:
    """Set the three human columns by hand. An empty text stands for no value."""
    status, decided_by, note = (value or "" for value in decision)
    owner.run(
        "UPDATE gold.review_queue SET status = :status, decided_by = nullif(:decided_by, ''), "
        f"decision_note = nullif(:note, '') {ONE_FINDING}",
        "decide",
        status=status,
        decided_by=decided_by,
        note=note,
    )


def test_v15_every_finding_can_be_traced(owner: SqlRunner, audits: TwoAudits) -> None:
    run = audits.second
    contracts = load_contracts(CONTRACTS)
    articles = load_articles(ROOT / "policy" / "rule_article_map.yaml")
    known = {getattr(articles, name).article_id for name in type(articles).model_fields}
    measured = {
        row[0]
        for row in owner.run(
            "SELECT DISTINCT profile_id FROM audit.profiles WHERE run_id = :run_id",
            "read the profiles",
            run_id=run.run_id,
        )
    }
    assert run.findings and run.columns
    for finding in run.findings:
        entry = contracts[finding.contract_id].model_dump()
        for key in finding.contract_ref.split("."):
            entry = entry[key]  # a KeyError here means the entry doesn't exist
        assert finding.article_id in known
        if finding.finding_type == FindingType.STALE_DECLARATION:
            assert finding.inventory_run_id == run.run_id
        else:
            assert finding.profile_id in measured


def test_v16_a_second_audit_adds_no_rows(audits: TwoAudits) -> None:
    assert audits.first.run_id != audits.second.run_id
    assert audits.rows_before == audits.rows_after
    assert len(audits.first.findings) == len(audits.second.findings) > 0


def test_v17_a_human_decision_survives_a_second_audit(audits: TwoAudits) -> None:
    assert audits.decision_after == DECISION
    first_seen, last_seen = audits.seen_after
    assert last_seen == audits.second.run_id != first_seen


def test_the_restricted_identity_reads_the_queue_but_cannot_change_it(
    owner: SqlRunner, restricted: SqlRunner, audits: TwoAudits
) -> None:
    assert restricted.count("SELECT count(*) FROM gold.review_queue", "read") == audits.rows_after
    for statement in (
        "UPDATE gold.review_queue SET status = 'aceito' WHERE false",
        "DELETE FROM gold.review_queue WHERE false",
        "INSERT INTO gold.review_queue SELECT * FROM gold.review_queue WHERE false",
    ):
        with pytest.raises(QueryFailed) as refused:
            restricted.run(statement, "change the queue")
        permission_errors = ("INSUFFICIENT_PERMISSIONS", "PERMISSION_DENIED")
        assert refused.value.error_class.startswith(permission_errors), str(refused.value)
