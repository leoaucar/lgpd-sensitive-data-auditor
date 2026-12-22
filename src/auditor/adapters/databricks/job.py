"""Starts the audit job as the restricted identity, and waits for it."""

import time

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors.base import DatabricksError
from databricks.sdk.service.jobs import Run, RunResultState

JOB_NAME = "lgpd-auditor-weekly-audit"
MAX_SECONDS = 1_200
WAIT_SECONDS = 10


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
