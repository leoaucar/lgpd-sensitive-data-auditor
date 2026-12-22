"""The weekly audit job: starting it from outside, and what it needs to run inside Databricks."""

import base64
import time

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors.base import DatabricksError
from databricks.sdk.service.jobs import Run, RunResultState

from auditor.adapters.databricks.lakehouse import SECRET_SCOPE, Lakehouse
from auditor.adapters.databricks.sql_runner import SqlRunner
from auditor.config import Settings

JOB_NAME = "lgpd-auditor-weekly-audit"
MAX_SECONDS = 1_200
WAIT_SECONDS = 10
WAREHOUSE = "job_warehouse_id"
RESTRICTED = "job_restricted_client_id"


class JobFailed(Exception):
    """The job didn't start or didn't end well. The message never quotes Databricks."""


def run_audit_job(client: WorkspaceClient, max_seconds: int = MAX_SECONDS) -> None:
    """Start the job and return when it succeeds."""
    try:
        jobs = list(client.jobs.list(name=JOB_NAME))
        if len(jobs) != 1 or jobs[0].job_id is None:
            raise JobFailed(f"found {len(jobs)} jobs named {JOB_NAME}, and expected one")
        # REVIEW: no parameters are sent, and the job refuses to run if it gets any.
        run_id = client.jobs.run_now(jobs[0].job_id).run_id
        deadline = time.monotonic() + max_seconds
        while not _is_over(run := client.jobs.get_run(run_id)):
            if time.monotonic() > deadline:
                client.jobs.cancel_run(run_id)
                raise JobFailed(f"cancelled after {max_seconds} seconds")
            time.sleep(WAIT_SECONDS)
    except DatabricksError as error:
        raise JobFailed(error.error_code or type(error).__name__) from None
    result = run.state.result_state if run.state else None
    if result != RunResultState.SUCCESS:
        raise JobFailed(f"the job ended as {result.value if result else 'skipped'}")


def _is_over(run: Run) -> bool:
    """Tell whether a run ended, well or not."""
    state = run.state.life_cycle_state if run.state else None
    return state is not None and state.value in ("TERMINATED", "SKIPPED", "INTERNAL_ERROR")


def save_job_settings(client: WorkspaceClient, settings: Settings) -> None:
    """Keep the two IDs that the job needs where only the owner can read them."""
    # REVIEW: they aren't secret. They are here because whoever starts a job can change its
    # parameters, and the restricted identity must not choose who gets permissions.
    for key, value in (
        (WAREHOUSE, settings.warehouse_id),
        (RESTRICTED, settings.restricted_client_id),
    ):
        client.secrets.put_secret(SECRET_SCOPE, key, string_value=value)


def connect_inside_job() -> tuple[SqlRunner, Lakehouse]:
    """Sign in as whoever the job runs as, which is the owner. There is no login to pass in."""
    client = WorkspaceClient()

    def read(key: str) -> str:
        return base64.b64decode(client.secrets.get_secret(SECRET_SCOPE, key).value or "").decode()

    runner = SqlRunner(client, read(WAREHOUSE))
    return runner, Lakehouse(client, runner, read(RESTRICTED))
