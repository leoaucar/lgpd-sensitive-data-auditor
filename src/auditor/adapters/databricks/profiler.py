"""Measures tables inside Databricks. Only counts, lengths and shapes come back."""

from pydantic import ValidationError

from auditor.adapters.databricks.metadata import UnknownName, quote, quote_table
from auditor.adapters.databricks.sql_runner import QueryFailed, SqlRunner
from auditor.core.contract import Classification, Contract, TableRule
from auditor.core.detectors import MAX_STRUCTURED_LENGTH, is_free_text
from auditor.core.models import (
    ColumnInfo,
    ColumnProfile,
    ColumnProtection,
    Identifier,
    TableProfile,
    TableRef,
)

MASKED_VALUE = "***"

# `cells` turns the table into one row per value, so each measurement is written only once and
# the table is read only once. Columns are numbered, because their names are not needed here.
PROFILE_QUERY = f"""
WITH plain_hashes AS (
  SELECT DISTINCT explode(array(md5(cpf), sha1(cpf), sha2(cpf, 256))) AS hash
  FROM vault.cpf_tokens
),
cells AS (
  SELECT stack({{count}}, {{cells}}) AS (column_number, value) FROM {{table}}
)
SELECT
  column_number,
  count(*),
  count(value),
  count(DISTINCT value),
  min(length(value)),
  max(length(value)),
  CASE WHEN max(length(value)) <= {MAX_STRUCTURED_LENGTH} THEN mode(
    CASE WHEN length(value) <= {MAX_STRUCTURED_LENGTH} THEN audit.char_shape(value) END, true
  ) END,
  count_if(audit.cpf_is_valid(value, CAST(:cpf_offset AS INT))),
  coalesce(sum(audit.cpf_candidates(value)), 0),
  coalesce(sum(audit.cpf_count(value, CAST(:cpf_offset AS INT))), 0),
  coalesce(sum(audit.phone_count(value)), 0),
  count(hash)
FROM cells LEFT JOIN plain_hashes ON lower(value) = hash
GROUP BY column_number
"""


class DatabricksProfiler:
    """Measures the tables in the inventory, and refuses any other."""

    def __init__(
        self,
        runner: SqlRunner,
        contract: Contract,
        columns: list[ColumnInfo],
        protections: dict[TableRef, dict[str, ColumnProtection]],
    ) -> None:
        self._runner = runner
        self._contract = contract
        self._protections = protections
        self._columns: dict[TableRef, list[str]] = {}
        for column in columns:
            self._columns.setdefault(column.table, []).append(column.name)

    def profile_table(self, table: TableRef, run_id: str) -> TableProfile:
        """Return the measurements of one table, or raise QueryFailed."""
        if table not in self._columns:
            raise UnknownName(f"{table.full_name} is not in the inventory")
        self._check_not_masked(table)
        rows = self._runner.run(
            self._profile_sql(table),
            f"measure {table.full_name}",
            cpf_offset=str(self._contract.cpf_check_digit_offset),
        )
        measured = {int(row[0]): row[1:] for row in rows}
        smallest_group = self._smallest_group(table)
        try:
            return TableProfile(
                profile_id=f"{run_id}/{table.full_name}",
                run_id=run_id,
                table=table,
                row_count=int(measured[0][0]) if measured else 0,
                columns=[
                    _column_profile(name, measured.get(number))
                    for number, name in enumerate(self._columns[table])
                ],
                smallest_group=smallest_group,
            )
        except ValidationError:
            # REVIEW: the original message quotes what it refused, which could be a value.
            raise QueryFailed(f"measure {table.full_name}", "UNEXPECTED_MEASUREMENT") from None

    def _known(self, table: TableRef, column: str) -> str:
        """Quote a column of the table, or refuse it if the inventory doesn't have it."""
        if column not in self._columns.get(table, []):
            raise UnknownName(f"{table.full_name} has no column {column!r} in the inventory")
        return quote(column)

    def _check_not_masked(self, table: TableRef) -> None:
        """Stop if a mask hides values from this login, because it would hide problems too."""
        masked = [name for name, found in self._protections[table].items() if found.mask_name]
        if not masked:
            return
        hidden = " + ".join(
            f"count_if(CAST({self._known(table, name)} AS STRING) = '{MASKED_VALUE}')"
            for name in masked
        )
        label = f"check the masks of {table.full_name}"
        if self._runner.count(f"SELECT {hidden} FROM {quote_table(table)}", label):
            raise QueryFailed(label, "HIDDEN_BY_MASK")

    def _profile_sql(self, table: TableRef) -> str:
        names = self._columns[table]
        cells = ", ".join(
            f"{number}, CAST({self._known(table, name)} AS STRING)"
            for number, name in enumerate(names)
        )
        return PROFILE_QUERY.format(count=len(names), cells=cells, table=quote_table(table))

    # REVIEW: GROUP BY puts missing values in a group of their own, so a person whose CEP is
    # missing still counts as someone who could be singled out.
    def _smallest_group(self, table: TableRef) -> int | None:
        """Return the fewest people in one group of a Gold table, if the contract has a rule."""
        rule = self._contract.tables.get(table.table)
        in_gold = table.schema_name == self._contract.layers.get("gold")
        if not in_gold or rule is None or rule.gold_rule is None:
            return None
        label = f"find the smallest group of {table.full_name}"
        try:
            groups = ", ".join(self._known(table, name) for name in quasi_identifiers(rule))
            people = self._known(table, rule.gold_rule.count_column)
        except UnknownName:
            raise QueryFailed(label, "DECLARED_COLUMN_MISSING") from None
        rows = self._runner.run(
            f"SELECT min(people) FROM (SELECT coalesce(sum({people}), 0) AS people "
            f"FROM {quote_table(table)} GROUP BY {groups})",
            label,
        )
        return _number(rows[0][0])


def quasi_identifiers(rule: TableRule) -> list[str]:
    """Return the columns that could identify someone together, in alphabetical order."""
    return sorted(
        name
        for name, column in rule.columns.items()
        if column.classification == Classification.QUASI_IDENTIFICADOR
    )


def _number(value: str | None) -> int | None:
    """Read a number, or None for a SQL NULL."""
    return None if value is None else int(value)


def _column_profile(name: str, row: list[str] | None) -> ColumnProfile:
    """Turn one row of the profile query into a model. An empty table gives no row."""
    if row is None:
        return ColumnProfile(column=name, null_count=0, distinct_count=0)
    rows, filled, distinct = int(row[0]), int(row[1]), int(row[2])
    max_length = _number(row[4])
    cpf_values, cpf_candidates, cpfs_in_text, phones, hashes = map(int, row[6:])
    candidates: dict[Identifier, int] = {"cpf": filled, "cpf_hash": filled}
    matches: dict[Identifier, int] = {"cpf": cpf_values, "cpf_hash": hashes}
    if is_free_text(max_length):
        candidates |= {"cpf": cpf_candidates, "phone": phones}
        matches |= {"cpf": cpfs_in_text, "phone": phones}
    return ColumnProfile(
        column=name,
        null_count=rows - filled,
        distinct_count=distinct,
        min_length=_number(row[3]),
        max_length=max_length,
        detector_candidates=candidates,
        detector_matches=matches,
        common_shape=row[5],
    )
