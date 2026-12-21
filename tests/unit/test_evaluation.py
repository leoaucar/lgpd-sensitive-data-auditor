"""The score and the report, on made-up findings (V20)."""

from unittest.mock import MagicMock

import pytest

from auditor.adapters.databricks.sink import EVIDENCE, KEY, MERGE, NoFinishedRun, read_latest_run
from auditor.cli import NothingToAudit, measure
from auditor.config import CATALOG, ROOT
from auditor.core.contract import load_contract
from auditor.core.evaluation import (
    GROUND_TRUTH,
    RunRecord,
    load_ground_truth,
    render_report,
    score,
    silent_columns,
)
from auditor.core.models import ColumnInfo, Finding, FindingType, TableRef

CONTRACT = load_contract(ROOT / "contracts" / "cadunico.yaml")
TRUTH = load_ground_truth(ROOT / GROUND_TRUTH)


def finding(layer: str, table: str, column: str, kind: FindingType) -> Finding:
    return Finding(
        contract_id="cadunico_demo",
        table=TableRef(schema_name=f"{CATALOG}.{layer}", table=table),
        column=column,
        finding_type=kind,
        contract_ref="tables.x",
        article_id="LGPD-art46",
        summary="Teste.",
        profile_id="p",
    )


# Two right answers, one right column with the wrong type, one decoy, and one unknown column.
P1 = finding("silver", "pessoas", "deficiencia", FindingType.UNPROTECTED)
P2 = finding("silver", "pessoas", "cpf", FindingType.WRONG_LAYER)
WRONG_TYPE = finding("silver", "atendimentos", "obs", FindingType.UNPROTECTED)
ON_DECOY = finding("silver", "atendimentos", "protocolo", FindingType.UNDECLARED)
UNKNOWN = finding("gold", "outra", "x", FindingType.UNDECLARED)
FINDINGS = [P1, P2, WRONG_TYPE, ON_DECOY, UNKNOWN]


def run(findings: list[Finding], columns: list[ColumnInfo] | None = None) -> RunRecord:
    return RunRecord(
        run_id="run-1",
        status="completed_with_gaps",
        git_sha="abc",
        started_at="2026-12-21 10:00 UTC",
        findings=findings,
        columns=columns or [],
        not_checked={f"{CATALOG}.silver.familias": "CAST_INVALID_INPUT"},
    )


def test_the_score_of_a_mixed_set() -> None:
    result = score(TRUTH, CONTRACT, FINDINGS)
    assert result.correct == {"P1": P1, "P2": P2}
    assert [case.id for case in result.missed] == ["P3", "P4", "P5", "P6", "P7", "P8"]
    assert result.false_alarms == [WRONG_TYPE, ON_DECOY, UNKNOWN]
    assert result.precision == "2/5 (40.0%)"
    assert result.recall == "2/8 (25.0%)"


def test_the_same_table_in_another_layer_does_not_count() -> None:
    elsewhere = finding("gold", "pessoas", "cpf", FindingType.WRONG_LAYER)
    assert score(TRUTH, CONTRACT, [elsewhere]).false_alarms == [elsewhere]


def test_no_findings_gives_no_precision_instead_of_a_perfect_one() -> None:
    result = score(TRUTH, CONTRACT, [])
    assert result.precision == "0/0 (not defined)"
    assert result.recall == "0/8 (0.0%)"


def test_the_report_lists_every_case_miss_and_gap() -> None:
    report = render_report(TRUTH, CONTRACT, run(FINDINGS))
    rows = {line.split(" | ")[0].strip("| "): line for line in report.splitlines() if "|" in line}
    for case in TRUTH.cases:
        assert case.id in rows
    assert "| found |" in rows["P1"]
    assert "| MISSED |" in rows["P8"]
    assert "| FALSE ALARM |" in rows["D2"]
    assert "| silent |" in rows["D1"]
    assert "synthetic" in report
    assert f"- `{CATALOG}.silver.familias`: `CAST_INVALID_INPUT`" in report
    assert "- **P8** `silver.atendimentos.cod_ref`" in report


def test_every_row_of_the_table_has_the_same_number_of_cells() -> None:
    report = render_report(TRUTH, CONTRACT, run(FINDINGS))
    assert {line.count("|") for line in report.splitlines() if line.startswith("|")} == {7}


def test_columns_nobody_declared_are_listed_when_nothing_was_detected() -> None:
    def column(table: str, name: str) -> ColumnInfo:
        ref = TableRef(schema_name=f"{CATALOG}.silver", table=table)
        return ColumnInfo(table=ref, name=name, data_type="string")

    columns = [
        column("atendimentos", "cod_ref"),  # not declared, nothing detected
        column("atendimentos", "protocolo"),  # not declared, but it has a finding
        column("atendimentos", "obs"),  # declared
        column("familias", "segredo"),  # its table wasn't checked, so nothing is known
    ]
    assert silent_columns(CONTRACT, run(FINDINGS, columns)) == ["silver.atendimentos.cod_ref"]


@pytest.mark.parametrize("runs", [[], [["run-1", "running", "abc", "2026-12-21 10:00"]]])
def test_a_run_that_did_not_finish_is_not_scored(runs: list[list[str]]) -> None:
    with pytest.raises(NoFinishedRun):
        read_latest_run(MagicMock(run=MagicMock(return_value=runs)))


def test_an_empty_lakehouse_is_not_audited() -> None:
    with pytest.raises(NothingToAudit):
        measure(MagicMock(run=MagicMock(return_value=[])), CONTRACT, "run")


def test_a_rerun_never_writes_the_human_columns() -> None:
    update = MERGE.split("WHEN MATCHED")[1].split("WHEN NOT MATCHED")[0]
    for column in ("status", "decided_by", "decision_note", "first_seen_run", *KEY):
        assert column not in update
    assert all(column in update for column in EVIDENCE)
    assert "DELETE" not in MERGE
