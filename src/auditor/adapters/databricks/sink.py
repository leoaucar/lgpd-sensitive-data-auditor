"""Saves what a run measured and found, and reads it back for the evaluation."""

import json

from auditor.adapters.databricks.sql_runner import SqlRunner
from auditor.core.evaluation import RunRecord
from auditor.core.models import (
    ColumnInfo,
    ColumnProtection,
    Finding,
    TableProfile,
    TableRef,
    UpsertResult,
)

KEY = ["contract_id", "table_name", "column_name", "finding_type"]
EVIDENCE = ["contract_ref", "article_id", "profile_id", "inventory_run_id", "summary"]

# REVIEW: a rerun finds the same problem by its key and refreshes only the evidence. The human
# columns are not in the UPDATE, and there is no DELETE, so a decision can't be lost. It is one
# statement, so it either saves every finding or changes nothing. A problem that the agent found
# first becomes the rules' own once they find it too.
MERGE = f"""
MERGE INTO gold.review_queue AS queue
USING (
  SELECT row.* FROM (SELECT explode(from_json(
    :rows, 'ARRAY<STRUCT<{", ".join(f"{name} STRING" for name in KEY + EVIDENCE)}>>'
  )) AS row)
) AS found
ON {" AND ".join(f"queue.{name} = found.{name}" for name in KEY)}
WHEN MATCHED THEN UPDATE SET
  {", ".join(f"queue.{name} = found.{name}" for name in EVIDENCE)}, queue.last_seen_run = :run_id,
  queue.source = 'rules'
WHEN NOT MATCHED THEN INSERT
  ({", ".join(KEY + EVIDENCE)}, first_seen_run, last_seen_run, status, source)
  VALUES ({", ".join(f"found.{name}" for name in KEY + EVIDENCE)},
    :run_id, :run_id, 'pending', 'rules')
"""

# The queue is only read here, for the status that a person may have set.
SEEN = [*KEY, "article_id", "kinds"]
SAVE_FINDINGS = f"""INSERT INTO audit.run_findings BY NAME
SELECT :run_id AS run_id, found.*, coalesce(queue.status, 'pending') AS status_seen
FROM (
  SELECT row.* FROM (SELECT explode(from_json(
    :rows, 'ARRAY<STRUCT<{", ".join(f"{name} STRING" for name in SEEN)}>>'
  )) AS row)
) AS found
LEFT JOIN gold.review_queue AS queue
ON {" AND ".join(f"queue.{name} = found.{name}" for name in KEY)}
"""


class NoFinishedRun(Exception):
    """There is no complete run to evaluate."""


class AuditLog:
    """The record of one run. Each batch of rows is sent as a single JSON parameter."""

    def __init__(self, runner: SqlRunner, run_id: str) -> None:
        self._runner = runner
        self._run_id = run_id

    def start(self, git_sha: str, mode: str) -> None:
        """Record that the run began. If it stops halfway, it stays `running`."""
        self._runner.run(
            "INSERT INTO audit.runs "
            "VALUES (:run_id, :git_sha, :mode, 'running', current_timestamp(), NULL)",
            "save the start of the run",
            run_id=self._run_id,
            git_sha=git_sha,
            mode=mode,
        )

    def save_inventory(
        self,
        columns: list[ColumnInfo],
        protections: dict[TableRef, dict[str, ColumnProtection]],
    ) -> None:
        """Record every column that exists, with its tags and mask."""
        rows: list[dict[str, object]] = []
        for column in columns:
            protection = protections[column.table].get(column.name, ColumnProtection())
            rows.append(
                {
                    "table_name": column.table.full_name,
                    "column_name": column.name,
                    "data_type": column.data_type,
                    "tags": protection.tags,
                    "mask_name": protection.mask_name,
                }
            )
        fields = "table_name STRING, column_name STRING, data_type STRING, "
        fields += "tags MAP<STRING, STRING>, mask_name STRING"
        self._insert("column_inventory", fields, rows)

    def save_profiles(self, profiles: list[TableProfile]) -> None:
        """Record the measurements: for each table, a row for the whole and one per column."""
        rows: list[dict[str, object]] = []
        for profile in profiles:
            source = {"profile_id": profile.profile_id, "table_name": profile.table.full_name}
            whole_table = profile.model_dump_json(include={"row_count", "smallest_group"})
            rows.append({**source, "column_name": None, "measurements": whole_table})
            for column in profile.columns:
                measurements = column.model_dump_json(exclude={"column"})
                rows.append({**source, "column_name": column.column, "measurements": measurements})
        fields = "profile_id STRING, table_name STRING, column_name STRING, measurements STRING"
        self._insert("profiles", fields, rows)

    def save_coverage(self, errors: dict[TableRef, str | None]) -> None:
        """Record which tables were measured, and the kind of error of each one that wasn't."""
        rows: list[dict[str, object]] = [
            {"table_name": table.full_name, "checked": error is None, "error_class": error}
            for table, error in errors.items()
        ]
        self._insert(
            "table_coverage", "table_name STRING, checked BOOLEAN, error_class STRING", rows
        )

    def save_findings(self, findings: list[Finding]) -> None:
        """Record what this run found, next to the decision that each finding has right now."""
        rows = [
            {
                "contract_id": finding.contract_id,
                "table_name": finding.table.full_name,
                "column_name": finding.column,
                "finding_type": finding.finding_type,
                "article_id": finding.article_id,
                "kinds": "+".join(finding.kinds),
            }
            for finding in findings
        ]
        self._runner.run(
            SAVE_FINDINGS,
            "save audit.run_findings",
            run_id=self._run_id,
            rows=json.dumps(rows, ensure_ascii=False),
        )

    def finish(self, status: str) -> None:
        """Record how the run ended."""
        self._runner.run(
            "UPDATE audit.runs SET status = :status, finished_at = current_timestamp() "
            "WHERE run_id = :run_id",
            "save the end of the run",
            run_id=self._run_id,
            status=status,
        )

    def _insert(self, table: str, fields: str, rows: list[dict[str, object]]) -> None:
        """Add rows to an audit table. The values are data in a parameter, never SQL."""
        self._runner.run(
            f"INSERT INTO audit.{table} BY NAME SELECT :run_id AS run_id, row.* FROM "
            f"(SELECT explode(from_json(:rows, 'ARRAY<STRUCT<{fields}>>')) AS row)",
            f"save audit.{table}",
            run_id=self._run_id,
            rows=json.dumps(rows, ensure_ascii=False),
        )


class ReviewQueue:
    """The findings waiting for a person."""

    def __init__(self, runner: SqlRunner) -> None:
        self._runner = runner

    def upsert(self, findings: list[Finding], run_id: str) -> UpsertResult:
        """Add new findings and refresh existing ones, keeping human decisions."""
        rows = [
            {
                **finding.model_dump(mode="json", exclude={"table", "column"}),
                "table_name": finding.table.full_name,
                "column_name": finding.column,
            }
            for finding in findings
        ]
        result = self._runner.run(
            MERGE,
            "save the review queue",
            rows=json.dumps(rows, ensure_ascii=False),
            run_id=run_id,
        )
        _affected, updated, _deleted, inserted = map(int, result[0])
        return UpsertResult(inserted=inserted, updated=updated)


def read_latest_run(runner: SqlRunner) -> RunRecord:
    """Read what the rules saved in the latest run, or refuse if it stopped halfway."""
    runs = runner.run(
        "SELECT run_id, status, git_sha, date_format(started_at, 'yyyy-MM-dd HH:mm') "
        "FROM audit.runs ORDER BY audit.runs.started_at DESC LIMIT 1",
        "find the latest run",
    )
    if not runs or runs[0][1] == "running":
        raise NoFinishedRun("The latest run didn't finish. Run `auditor audit` first.")
    run_id, status, git_sha, started_at = runs[0]
    findings = runner.run(
        f"SELECT {', '.join(KEY + EVIDENCE)} FROM gold.review_queue "
        "WHERE last_seen_run = :run_id AND source = 'rules' "
        "ORDER BY table_name, column_name, finding_type",
        "read the findings",
        run_id=run_id,
    )
    not_checked = runner.run(
        "SELECT table_name, error_class FROM audit.table_coverage "
        "WHERE run_id = :run_id AND NOT checked ORDER BY table_name",
        "read the coverage",
        run_id=run_id,
    )
    return RunRecord(
        run_id=run_id,
        status=status,
        git_sha=git_sha,
        started_at=f"{started_at} UTC",
        findings=[_finding(row) for row in findings],
        columns=read_columns(runner, run_id),
        not_checked={table: error for table, error in not_checked},
    )


def read_columns(runner: SqlRunner, run_id: str) -> list[ColumnInfo]:
    """Read every column that existed in one run."""
    rows = runner.run(
        "SELECT table_name, column_name, data_type FROM audit.column_inventory "
        "WHERE run_id = :run_id ORDER BY table_name, column_name",
        "read the inventory",
        run_id=run_id,
    )
    return [
        ColumnInfo(table=to_table_ref(table), name=name, data_type=data_type)
        for table, name, data_type in rows
    ]


def _finding(row: list[str]) -> Finding:
    """Turn a row of the queue back into a finding."""
    fields: dict[str, object] = dict(zip(KEY + EVIDENCE, row, strict=True))
    fields["table"] = to_table_ref(str(fields.pop("table_name")))
    fields["column"] = fields.pop("column_name")
    return Finding.model_validate(fields)


def to_table_ref(full_name: str) -> TableRef:
    """Split a full name back into schema and table."""
    schema, _, table = full_name.rpartition(".")
    return TableRef(schema_name=schema, table=table)
