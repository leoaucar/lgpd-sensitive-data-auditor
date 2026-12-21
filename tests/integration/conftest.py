"""The logins that every integration test shares."""

import pytest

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
