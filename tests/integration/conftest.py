"""The logins that every integration test shares, and the demo put back after a test."""

from collections.abc import Iterator

import pytest

from auditor.adapters.databricks.lakehouse import Lakehouse
from auditor.adapters.databricks.sql_runner import SqlRunner, owner_client, restricted_client
from auditor.config import Settings, load_settings


@pytest.fixture(scope="session")
def settings() -> Settings:
    return load_settings(google=False)


@pytest.fixture(scope="session")
def owner(settings: Settings) -> SqlRunner:
    return SqlRunner(owner_client(settings), settings.warehouse_id)


@pytest.fixture(scope="session")
def restricted(settings: Settings) -> SqlRunner:
    return SqlRunner(restricted_client(settings), settings.warehouse_id)


SAVED = [
    "gold.review_queue",
    "audit.runs",
    "audit.run_findings",
    "audit.column_inventory",
    "audit.profiles",
    "audit.table_coverage",
]
FINGERPRINT = (
    "SELECT sha2(to_json(sort_array(collect_list(to_json(struct(*))))), 256) FROM gold.review_queue"
)


@pytest.fixture(scope="module")
def restored(owner: SqlRunner, settings: Settings) -> Iterator[None]:
    """Put the queue and the runs back as they were, so test audits never enter the history.

    A decision made in the queue while the tests run would be lost.
    """
    Lakehouse(owner_client(settings), owner, settings.restricted_client_id).set_up_audit()
    versions = {
        table: owner.count(
            f"SELECT max(version) FROM (DESCRIBE HISTORY {table})", f"version of {table}"
        )
        for table in SAVED
    }
    before = owner.run(FINGERPRINT, "fingerprint")
    try:
        yield
    finally:
        for table, version in versions.items():
            owner.run(f"RESTORE TABLE {table} TO VERSION AS OF {version}", f"restore {table}")
        assert owner.run(FINGERPRINT, "fingerprint") == before
