"""Reads the saved runs and the review queue, to compare them. It only reads."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from auditor.adapters.databricks.sink import KEY, to_table_ref
from auditor.adapters.databricks.sql_runner import SqlRunner
from auditor.core.history import FindingKey, PastRun, QueueEntry, SeenFinding

RUNS = "SELECT run_id, status, unix_millis(started_at) FROM audit.runs ORDER BY started_at"
TABLES = (
    "SELECT run_id, to_json(map_from_entries(collect_list(struct(table_name, checked)))) "
    "FROM audit.table_coverage GROUP BY run_id"
)
FINDINGS = (
    f"SELECT run_id, article_id, kinds, status_seen, {', '.join(KEY)} FROM audit.run_findings"
)
QUEUE = (
    "SELECT article_id, coalesce(status, 'pending'), source, first_seen_run, last_seen_run, "
    "EXISTS (SELECT 1 FROM audit.agent_suggestions AS s "
    f"WHERE {' AND '.join(f's.{name} = q.{name}' for name in KEY)} "
    "AND s.kind = 'look' AND s.outcome = 'accepted'), "
    f"{', '.join(f'q.{name}' for name in KEY)} FROM gold.review_queue AS q "
    "ORDER BY q.table_name, q.column_name, q.finding_type"
)


def read_history(runner: SqlRunner) -> tuple[list[PastRun], list[QueueEntry]]:
    """Read every run with what it checked and found, and the queue as it is now."""
    questions = [RUNS, TABLES, FINDINGS, QUEUE]
    with ThreadPoolExecutor(max_workers=4) as pool:
        answers = pool.map(lambda text: runner.run(text, "read the history"), questions)
        runs, tables, findings, queue = answers
    checked = {run_id: json.loads(text) for run_id, text in tables}
    found: dict[str, list[SeenFinding]] = {}
    for run_id, article_id, kinds, status, *key in findings:
        found.setdefault(run_id, []).append(
            SeenFinding.model_validate(
                {
                    "key": to_key(key),
                    "article_id": article_id,
                    "kinds": kinds.split("+") if kinds else [],
                    "status": status,
                }
            )
        )
    history = [
        PastRun(
            run_id=run_id,
            started_at=datetime.fromtimestamp(int(started) / 1000, UTC),
            finished=status != "running",
            tables=checked.get(run_id, {}),
            findings=found.get(run_id, []),
        )
        for run_id, status, started in runs
    ]
    entries = [
        QueueEntry(
            key=to_key(key),
            article_id=article_id,
            status=status,
            source=source,
            first_seen_run=first,
            last_seen_run=last,
            agent_first=agent_first == "true",
        )
        for article_id, status, source, first, last, agent_first, *key in queue
    ]
    return history, entries


def to_key(row: list[str]) -> FindingKey:
    """Turn the four key columns into a key."""
    contract_id, table_name, column, finding_type = row
    return FindingKey.model_validate(
        {
            "contract_id": contract_id,
            "table": to_table_ref(table_name),
            "column": column,
            "finding_type": finding_type,
        }
    )
