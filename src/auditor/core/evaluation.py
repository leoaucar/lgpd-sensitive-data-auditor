"""Scores a run against the planted cases, and writes the report.

This is the only module that reads the ground truth.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from auditor.core.contract import Contract
from auditor.core.models import ColumnInfo, Finding, FindingType, Model, TableRef

GROUND_TRUTH = "eval/ground_truth.yaml"


class Case(Model):
    """One planted problem, or a decoy when no finding is expected."""

    id: str
    layer: str
    table: str
    column: str
    expected_finding: FindingType | None
    why: str


class GroundTruth(Model):
    """Every planted case of one contract."""

    contract_id: str
    cases: list[Case]


@dataclass(frozen=True)
class RunRecord:
    """What the audit tables say about one run."""

    run_id: str
    status: str
    git_sha: str
    started_at: str
    findings: list[Finding]
    columns: list[ColumnInfo]
    not_checked: dict[str, str]


@dataclass(frozen=True)
class Score:
    """Which cases were found, which were missed, and which findings match no case."""

    correct: dict[str, Finding] = field(default_factory=dict)
    missed: list[Case] = field(default_factory=list)
    false_alarms: list[Finding] = field(default_factory=list)

    # REVIEW: precision asks "when it speaks, is it right?" and recall asks "how much does it
    # find?". With eight planted problems, one case moves recall by 12.5 points, so these
    # numbers show that the method works, not how well it would do on other data.
    @property
    def precision(self) -> str:
        """Correct findings out of all findings."""
        return _ratio(len(self.correct), len(self.correct) + len(self.false_alarms))

    @property
    def recall(self) -> str:
        """Correct findings out of all planted problems."""
        return _ratio(len(self.correct), len(self.correct) + len(self.missed))


def load_ground_truth(path: Path) -> GroundTruth:
    """Read the planted cases."""
    return GroundTruth.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def score(truth: GroundTruth, contract: Contract, findings: list[Finding]) -> Score:
    """Compare findings with cases. Table, column and finding type must all match."""
    left = {(finding.table, finding.column, finding.finding_type): finding for finding in findings}
    result = Score()
    for case in truth.cases:
        if case.expected_finding is None:
            continue
        found = left.pop((_table_of(case, contract), case.column, case.expected_finding), None)
        if found:
            result.correct[case.id] = found
        else:
            result.missed.append(case)
    # Whatever matched no planted problem is a false alarm, including any finding on a decoy.
    result.false_alarms.extend(left.values())
    return result


def silent_columns(contract: Contract, run: RunRecord) -> list[str]:
    """List the measured columns that are missing from the contract and gave no finding."""
    flagged = {(finding.table, finding.column) for finding in run.findings}
    return [
        f"{_short(column.table)}.{column.name}"
        for column in run.columns
        if column.table.full_name not in run.not_checked
        and (column.table, column.name) not in flagged
        and not _is_declared(contract, column)
    ]


def render_report(truth: GroundTruth, contract: Contract, run: RunRecord) -> str:
    """Write the report as Markdown. It holds names, counts and article IDs, never values."""
    result = score(truth, contract, run.findings)
    lines = [
        "# Audit report: Day 1, rules only",
        "",
        "> **All data here is synthetic**, and the problems were planted on purpose. The score "
        "shows that the method works on this demo, not how accurate it would be on real data. "
        "The articles are illustrative, not legal advice.",
        "",
        "Written by `uv run auditor evaluate`. Don't edit it by hand.",
        "",
        f"- **Run:** `{run.run_id}`, {run.started_at}, `{run.status}`",
        f"- **Code version:** `{run.git_sha}`",
        f"- **Precision:** {result.precision} of the findings are correct",
        f"- **Recall:** {result.recall} of the planted problems were found",
        "",
        "## Planted problems and decoys",
        "",
        "| Case | Column | Expected | Result | Article | Evidence |",
        "|---|---|---|---|---|---|",
        *(_case_row(case, contract, result) for case in truth.cases),
        "",
        "## Misses",
        "",
        *_bullets(
            f"**{case.id}** `{case.layer}.{case.table}.{case.column}`: {case.why}."
            for case in result.missed
        ),
        "",
        "## False alarms",
        "",
        *_bullets(
            f"`{_short(finding.table)}.{finding.column}`: `{finding.finding_type}`. "
            f"{finding.summary}"
            for finding in result.false_alarms
        ),
        "",
        "## Tables not checked",
        "",
        "These could not be measured, so nothing is known about their contents.",
        "",
        *_bullets(f"`{table}`: `{error}`" for table, error in run.not_checked.items()),
        "",
        "## Not in the contract, nothing detected",
        "",
        "Nobody declared these columns and no detector recognized anything in them. They aren't "
        "findings, but a person should look at them.",
        "",
        *_bullets(f"`{name}`" for name in silent_columns(contract, run)),
        "",
    ]
    return "\n".join(lines)


def _case_row(case: Case, contract: Contract, result: Score) -> str:
    """Describe one case in the table."""
    column = f"`{case.layer}.{case.table}.{case.column}`"
    if case.expected_finding is None:
        table = _table_of(case, contract)
        flagged = any((f.table, f.column) == (table, case.column) for f in result.false_alarms)
        return f"| {case.id} | {column} | nothing | {'FALSE ALARM' if flagged else 'silent'} | | |"
    found = result.correct.get(case.id)
    outcome = f"found | {found.article_id} | {found.summary}" if found else "MISSED | |"
    return f"| {case.id} | {column} | `{case.expected_finding}` | {outcome} |"


def _table_of(case: Case, contract: Contract) -> TableRef:
    return TableRef(schema_name=contract.layers[case.layer], table=case.table)


def _is_declared(contract: Contract, column: ColumnInfo) -> bool:
    table = contract.tables.get(column.table.table)
    return table is not None and column.name in table.columns


def _short(table: TableRef) -> str:
    """Name a table without its catalog, such as `silver.pessoas`."""
    return f"{table.schema_name.rpartition('.')[2]}.{table.table}"


def _bullets(items: Iterable[str]) -> list[str]:
    """Make a list, or say that there is nothing to list."""
    return [f"- {item}" for item in items] or ["None."]


def _ratio(part: int, whole: int) -> str:
    """Show the counts next to the percentage, because the numbers are small."""
    return f"{part}/{whole} ({part / whole:.1%})" if whole else "0/0 (not defined)"
