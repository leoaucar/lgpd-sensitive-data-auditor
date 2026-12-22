"""Everything the agent can do: three ways to read, and one way to submit."""

from pydantic import Field, ValidationError

from auditor.agent.checks import Item, Name, Reason, Snapshot, Suggestion, check
from auditor.agent.policy import PolicySearch
from auditor.core.models import (
    ColumnInfo,
    ColumnProtection,
    Model,
    TableRef,
    ToolCall,
    ToolResult,
    ToolSpec,
)


class TableArgs(Model):
    """Arguments of `list_columns`."""

    table: Name = Field(description="Full table name")


class ColumnArgs(TableArgs):
    """Arguments of `get_profile`."""

    column: Name


class SearchArgs(Model):
    """Arguments of `search_policy`."""

    question: str = Field(min_length=1, max_length=300, description="Keywords in Portuguese")


READ_TOOLS = [
    ToolSpec(
        name="list_columns",
        description="Lists a table's columns, with their types, tags and masks.",
        parameters=TableArgs.model_json_schema(),
    ),
    ToolSpec(
        name="get_profile",
        description="Returns the measurements of one column: counts, lengths and character "
        "shape. Values are never available.",
        parameters=ColumnArgs.model_json_schema(),
    ),
    ToolSpec(
        name="search_policy",
        description="Returns the three provisions that share the most words with the question. "
        "Only exact words match, so try the law's own terms.",
        parameters=SearchArgs.model_json_schema(),
    ),
]
SUBMIT_TOOLS = {
    "explain": ToolSpec(
        name="submit_explanation",
        description="Submits the explanation and proposed fix of the finding you were given.",
        parameters=Suggestion.model_json_schema(),
    ),
    "look": ToolSpec(
        name="submit_finding",
        description="Reports that the column you were given probably holds personal data. "
        "Don't call it if there is no good reason to think so.",
        parameters=Suggestion.model_json_schema(),
    ),
}


class Toolbox:
    """The tools of one conversation, about one item."""

    def __init__(self, item: Item, snapshot: Snapshot, search: PolicySearch) -> None:
        self.specs = [*READ_TOOLS, SUBMIT_TOOLS[item.kind]]
        self.accepted: Suggestion | None = None
        self.rejections: list[Reason] = []
        self._item = item
        self._snapshot = snapshot
        self._search = search
        self._retrieved: set[str] = set()

    # REVIEW: the names come from the model, which may have read instructions hidden in a column
    # name. They are only compared with what the audit recorded. No query is ever built from them.
    def run(self, call: ToolCall) -> ToolResult:
        """Run one tool call. A wrong call gets an error as its answer, and does nothing."""
        try:
            if call.name == "list_columns":
                result = self._list_columns(TableArgs.model_validate(call.args))
            elif call.name == "get_profile":
                result = self._get_profile(ColumnArgs.model_validate(call.args))
            elif call.name == "search_policy":
                result = self._search_policy(SearchArgs.model_validate(call.args))
            elif call.name == self.specs[-1].name:
                result = self._submit(call.args)
            else:
                result = {"error": "unknown_tool"}
        except ValidationError:
            result = {"error": "bad_arguments"}
        return ToolResult(name=call.name, result=result)

    def _list_columns(self, args: TableArgs) -> dict[str, object]:
        """Describe a table's columns, as the audit saw them."""
        columns = [c for c in self._snapshot.columns if c.table.full_name == args.table]
        if not columns:
            return {"error": "unknown_name"}
        return {
            "inventory_id": self._snapshot.audit_run_id,
            "columns": [self._describe(column) for column in columns],
        }

    def _describe(self, column: ColumnInfo) -> dict[str, object]:
        """Describe one column, with the tags and mask found on it."""
        protections = self._snapshot.protections.get(column.table, {})
        protection = protections.get(column.name, ColumnProtection())
        return {
            "name": column.name,
            "type": column.data_type,
            "tags": protection.tags,
            "mask": protection.mask_name,
        }

    def _get_profile(self, args: ColumnArgs) -> dict[str, object]:
        """Return the measurements of a column and the size of its table."""
        if not self._snapshot.has_column(args.table, args.column):
            return {"error": "unknown_name"}
        schema, _, table = args.table.rpartition(".")
        profile = self._snapshot.profiles.get(TableRef(schema_name=schema, table=table))
        if profile is None:
            return {"error": "not_checked"}
        measured = next((c for c in profile.columns if c.column == args.column), None)
        return {
            "profile_id": profile.profile_id,
            "row_count": profile.row_count,
            "smallest_group": profile.smallest_group,
            "column": measured.model_dump(mode="json") if measured else None,
        }

    def _search_policy(self, args: SearchArgs) -> dict[str, object]:
        """Search the policy, and remember what was returned, because only that can be cited."""
        found = self._search.search(args.question)
        self._retrieved |= {provision.id for provision in found}
        fields = {"id", "kind", "source", "context", "text"}
        return {"provisions": [p.model_dump(mode="json", include=fields) for p in found]}

    def _submit(self, args: dict[str, object]) -> dict[str, object]:
        """Check a suggestion, and keep it or say why not."""
        outcome = check(args, self._item, self._snapshot, self._retrieved)
        if isinstance(outcome, Reason):
            self.rejections.append(outcome)
            return {"rejected": outcome.value}
        self.accepted = outcome
        return {"accepted": True}
