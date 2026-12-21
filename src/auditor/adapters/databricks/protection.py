"""Reads which tags and masks are really applied, whatever the contract says."""

from auditor.adapters.databricks.metadata import schema_in_catalog
from auditor.adapters.databricks.sql_runner import SqlRunner
from auditor.core.models import ColumnProtection, TableRef

# Every column gives one row, so an unprotected column is reported as such, not left out.
QUERY = """
SELECT column_name, 'column' AS kind, NULL AS name, NULL AS value
FROM information_schema.columns WHERE table_schema = :schema AND table_name = :table
UNION ALL
SELECT column_name, 'tag', tag_name, tag_value
FROM information_schema.column_tags WHERE schema_name = :schema AND table_name = :table
UNION ALL
SELECT column_name, 'mask', mask_name, NULL
FROM information_schema.column_masks WHERE table_schema = :schema AND table_name = :table
"""


class DatabricksProtection:
    """The tags and masks that Unity Catalog applies."""

    def __init__(self, runner: SqlRunner) -> None:
        self._runner = runner

    def get_protection(self, table: TableRef) -> dict[str, ColumnProtection]:
        """Return the protection of each column, by column name."""
        rows = self._runner.run(
            QUERY,
            f"read the protection of {table.full_name}",
            schema=schema_in_catalog(table.schema_name),
            table=table.table,
        )
        tags: dict[str, dict[str, str]] = {}
        masks: dict[str, str] = {}
        for column, kind, name, value in rows:
            found = tags.setdefault(column, {})
            if kind == "tag":
                found[name] = value or ""  # a tag can have no value
            elif kind == "mask":
                masks[column] = name
        return {
            column: ColumnProtection(tags=found, mask_name=masks.get(column))
            for column, found in tags.items()
        }
