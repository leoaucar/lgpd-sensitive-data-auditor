"""Saves what a run did and measured to the `audit` tables."""

import json

from auditor.adapters.databricks.sql_runner import SqlRunner
from auditor.core.models import ColumnInfo, ColumnProtection, TableProfile, TableRef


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
