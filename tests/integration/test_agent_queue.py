"""Checks V5, V6, V7, V10, V11, V13 and V17 of agent_enrichment, on Databricks.

Run from the owner's machine, with any dataset loaded:
    uv run pytest tests/integration/test_agent_queue.py

A scripted agent runs three times as the restricted identity. No model is called and no Google
login is needed. The queue is put back as it was at the end, so no made-up text stays in it.
"""

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from scripted_llm import ObedientClient
from test_measuring import rows_with_a_cpf

from auditor.adapters.databricks.agent_store import AgentStore
from auditor.adapters.databricks.sink import read_latest_run
from auditor.adapters.databricks.sql_runner import QueryFailed, SqlRunner
from auditor.agent.checks import Item, Suggestion
from auditor.agent.loop import Worked
from auditor.cli import CONTRACTS, Explained, audit, explain
from auditor.config import CATALOG
from auditor.core.contract import load_contracts
from auditor.core.evaluation import RunRecord
from auditor.core.models import FindingType
from auditor.datagen.generate import generate

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")

FAKE = "scripted-test"
REPORTED = "protocolo"
HUMAN = "status, decided_by, decision_note"
DECISION = ["aceito", "pessoa de teste", "decisão de teste"]
KEY = "contract_id, table_name, column_name, finding_type"
RULES_PART = f"{KEY}, contract_ref, article_id, summary, first_seen_run, last_seen_run, {HUMAN}"
ON_ONE = (
    f"WHERE table_name = '{CATALOG}.silver.pessoas' AND column_name = 'deficiencia' "
    "AND finding_type = 'unprotected'"
)
PERMISSION_ERRORS = ("INSUFFICIENT_PERMISSIONS", "PERMISSION_DENIED")


@dataclass
class AgentRuns:
    """Two scripted runs over one audit, and the queue before and after each."""

    audited: RunRecord
    sent: list[str]
    broken: Explained
    whole: Explained
    rules_before: list[list[str]]
    rules_between: list[list[str]]
    rules_after: list[list[str]]
    unexplained_between: int
    rows_between: int
    rows_after: int


def rules_part(owner: SqlRunner) -> list[list[str]]:
    """Read everything in the rules' rows that the agent must not change."""
    return owner.run(
        f"SELECT {RULES_PART} FROM gold.review_queue WHERE source = 'rules' ORDER BY {KEY}",
        "read the rules' findings",
    )


def rows(owner: SqlRunner, where: str = "true") -> int:
    return owner.count(f"SELECT count(*) FROM gold.review_queue WHERE {where}", "count the queue")


@pytest.fixture(scope="module")
def agent(owner: SqlRunner, restricted: SqlRunner) -> Iterator[AgentRuns]:
    audit()
    version = owner.run("DESCRIBE HISTORY gold.review_queue LIMIT 1", "find the version")[0][0]
    try:
        owner.run("DELETE FROM gold.review_queue WHERE source = 'agent'", "start without any")
        owner.run(
            "UPDATE gold.review_queue SET explanation = NULL, proposed_fix = NULL, "
            "cited_chunks = NULL, ai_model = NULL, explained_run = NULL",
            "start without any explanation",
        )
        status, decided_by, note = DECISION
        owner.run(
            "UPDATE gold.review_queue SET status = :status, decided_by = :decided_by, "
            f"decision_note = :note {ON_ONE}",
            "decide",
            status=status,
            decided_by=decided_by,
            note=note,
        )
        before = rules_part(owner)
        current = "source = 'rules' AND last_seen_run = (SELECT max_by(run_id, started_at) "
        current += "FROM audit.runs)"
        failing = ObedientClient({REPORTED}, break_on="deficiencia")
        broken = explain(restricted, failing, FAKE)
        between = rules_part(owner)
        unexplained = rows(owner, f"{current} AND explanation IS NULL")
        rows_between = rows(owner)
        working = ObedientClient({REPORTED})
        whole = explain(restricted, working, FAKE)
        yield AgentRuns(
            audited=read_latest_run(owner),
            sent=failing.sent + working.sent,
            broken=broken,
            whole=whole,
            rules_before=before,
            rules_between=between,
            rules_after=rules_part(owner),
            unexplained_between=unexplained,
            rows_between=rows_between,
            rows_after=rows(owner),
        )
    finally:
        owner.run(f"RESTORE TABLE gold.review_queue TO VERSION AS OF {int(version)}", "put it back")
        fake_runs = f"(SELECT agent_run_id FROM audit.agent_runs WHERE model = '{FAKE}')"
        owner.run(
            f"DELETE FROM audit.agent_suggestions WHERE agent_run_id IN {fake_runs}",
            "remove the test's log",
        )
        owner.run(f"DELETE FROM audit.agent_runs WHERE model = '{FAKE}'", "remove the test's runs")


def test_v7_the_agent_changes_no_decision_and_no_evidence(agent: AgentRuns) -> None:
    decided = [row for row in agent.rules_before if row[-3:] == DECISION]
    assert len(decided) == 1
    assert agent.rules_before == agent.rules_between == agent.rules_after


def test_v10_one_failure_leaves_the_others_explained(owner: SqlRunner, agent: AgentRuns) -> None:
    assert (agent.broken.status, agent.whole.status) == ("incomplete", "completed")
    assert agent.unexplained_between == 1
    explained = rows(
        owner,
        "source = 'rules' AND explanation <> '' AND proposed_fix <> '' "
        f"AND cited_chunks = 'LGPD-art46' AND ai_model = '{FAKE}'",
    )
    assert explained == len(agent.audited.findings) > 0


def test_v11_an_agent_finding_waits_for_a_person(owner: SqlRunner, agent: AgentRuns) -> None:
    saved = owner.run(
        "SELECT column_name, finding_type, status, article_id, last_seen_run "
        "FROM gold.review_queue WHERE source = 'agent'",
        "read the agent's findings",
    )
    run_id = agent.audited.run_id
    assert saved == [[REPORTED, "undeclared", "pending", "LGPD-art46", run_id]]


def test_v11_a_finding_that_the_rules_made_is_not_changed(
    owner: SqlRunner, restricted: SqlRunner, agent: AgentRuns
) -> None:
    known = next(f for f in agent.audited.findings if f.finding_type == FindingType.UNDECLARED)
    item = Item(
        kind="look",
        contract_id=known.contract_id,
        table=known.table,
        column=known.column,
        finding_type=known.finding_type,
    )
    copy = Suggestion(
        table=known.table.full_name,
        column=known.column,
        evidence_id="another",
        citations=["LGPD-art37"],
        explanation="Texto que não pode aparecer na fila.",
        proposed_fix="Nenhuma: isto é um teste.",
    )
    read = f"SELECT * FROM gold.review_queue ORDER BY {KEY}"
    before = owner.run(read, "read the queue")
    store = AgentStore(restricted, "test-duplicate", agent.audited.run_id, FAKE)
    store.start("test", "test")
    store.save([Worked(item, accepted=copy)], load_contracts(CONTRACTS))
    assert owner.run(read, "read the queue") == before


def test_v13_a_second_run_adds_no_rows(agent: AgentRuns) -> None:
    assert agent.rows_between == agent.rows_after


def test_v17_the_score_reads_only_the_rules_findings(owner: SqlRunner, agent: AgentRuns) -> None:
    assert rows(owner, "source = 'agent'") == 1
    assert all(finding.column != REPORTED for finding in agent.audited.findings)


def test_v5_no_cpf_is_saved_or_sent(owner: SqlRunner, agent: AgentRuns) -> None:
    for table in ("gold.review_queue", "audit.agent_runs", "audit.agent_suggestions"):
        assert owner.count(f"SELECT count(*) FROM {table}", f"count {table}") > 0
        assert rows_with_a_cpf(owner, table) == 0
    name = owner.scalar("SELECT max(_source_file) FROM bronze.pessoas", "find the dataset")
    found = re.fullmatch(r"synthetic_pessoas_s(\d+)_n(\d+)\.csv", name)
    assert found
    people = generate(int(found[1]), int(found[2]))["pessoas"]
    sent = json.dumps(agent.sent, ensure_ascii=False)
    assert "deficiencia" in sent and "distinct_count" in sent  # the measurements were sent
    sent = sent.replace(".", "").replace("-", "")
    assert sum(person["cpf"] in sent for person in people) == 0


def test_v6_the_agent_cannot_change_the_evidence(restricted: SqlRunner, agent: AgentRuns) -> None:
    for table in ("runs", "column_inventory", "profiles", "table_coverage"):
        assert restricted.count(f"SELECT count(*) FROM audit.{table}", f"read {table}") > 0
        for statement in (
            f"DELETE FROM audit.{table} WHERE false",
            f"INSERT INTO audit.{table} SELECT * FROM audit.{table} WHERE false",
            f"UPDATE audit.{table} SET run_id = run_id WHERE false",
        ):
            with pytest.raises(QueryFailed) as refused:
                restricted.run(statement, f"change {table}")
            assert refused.value.error_class.startswith(PERMISSION_ERRORS), str(refused.value)


def test_v6_the_agent_can_read_no_table_with_data(owner: SqlRunner, restricted: SqlRunner) -> None:
    tables = [
        f"{schema}.{name}"
        for schema, name in owner.run(
            "SELECT table_schema, table_name FROM information_schema.tables "
            "WHERE table_schema IN ('bronze', 'silver', 'gold', 'vault') "
            "AND table_name <> 'review_queue'",
            "list the tables",
        )
    ]
    assert {table.split(".")[0] for table in tables} == {"bronze", "silver", "gold", "vault"}
    # Proves the login works, so a refusal below is really about permissions.
    assert restricted.count("SELECT count(*) FROM gold.review_queue", "read the queue") > 0
    for table in tables:
        assert owner.count(f"SELECT count(*) FROM {table}", f"owner reads {table}") > 0
        with pytest.raises(QueryFailed) as refused:
            restricted.count(f"SELECT count(*) FROM {table}", f"restricted reads {table}")
        assert refused.value.error_class.startswith(PERMISSION_ERRORS), str(refused.value)
