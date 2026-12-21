"""Reads which columns exist, and quotes their names safely."""

import json

from auditor.adapters.databricks.sql_runner import SqlRunner
from auditor.config import CATALOG
from auditor.core.models import ColumnInfo, TableRef


class UnknownName(Exception):
    """A table or column that isn't in the inventory, so no query may use it."""


# REVIEW: names can't be sent as parameters. Doubling each backtick keeps the whole name inside
# the quotes, so a column called "x` FROM vault" is only ever a strange name.
def quote(name: str) -> str:
    """Quote one name for SQL."""
    return "`" + name.replace("`", "``") + "`"


def quote_table(table: TableRef) -> str:
    """Quote a table's full address, one part at a time."""
    return ".".join(quote(part) for part in [*table.schema_name.split("."), table.table])


def schema_in_catalog(schema_name: str) -> str:
    """Return the schema's own name, or refuse it if it belongs to another catalog."""
    catalog, _, schema = schema_name.partition(".")
    if catalog != CATALOG or not schema or "." in schema:
        raise ValueError(f"refusing to read {schema_name}: the catalog must be {CATALOG}")
    return schema


class DatabricksMetadata:
    """The columns that Unity Catalog knows about."""

    def __init__(self, runner: SqlRunner) -> None:
        self._runner = runner

    def list_columns(self, schemas: list[str]) -> list[ColumnInfo]:
        """Return every column of every table and view in the given schemas."""
        names = [schema_in_catalog(schema) for schema in schemas]
        rows = self._runner.run(
            "SELECT table_schema, table_name, column_name, full_data_type "
            "FROM information_schema.columns "
            "WHERE array_contains(from_json(:schemas, 'ARRAY<STRING>'), table_schema) "
            "ORDER BY table_schema, table_name, ordinal_position",
            "read the column inventory",
            schemas=json.dumps(names),
        )
        return [
            ColumnInfo(
                table=TableRef(schema_name=f"{CATALOG}.{schema}", table=table),
                name=column,
                data_type=data_type,
            )
            for schema, table, column, data_type in rows
        ]
