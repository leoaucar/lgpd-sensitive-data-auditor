"""Runs SQL on the Databricks warehouse, and only against the demo catalog."""

import re
import time

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors.base import DatabricksError
from databricks.sdk.service.sql import (
    ExecuteStatementRequestOnWaitTimeout,
    StatementParameterListItem,
    StatementResponse,
    StatementState,
)

from auditor.config import CATALOG, Settings

RUNNING = (StatementState.PENDING, StatementState.RUNNING)
MAX_SECONDS = 300

# Only the start of a message counts, because text further in could be a value from the data.
ERROR_CLASS = re.compile(r"\[([A-Z0-9_.]+)\]|(PERMISSION_DENIED):")


class QueryFailed(Exception):
    """A failed statement, reduced to what it was doing and the error class."""

    def __init__(self, label: str, error_class: str) -> None:
        super().__init__(f"{label}: {error_class}")
        self.label = label
        self.error_class = error_class


def owner_client(settings: Settings) -> WorkspaceClient:
    """Sign in as the owner, through the browser when there is no recent login."""
    return WorkspaceClient(host=settings.databricks_host, auth_type="external-browser")


def restricted_client(settings: Settings) -> WorkspaceClient:
    """Sign in as the restricted identity."""
    return WorkspaceClient(
        host=settings.databricks_host,
        client_id=settings.restricted_client_id,
        client_secret=settings.restricted_client_secret,
        auth_type="oauth-m2m",
    )


class SqlRunner:
    """Runs statements in the demo catalog, so SQL can say `silver.pessoas`."""

    def __init__(self, client: WorkspaceClient, warehouse_id: str, catalog: str = CATALOG) -> None:
        # REVIEW: this is what stops the auditor from ever running on another database.
        if catalog != CATALOG:
            raise ValueError(f"refusing to run: the catalog must be {CATALOG}")
        self._client = client
        self._warehouse_id = warehouse_id

    def run(self, statement: str, label: str, **params: str) -> list[list[str]]:
        """Run one statement and return its rows as text. The label describes it in errors."""
        return self._run(statement, label, CATALOG, params)

    def create_catalog(self, comment: str) -> None:
        """Create the demo catalog if it is missing. Nothing else runs outside the catalog."""
        statement = f"CREATE CATALOG IF NOT EXISTS {CATALOG} COMMENT '{comment}'"
        self._run(statement, "create catalog", None, {})

    def _run(
        self, statement: str, label: str, catalog: str | None, params: dict[str, str]
    ) -> list[list[str]]:
        # REVIEW: Databricks messages can quote the value that caused the error, so only the
        # error class is kept. `from None` also drops the original from the traceback.
        try:
            response = self._execute(statement, catalog, params)
        except DatabricksError as error:
            raise QueryFailed(label, error.error_code or type(error).__name__) from None
        status = response.status
        if status is None or status.state != StatementState.SUCCEEDED:
            message = status.error.message if status and status.error else None
            found = ERROR_CLASS.match(message or "")
            state = status.state.value if status and status.state else "UNKNOWN"
            raise QueryFailed(label, found.group(1) or found.group(2) if found else state)
        return (response.result.data_array if response.result else None) or []

    def scalar(self, statement: str, label: str, **params: str) -> str:
        """Run a statement that returns one value."""
        return self.run(statement, label, **params)[0][0]

    def count(self, statement: str, label: str, **params: str) -> int:
        """Run a statement that returns one number."""
        return int(self.scalar(statement, label, **params))

    def _execute(
        self, statement: str, catalog: str | None, params: dict[str, str]
    ) -> StatementResponse:
        api = self._client.statement_execution
        response = api.execute_statement(
            statement=statement,
            warehouse_id=self._warehouse_id,
            catalog=catalog,
            parameters=[StatementParameterListItem(name=k, value=v) for k, v in params.items()],
            wait_timeout="50s",
            on_wait_timeout=ExecuteStatementRequestOnWaitTimeout.CONTINUE,
        )
        deadline = time.monotonic() + MAX_SECONDS
        while response.status and response.status.state in RUNNING and response.statement_id:
            if time.monotonic() > deadline:
                api.cancel_execution(response.statement_id)
                break
            time.sleep(2)
            response = api.get_statement(response.statement_id)
        return response
