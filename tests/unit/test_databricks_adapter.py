"""The Databricks code refuses other catalogs and leaks nothing in errors. No network needed."""

import json
import os
import traceback
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from databricks.sdk.errors.base import DatabricksError
from databricks.sdk.service.sql import (
    ServiceError,
    StatementResponse,
    StatementState,
    StatementStatus,
)

from auditor.adapters.databricks.lakehouse import (
    AFTER_BRONZE,
    BRONZE,
    DETECTOR_PATTERNS,
    SQL,
    Lakehouse,
    WrongDataset,
    read_statements,
)
from auditor.adapters.databricks.sql_runner import QueryFailed, SqlRunner
from auditor.config import ConfigError, Settings, check_google_login, load_settings

CLIENT_ID = "00000000-0000-0000-0000-000000000000"
SECRET_VALUE = "a-value-from-a-column"


def failed(message: str) -> StatementResponse:
    status = StatementStatus(state=StatementState.FAILED, error=ServiceError(message=message))
    return StatementResponse(status=status)


def failing_runner(outcome: Any) -> SqlRunner:
    client = MagicMock()
    client.statement_execution.execute_statement.side_effect = [outcome]
    return SqlRunner(client, "warehouse")


@pytest.mark.parametrize("catalog", ["workspace", "main", "LGPD_DEMO_SYNTHETIC", ""])
def test_any_other_catalog_is_refused(catalog: str) -> None:
    with pytest.raises(ValueError, match="refusing to run"):
        SqlRunner(MagicMock(), "warehouse", catalog)


@pytest.mark.parametrize(
    ("outcome", "error_class"),
    [
        (failed(f"[CAST_INVALID_INPUT] '{SECRET_VALUE}' is wrong"), "CAST_INVALID_INPUT"),
        (failed(SECRET_VALUE), "FAILED"),
        (failed("PERMISSION_DENIED: no USE SCHEMA"), "PERMISSION_DENIED"),
        (failed("Bad row [F32.1] in file"), "FAILED"),
        (DatabricksError(SECRET_VALUE, error_code="PERMISSION_DENIED"), "PERMISSION_DENIED"),
    ],
)
def test_an_error_keeps_only_its_class(outcome: Any, error_class: str) -> None:
    with pytest.raises(QueryFailed) as caught:
        failing_runner(outcome).run("SELECT 1", "read x")
    assert str(caught.value) == f"read x: {error_class}"
    printed = "".join(traceback.format_exception(caught.value))
    assert SECRET_VALUE not in printed


def test_every_sql_file_is_used_and_has_its_values() -> None:
    values = dict.fromkeys(
        ["owner_login", "restricted_id", "volume", "file_name", "secret_scope", "secret_key"], "x"
    )
    values |= DETECTOR_PATTERNS  # they hold braces, and must not look like placeholders
    tables = [table for step in [BRONZE, *AFTER_BRONZE] for table in step]
    expected = {SQL / "setup" / "setup.sql"}
    expected |= {SQL / "audit" / "tables.sql", SQL / "audit" / "functions.sql"}
    expected |= {SQL / "audit" / "agent.sql"}
    for table in tables:
        schema, name = table.split(".")
        expected |= {SQL / schema / f"{name}.create.sql", SQL / schema / f"{name}.load.sql"}
    assert set(SQL.rglob("*.sql")) == expected
    assert all(read_statements(path, values) for path in expected)


def test_a_sql_file_is_split_and_its_comments_removed(tmp_path: Path) -> None:
    path = tmp_path / "x.sql"
    path.write_text("-- note;\nSELECT 'a;b',\n  {{n}};\n\nSELECT 2;\n", encoding="utf-8")
    assert read_statements(path, {"n": "1"}) == ["SELECT 'a;b',\n  1", "SELECT 2"]
    with pytest.raises(ValueError, match="no value for"):
        read_statements(path, {})


def test_a_table_is_removed_if_its_tags_could_not_be_set() -> None:
    runner = MagicMock()
    runner.count.return_value = 0
    runner.run.side_effect = [None, QueryFailed("tag", "DENIED"), None]
    with pytest.raises(QueryFailed):
        Lakehouse(MagicMock(), runner, CLIENT_ID)._build_table("silver.familias", {})
    assert runner.run.call_args.args[0] == "DROP TABLE IF EXISTS silver.familias"


def test_a_second_dataset_is_refused() -> None:
    runner = MagicMock()
    runner.count.return_value = 1
    names = {"pessoas": "a.csv", "familias": "b.csv", "atendimentos": "c.csv"}
    with pytest.raises(WrongDataset, match="reset"):
        Lakehouse(MagicMock(), runner, CLIENT_ID).check_dataset(names)


@pytest.mark.parametrize("exists", [True, False])
def test_an_existing_key_is_never_replaced(exists: bool) -> None:
    client = MagicMock()
    secret = MagicMock(key="cpf_hmac_key")
    client.secrets.list_secrets.return_value = [secret] if exists else []
    Lakehouse(client, MagicMock(), CLIENT_ID)._ensure_key()
    assert client.secrets.put_secret.called is not exists


def test_the_restricted_id_cannot_carry_sql() -> None:
    with pytest.raises(ValueError, match="not a client ID"):
        Lakehouse(MagicMock(), MagicMock(), "x` WITH GRANT OPTION; --")


def test_settings_never_print_the_secret() -> None:
    settings = Settings("host", "wh", CLIENT_ID, SECRET_VALUE, "project", "bucket")
    assert SECRET_VALUE not in repr(settings)


def test_google_settings_are_only_needed_for_the_bucket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "environ", {})
    file = tmp_path / "test.env"
    names = ["DATABRICKS_HOST", "DATABRICKS_WAREHOUSE_ID"]
    names += ["RESTRICTED_CLIENT_ID", "RESTRICTED_CLIENT_SECRET"]
    file.write_text("".join(f"{name}=x\n" for name in names), encoding="utf-8")
    assert load_settings(google=False, env_file=file).bucket == ""
    with pytest.raises(ConfigError, match="GOOGLE_CLOUD_PROJECT is missing"):
        load_settings(google=True, env_file=file)


def test_gemini_needs_the_project_but_no_bucket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "environ", {})
    file = tmp_path / "test.env"
    names = ["DATABRICKS_HOST", "DATABRICKS_WAREHOUSE_ID", "GOOGLE_CLOUD_PROJECT"]
    names += ["RESTRICTED_CLIENT_ID", "RESTRICTED_CLIENT_SECRET"]
    file.write_text("".join(f"{name}=x\n" for name in names), encoding="utf-8")
    settings = load_settings(google=True, env_file=file)
    assert (settings.google_project, settings.bucket) == ("x", "")
    assert settings.gemini_model == "gemini-3.5-flash-lite"
    with pytest.raises(ConfigError, match="GCS_BUCKET is missing"):
        load_settings(google=True, bucket=True, env_file=file)


def test_a_google_login_of_another_project_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    login = tmp_path / "application_default_credentials.json"
    login.write_text('{"quota_project_id": "this-project"}', encoding="utf-8")
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)
    monkeypatch.setenv("CLOUDSDK_CONFIG", str(tmp_path))
    check_google_login("this-project")
    with pytest.raises(ConfigError, match="other than"):
        check_google_login("another-project")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", "x")
    with pytest.raises(ConfigError, match="would replace"):
        check_google_login("this-project")


GITHUB_LOGIN = {
    "type": "external_account",
    "audience": "//iam.googleapis.com/projects/1/locations/global/workloadIdentityPools/a",
    "token_url": "https://sts.googleapis.com/v1/token",
    "credential_source": {"url": "https://example.test/token"},
}


@pytest.mark.parametrize(
    ("change", "on_github", "accepted"),
    [
        ({}, "true", True),
        ({}, "", False),  # the same file on someone's computer
        ({"type": "service_account", "private_key": "x"}, "true", False),
        ({"private_key": "x"}, "true", False),
        ({"type": "authorized_user"}, "true", False),
        ({"token_url": "https://example.test"}, "true", False),
        ({"credential_source": {"executable": {"command": "x"}}}, "true", False),
        ({"service_account_impersonation_url": "https://example.test"}, "true", False),
    ],
)
def test_v15_only_the_login_of_github_is_accepted_and_never_a_stored_key(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: dict[str, Any],
    on_github: str,
    accepted: bool,
) -> None:
    file = tmp_path / "login.json"
    file.write_text(json.dumps(GITHUB_LOGIN | change), encoding="utf-8")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(file))
    monkeypatch.setenv("GITHUB_ACTIONS", on_github)
    if accepted:
        check_google_login("project")
    else:
        with pytest.raises(ConfigError, match="would replace"):
            check_google_login("project")
