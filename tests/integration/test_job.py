"""Checks V12 and V13 of routine_inspections: the weekly job on Databricks.

Run from the owner's machine, after `auditor deploy` and one `auditor inspect`:
    uv run pytest tests/integration/test_job.py

It makes no audit. It looks at the latest run of the job, and tries what must be refused.
"""

import time

import pytest
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import PermissionDenied
from databricks.sdk.service import jobs

from auditor.adapters.databricks.job import JOB_NAME, WAREHOUSE
from auditor.adapters.databricks.lakehouse import SECRET_SCOPE
from auditor.adapters.databricks.sql_runner import SqlRunner, owner_client, restricted_client
from auditor.config import Settings

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


@pytest.fixture(scope="module")
def as_owner(settings: Settings) -> WorkspaceClient:
    return owner_client(settings)


@pytest.fixture(scope="module")
def as_restricted(settings: Settings) -> WorkspaceClient:
    return restricted_client(settings)


@pytest.fixture(scope="module")
def job_id(as_owner: WorkspaceClient) -> int:
    [job] = as_owner.jobs.list(name=JOB_NAME)
    assert job.job_id
    return job.job_id


def test_v12_the_job_ran_as_the_owner_with_the_deployed_code(
    as_owner: WorkspaceClient, job_id: int
) -> None:
    runs = as_owner.jobs.list_runs(job_id=job_id, completed_only=True)
    assert any(r.state and r.state.result_state == jobs.RunResultState.SUCCESS for r in runs)
    # Compared here and not in the assert, so a failure prints no login.
    ran_as_owner = (
        as_owner.jobs.get(job_id).run_as_user_name == as_owner.current_user.me().user_name
    )
    assert ran_as_owner


def test_v12_only_the_restricted_identity_started_it(
    owner: SqlRunner, settings: Settings, job_id: int
) -> None:
    """Only the audit log has this. A run's `creator_user_name` is the owner of the job."""
    rows = owner.run(
        "SELECT DISTINCT user_identity.email FROM system.access.audit "
        "WHERE service_name = 'jobs' AND action_name = 'runNow' "
        "AND event_date >= current_date() - 7 AND request_params.job_id = :job_id",
        "read who started the job",
        job_id=str(job_id),
    )
    if not rows:
        pytest.skip("Databricks hasn't written the audit log yet. It can take some minutes")
    only_restricted = rows == [[settings.restricted_client_id]]
    assert only_restricted


def test_v13_the_restricted_identity_cannot_change_the_job(
    as_restricted: WorkspaceClient, settings: Settings, job_id: int
) -> None:
    me = settings.restricted_client_id
    assert as_restricted.jobs.get(job_id).job_id == job_id  # it can see it
    more = jobs.JobAccessControlRequest(
        service_principal_name=me, permission_level=jobs.JobPermissionLevel.CAN_MANAGE
    )
    run_as_me = jobs.JobSettings(run_as=jobs.JobRunAs(service_principal_name=me))
    with pytest.raises(PermissionDenied):
        as_restricted.jobs.update(job_id, new_settings=jobs.JobSettings(timeout_seconds=901))
    with pytest.raises(PermissionDenied):
        as_restricted.jobs.update(job_id, new_settings=run_as_me)
    with pytest.raises(PermissionDenied):
        as_restricted.jobs.update_permissions(str(job_id), access_control_list=[more])


def test_v13_the_restricted_identity_cannot_read_or_change_the_settings(
    as_restricted: WorkspaceClient,
) -> None:
    with pytest.raises(PermissionDenied):
        as_restricted.secrets.get_secret(SECRET_SCOPE, WAREHOUSE)
    with pytest.raises(PermissionDenied):
        as_restricted.secrets.put_secret(SECRET_SCOPE, "never_written", string_value="x")


def test_a_run_with_a_parameter_stops_before_any_audit(
    as_restricted: WorkspaceClient, owner: SqlRunner, job_id: int
) -> None:
    count = "SELECT count(*) FROM audit.runs"
    before = owner.count(count, "count the runs")
    run_id = as_restricted.jobs.run_now(job_id, python_params=["--anything"]).run_id
    deadline = time.monotonic() + 300
    while not (run := as_restricted.jobs.get_run(run_id)).end_time:
        assert time.monotonic() < deadline
        time.sleep(5)
    assert run.state and run.state.result_state == jobs.RunResultState.FAILED
    assert owner.count(count, "count the runs") == before
