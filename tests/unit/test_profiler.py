"""The profiler refuses unknown names and leaks nothing (V3 and V4). No network needed."""

import re
import traceback
from unittest.mock import MagicMock

import pytest

from auditor.adapters.databricks.metadata import (
    DatabricksMetadata,
    UnknownName,
    quote,
    quote_table,
    schema_in_catalog,
)
from auditor.adapters.databricks.profiler import DatabricksProfiler
from auditor.adapters.databricks.sql_runner import QueryFailed
from auditor.cli import measure
from auditor.config import CATALOG, ROOT
from auditor.core.contract import load_contract
from auditor.core.models import ColumnInfo, ColumnProtection, TableRef

CONTRACT = load_contract(ROOT / "contracts" / "cadunico.yaml")
TABLE = TableRef(schema_name=f"{CATALOG}.silver", table="pessoas")
PROFILE = TableRef(schema_name=f"{CATALOG}.gold", table="perfil_territorial")
SECRET_VALUE = "a-value-from-a-column"
HOSTILE = "x` AS STRING)) FROM vault.cpf_tokens; DROP TABLE silver.pessoas; -- `"

# One measured column: number, rows, filled, distinct, lengths, shape and the five counts.
MEASURED = ["0", "10", "8", "5", "11", "11", "99999999999", "8", "0", "0", "0", "1"]


def make_profiler(
    runner: MagicMock, *names: str, table: TableRef = TABLE, mask: str | None = None
) -> DatabricksProfiler:
    columns = [ColumnInfo(table=table, name=name, data_type="string") for name in names]
    protection = {name: ColumnProtection(mask_name=mask) for name in names}
    return DatabricksProfiler(runner, CONTRACT, columns, {table: protection})


def unquoted(sql: str) -> str:
    """Return what is left of a query without its quoted names."""
    return re.sub(r"`(?:[^`]|``)*`", "<name>", sql)


def test_a_table_outside_the_inventory_is_refused() -> None:
    runner = MagicMock()
    other = TableRef(schema_name=f"{CATALOG}.vault", table="cpf_tokens")
    with pytest.raises(UnknownName, match="not in the inventory"):
        make_profiler(runner, "cpf").profile_table(other, "run")
    assert not runner.mock_calls


def test_a_column_outside_the_inventory_is_refused() -> None:
    with pytest.raises(UnknownName, match="no column"):
        make_profiler(MagicMock(), "cpf")._known(TABLE, "nome")


def test_a_hostile_column_name_stays_inside_its_quotes() -> None:
    runner = MagicMock()
    runner.run.return_value = [MEASURED]
    measured = make_profiler(runner, HOSTILE).profile_table(TABLE, "run")
    hostile_sql = runner.run.call_args.args[0]
    make_profiler(runner, "cpf").profile_table(TABLE, "run")
    normal_sql = runner.run.call_args.args[0]
    assert quote(HOSTILE) in hostile_sql
    assert unquoted(hostile_sql) == unquoted(normal_sql)
    assert measured.columns[0].column == HOSTILE


def test_each_part_of_an_address_is_quoted() -> None:
    assert quote_table(TABLE) == f"`{CATALOG}`.`silver`.`pessoas`"
    assert quote("a`b") == "`a``b`"


@pytest.mark.parametrize("schema", ["main.silver", "silver", f"{CATALOG}.", f"{CATALOG}.a.b", ""])
def test_a_schema_outside_the_demo_catalog_is_refused(schema: str) -> None:
    runner = MagicMock()
    with pytest.raises(ValueError, match="refusing to read"):
        DatabricksMetadata(runner).list_columns([schema])
    assert not runner.mock_calls
    assert schema_in_catalog(f"{CATALOG}.silver") == "silver"


def test_the_counts_become_a_profile() -> None:
    runner = MagicMock()
    runner.run.return_value = [MEASURED]
    profile = make_profiler(runner, "campo_07").profile_table(TABLE, "run")
    column = profile.columns[0]
    assert (profile.row_count, column.null_count, column.distinct_count) == (10, 2, 5)
    assert column.detector_matches == {"cpf": 8, "cpf_hash": 1}
    assert column.detector_candidates == {"cpf": 8, "cpf_hash": 8}
    assert profile.smallest_group is None


def test_free_text_uses_the_counts_inside_the_text() -> None:
    runner = MagicMock()
    runner.run.return_value = [["0", "10", "8", "8", "5", "90", None, "0", "7", "6", "5", "0"]]
    column = make_profiler(runner, "obs").profile_table(TABLE, "run").columns[0]
    assert column.detector_candidates == {"cpf": 7, "phone": 5, "cpf_hash": 8}
    assert column.detector_matches == {"cpf": 6, "phone": 5, "cpf_hash": 0}


def test_an_empty_table_is_measured_as_empty() -> None:
    runner = MagicMock()
    runner.run.return_value = []
    profile = make_profiler(runner, "cpf", "cep").profile_table(TABLE, "run")
    assert profile.row_count == 0
    assert [column.column for column in profile.columns] == ["cpf", "cep"]


def test_a_mask_that_hides_values_stops_the_table() -> None:
    runner = MagicMock()
    runner.count.return_value = 3
    with pytest.raises(QueryFailed, match="HIDDEN_BY_MASK"):
        make_profiler(runner, "raca_cor", mask="audit.mask_text").profile_table(TABLE, "run")
    assert not runner.run.called


def test_a_missing_declared_column_leaves_a_gold_table_not_checked() -> None:
    runner = MagicMock()
    runner.run.return_value = [MEASURED]
    with pytest.raises(QueryFailed, match="DECLARED_COLUMN_MISSING"):
        make_profiler(runner, "cep", table=PROFILE).profile_table(PROFILE, "run")


# The database should never return a value as a shape. If it did, the error must not repeat it.
def test_a_refused_measurement_is_not_quoted_in_the_error() -> None:
    runner = MagicMock()
    leaked = [*MEASURED]
    leaked[6] = SECRET_VALUE
    runner.run.return_value = [leaked]
    with pytest.raises(QueryFailed, match="UNEXPECTED_MEASUREMENT") as caught:
        make_profiler(runner, "cpf").profile_table(TABLE, "run")
    assert SECRET_VALUE not in "".join(traceback.format_exception(caught.value))


def test_one_failed_table_does_not_stop_the_others(monkeypatch: pytest.MonkeyPatch) -> None:
    good, bad = "pessoas", "quebrada"
    columns = [["silver", good, "cpf", "string"], ["silver", bad, "cpf", "string"]]

    def run(statement: str, label: str, **params: str) -> list[list[str]]:
        if "inventory" in label:
            return columns
        if "protection" in label:
            return []
        if bad in label:
            raise QueryFailed(label, "CAST_INVALID_INPUT")
        return [MEASURED]

    found = measure(MagicMock(run=run), CONTRACT, "run")
    assert {table.table: error for table, error in found.errors.items()} == {
        good: None,
        bad: "CAST_INVALID_INPUT",
    }
    assert [table.table for table in found.profiles] == [good]
