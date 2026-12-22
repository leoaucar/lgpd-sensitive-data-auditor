"""Reads what the agent works on, and saves what it wrote, signed in as the restricted identity."""

import json

from auditor.adapters.databricks.history import to_key
from auditor.adapters.databricks.sink import EVIDENCE, KEY, to_table_ref
from auditor.adapters.databricks.sql_runner import SqlRunner
from auditor.agent.budget import Budget
from auditor.agent.checks import Snapshot
from auditor.agent.loop import Worked
from auditor.core.comparison import AgentRun
from auditor.core.contract import Contract
from auditor.core.history import FindingKey
from auditor.core.models import ColumnInfo, ColumnProtection, SuggestionRecord, TableProfile
from auditor.core.rules import reported_by_agent

AI = ["explanation", "proposed_fix", "cited_chunks"]
LOG = ["contract_id", "table_name", "column_name", "finding_type", "kind", "outcome", "reason"]
LOG += ["evidence_id", "cited_chunks"]


def _rows(names: list[str]) -> str:
    """Read the :rows parameter as a table. The values are data, never SQL."""
    fields = ", ".join(f"{name} STRING" for name in names)
    return f"SELECT row.* FROM (SELECT explode(from_json(:rows, 'ARRAY<STRUCT<{fields}>>')) AS row)"


_SAME_KEY = " AND ".join(f"queue.{name} = found.{name}" for name in KEY)
_SET_AI = ", ".join(f"queue.{name} = found.{name}" for name in AI)
_SET_AI += ", queue.ai_model = :model, queue.explained_run = :agent_run_id"

# REVIEW: these two statements are all the agent can do to the queue. The model never writes SQL.
# Neither one deletes, and neither updates a status, a name or a note. An explanation never adds a
# row, and a finding that the rules made is never touched by the second one.
MERGE_EXPLANATIONS = f"""
MERGE INTO gold.review_queue AS queue
USING ({_rows(KEY + AI)}) AS found
ON {_SAME_KEY}
WHEN MATCHED THEN UPDATE SET {_SET_AI}
"""
MERGE_FINDINGS = f"""
MERGE INTO gold.review_queue AS queue
USING ({_rows(KEY + EVIDENCE + AI)}) AS found
ON {_SAME_KEY}
WHEN MATCHED AND queue.source = 'agent' THEN UPDATE SET {_SET_AI},
  {", ".join(f"queue.{name} = found.{name}" for name in EVIDENCE)},
  queue.last_seen_run = :audit_run_id
WHEN NOT MATCHED THEN INSERT
  ({", ".join(KEY + EVIDENCE + AI)}, ai_model, explained_run,
   first_seen_run, last_seen_run, status, source)
  VALUES ({", ".join(f"found.{name}" for name in KEY + EVIDENCE + AI)}, :model, :agent_run_id,
   :audit_run_id, :audit_run_id, 'pending', 'agent')
"""


def read_snapshot(runner: SqlRunner, audit_run_id: str) -> Snapshot:
    """Read one audit's inventory and measurements into memory."""
    inventory = runner.run(
        "SELECT table_name, column_name, data_type, to_json(tags), mask_name "
        "FROM audit.column_inventory WHERE run_id = :run_id ORDER BY table_name, column_name",
        "read the inventory",
        run_id=audit_run_id,
    )
    measured = runner.run(
        "SELECT table_name, profile_id, column_name, measurements FROM audit.profiles "
        "WHERE run_id = :run_id ORDER BY table_name, column_name",
        "read the measurements",
        run_id=audit_run_id,
    )
    snapshot = Snapshot(audit_run_id, columns=[], protections={}, profiles={})
    for table_name, column, data_type, tags, mask in inventory:
        table = to_table_ref(table_name)
        snapshot.columns.append(ColumnInfo(table=table, name=column, data_type=data_type))
        snapshot.protections.setdefault(table, {})[column] = ColumnProtection(
            tags=json.loads(tags or "{}"), mask_name=mask
        )
    # The row without a column name describes the whole table, and the others go inside it.
    for table_name, profile_id, column, whole in measured:
        if column is None:
            table = to_table_ref(table_name)
            columns = [
                {"column": name, **json.loads(text)}
                for other, _, name, text in measured
                if other == table_name and name is not None
            ]
            snapshot.profiles[table] = TableProfile.model_validate(
                {
                    "profile_id": profile_id,
                    "run_id": audit_run_id,
                    "table": table,
                    "columns": columns,
                    **json.loads(whole),
                }
            )
    return snapshot


def read_unexplained(runner: SqlRunner, audit_run_id: str) -> set[FindingKey]:
    """List the rules' findings of one audit that have no explanation yet."""
    rows = runner.run(
        f"SELECT {', '.join(KEY)} FROM gold.review_queue WHERE last_seen_run = :run_id "
        "AND source = 'rules' AND coalesce(explanation, '') = ''",
        "read the findings without an explanation",
        run_id=audit_run_id,
    )
    return {to_key(row) for row in rows}


class AgentStore:
    """The record of one agent run."""

    def __init__(self, runner: SqlRunner, agent_run_id: str, audit_run_id: str, model: str) -> None:
        self._runner = runner
        self._agent_run_id = agent_run_id
        self._audit_run_id = audit_run_id
        self._model = model

    def start(self, git_sha: str, prompt_hash: str) -> None:
        """Record that the run began. If it stops halfway, it stays `running`."""
        self._runner.run(
            "INSERT INTO audit.agent_runs VALUES (:agent_run_id, :audit_run_id, :git_sha, :model, "
            ":prompt_hash, 'running', 0, 0, 0, current_timestamp(), NULL)",
            "save the start of the agent run",
            agent_run_id=self._agent_run_id,
            audit_run_id=self._audit_run_id,
            git_sha=git_sha,
            model=self._model,
            prompt_hash=prompt_hash,
        )

    def save(self, done: list[Worked], contracts: dict[str, Contract]) -> None:
        """Save the log first, then the explanations, then the agent's own findings."""
        log: list[dict[str, str]] = []
        explanations: list[dict[str, str]] = []
        findings: list[dict[str, str]] = []
        for worked in done:
            records = worked.records()
            log += [_log_row(record) for record in records]
            if worked.accepted is None:
                continue
            row = _log_row(records[-1]) | {
                "explanation": worked.accepted.explanation,
                "proposed_fix": worked.accepted.proposed_fix,
            }
            if worked.item.kind == "explain":
                explanations.append({name: row[name] for name in KEY + AI})
            else:
                contract = contracts[worked.item.contract_id]
                finding = reported_by_agent(contract, records[-1])
                evidence = finding.model_dump(mode="json", include=set(EVIDENCE))
                findings.append({name: row[name] for name in KEY + AI} | evidence)
        names = {"agent_run_id": self._agent_run_id}
        if log:
            self._runner.run(
                "INSERT INTO audit.agent_suggestions BY NAME "
                f"SELECT :agent_run_id AS agent_run_id, * FROM ({_rows(LOG)})",
                "save the agent's log",
                rows=json.dumps(log, ensure_ascii=False),
                **names,
            )
        names["model"] = self._model
        if explanations:
            self._runner.run(
                MERGE_EXPLANATIONS,
                "save the explanations",
                rows=json.dumps(explanations, ensure_ascii=False),
                **names,
            )
        if findings:
            self._runner.run(
                MERGE_FINDINGS,
                "save the agent's findings",
                rows=json.dumps(findings, ensure_ascii=False),
                audit_run_id=self._audit_run_id,
                **names,
            )

    def finish(self, status: str, budget: Budget) -> None:
        """Record how the run ended and what it used."""
        self._runner.run(
            "UPDATE audit.agent_runs SET status = :status, finished_at = current_timestamp(), "
            "tokens_in = CAST(:tokens_in AS INT), tokens_out = CAST(:tokens_out AS INT), "
            "calls = CAST(:calls AS INT) WHERE agent_run_id = :agent_run_id",
            "save the end of the agent run",
            agent_run_id=self._agent_run_id,
            status=status,
            tokens_in=str(budget.tokens_in),
            tokens_out=str(budget.tokens_out),
            calls=str(budget.calls),
        )


def read_agent_runs(runner: SqlRunner, audit_run_id: str) -> list[AgentRun]:
    """Read the complete agent runs over one audit, oldest first."""
    runs = runner.run(
        "SELECT agent_run_id, model, prompt_hash, tokens_in, tokens_out, calls, "
        "date_format(started_at, 'yyyy-MM-dd HH:mm') FROM audit.agent_runs "
        "WHERE audit_run_id = :audit_run_id AND status = 'completed' ORDER BY started_at",
        "read the agent runs",
        audit_run_id=audit_run_id,
    )
    rows = runner.run(
        f"SELECT agent_run_id, {', '.join(LOG)} FROM audit.agent_suggestions "
        "ORDER BY table_name, column_name, finding_type, outcome, reason",
        "read the agent's log",
    )
    return [
        AgentRun(
            agent_run_id=run_id,
            model=model,
            prompt_hash=prompt_hash,
            tokens_in=int(tokens_in),
            tokens_out=int(tokens_out),
            calls=int(calls),
            started_at=f"{started_at} UTC",
            records=[_record(row[1:]) for row in rows if row[0] == run_id],
        )
        for run_id, model, prompt_hash, tokens_in, tokens_out, calls, started_at in runs
    ]


def _log_row(record: SuggestionRecord) -> dict[str, str]:
    """Turn a record into a row of the log."""
    row: dict[str, str] = record.model_dump(mode="json", exclude={"table", "column", "citations"})
    return row | {
        "table_name": record.table.full_name,
        "column_name": record.column,
        "cited_chunks": "+".join(record.citations),
    }


def _record(row: list[str]) -> SuggestionRecord:
    """Turn a row of the log back into a record."""
    fields: dict[str, object] = dict(zip(LOG, row, strict=True))
    fields["table"] = to_table_ref(str(fields.pop("table_name")))
    fields["column"] = fields.pop("column_name")
    fields["citations"] = [name for name in str(fields.pop("cited_chunks")).split("+") if name]
    return SuggestionRecord.model_validate(fields)
