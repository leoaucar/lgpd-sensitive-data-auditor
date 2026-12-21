# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "databricks-sdk==0.179.0",
#   "google-genai==3.12.0",
#   "python-dotenv==1.2.4",
# ]
# ///
"""Task T0: test each uncertain platform feature before anything depends on it.

Run from the repo root:  uv run scripts/platform_check.py

Prints pass, FAIL or not run for each check, with the error class only. Error messages
are never printed, because Databricks can quote data values and logins in them.

Leaves behind only the empty demo catalog. Everything else lives in a schema and a secret
scope with random names, both removed at the end.
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import (
    ExecuteStatementRequestOnWaitTimeout,
    StatementParameterListItem,
    StatementState,
)
from dotenv import load_dotenv
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent
CATALOG = "lgpd_demo_synthetic"
FALLBACK_CATALOG = "workspace"
CATALOG_COMMENT = "SYNTHETIC DATA ONLY. Demo catalog of the LGPD Sensitive-Data Auditor."
GEMINI_MODELS = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]  # first choice, fallback
SECRET_KEY_NAME = "hmac_key"

REQUIRED_SETTINGS = [
    "DATABRICKS_HOST",
    "DATABRICKS_WAREHOUSE_ID",
    "GOOGLE_CLOUD_PROJECT",
    "CLOUDSDK_CONFIG",
]


class CheckFailed(Exception):
    """A check that ran and gave the wrong answer. The message is ours, so it is safe to print."""


class QueryFailed(Exception):
    """A failed SQL statement, reduced to its error class."""

    def __init__(self, error_class: str) -> None:
        super().__init__(error_class)
        self.error_class = error_class


@dataclass
class Result:
    name: str
    status: str
    detail: str


# --- Settings and logins ---------------------------------------------------------------


def load_settings() -> None:
    """Load .env and stop if a setting is missing or Google would use another login."""
    # REVIEW: override=True makes .env win over the shell, so a work CLOUDSDK_CONFIG can't leak in.
    load_dotenv(ROOT / ".env", override=True)
    missing = [name for name in REQUIRED_SETTINGS if not os.environ.get(name)]
    if missing:
        sys.exit(f"Missing in .env: {', '.join(missing)}")
    if os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
        sys.exit("GOOGLE_APPLICATION_CREDENTIALS is set and would replace this project's login.")

    login_file = Path(os.environ["CLOUDSDK_CONFIG"]) / "application_default_credentials.json"
    if not login_file.is_file():
        sys.exit("No Google login in the CLOUDSDK_CONFIG folder.")
    login_project = json.loads(login_file.read_text(encoding="utf-8")).get("quota_project_id")
    if login_project != os.environ["GOOGLE_CLOUD_PROJECT"]:
        sys.exit("The Google login belongs to a project other than GOOGLE_CLOUD_PROJECT.")


def owner_client() -> WorkspaceClient:
    """Sign in as the owner through the browser."""
    return WorkspaceClient(host=os.environ["DATABRICKS_HOST"], auth_type="external-browser")


def restricted_client() -> WorkspaceClient | None:
    """Sign in as the restricted identity, or return None if it isn't in .env yet."""
    client_id = os.environ.get("RESTRICTED_CLIENT_ID")
    client_secret = os.environ.get("RESTRICTED_CLIENT_SECRET")
    if not client_id or not client_secret:
        return None
    # REVIEW: these aren't named DATABRICKS_CLIENT_ID/SECRET, because the SDK reads those by
    # itself and could sign the owner in as the restricted identity without saying so.
    return WorkspaceClient(
        host=os.environ["DATABRICKS_HOST"],
        client_id=client_id,
        client_secret=client_secret,
        auth_type="oauth-m2m",
    )


def run_sql(client: WorkspaceClient, statement: str, **params: str) -> list[list[str]]:
    """Run one statement and return its rows. Failures carry the error class only."""
    response = client.statement_execution.execute_statement(
        statement=statement,
        warehouse_id=os.environ["DATABRICKS_WAREHOUSE_ID"],
        parameters=[StatementParameterListItem(name=k, value=v) for k, v in params.items()],
        wait_timeout="50s",
        on_wait_timeout=ExecuteStatementRequestOnWaitTimeout.CANCEL,
    )
    status = response.status
    if status is None or status.state != StatementState.SUCCEEDED:
        message = status.error.message if status and status.error else ""
        found = re.search(r"\[([A-Z0-9_.]+)\]", message or "")
        state = status.state.value if status and status.state else "UNKNOWN"
        raise QueryFailed(found.group(1) if found else state)
    return (response.result.data_array if response.result else None) or []


def scalar(client: WorkspaceClient, statement: str, **params: str) -> str:
    """Run a statement that returns one value."""
    return run_sql(client, statement, **params)[0][0]


def error_class(error: Exception) -> str:
    """Describe an error without its message."""
    if isinstance(error, (CheckFailed, QueryFailed)):
        return str(error)
    parts = [type(error).__name__]
    for attribute in ("error_code", "code", "status"):
        value = getattr(error, attribute, None)
        if isinstance(value, (str, int)):
            parts.append(str(value))
    reason = re.search(r"'reason': '([A-Z_]+)'", str(getattr(error, "details", "")))
    if reason:
        parts.append(reason.group(1))
    return " ".join(parts)


# --- One function per check. Each returns a short detail, or raises. --------------------


def check_catalog(owner: WorkspaceClient) -> str:
    """Create the demo catalog from SQL."""
    if run_sql(owner, f"SHOW CATALOGS LIKE '{CATALOG}'"):
        return "already there from an earlier run"
    run_sql(owner, f"CREATE CATALOG {CATALOG} COMMENT '{CATALOG_COMMENT}'")
    return "created"


def check_hmac(owner: WorkspaceClient) -> str:
    """The built-in hmac() gives the same answer as Python's."""
    expected = hmac.new(b"test-key", b"test-message", hashlib.sha256).hexdigest()
    actual = scalar(owner, "SELECT lower(hex(hmac('test-key', 'test-message')))")
    if actual != expected:
        raise CheckFailed("result differs from Python's HMAC-SHA256")
    return "same result as Python's HMAC-SHA256"


def check_secret(owner: WorkspaceClient, scope: str) -> str:
    """Store a throwaway key in a secret scope and use it from SQL."""
    key = secrets.token_hex(32)
    owner.secrets.create_scope(scope=scope)
    owner.secrets.put_secret(scope=scope, key=SECRET_KEY_NAME, string_value=key)
    # REVIEW: the key is used inside SQL and only the token comes back, so it never
    # appears in the query text, the query history or our output.
    actual = scalar(
        owner, f"SELECT lower(hex(hmac(secret('{scope}', '{SECRET_KEY_NAME}'), 'test-message')))"
    )
    if actual != hmac.new(key.encode(), b"test-message", hashlib.sha256).hexdigest():
        raise CheckFailed("secret() returned a different value")
    return "key read by secret() inside hmac()"


def check_mask(owner: WorkspaceClient, schema: str) -> str:
    """A mask that lets the owner through, and one that lets nobody through."""
    login = scalar(owner, "SELECT session_user()").replace("\\", "\\\\").replace("'", "\\'")
    run_sql(
        owner,
        f"CREATE FUNCTION {schema}.mask_owner(value STRING) RETURNS STRING "
        f"RETURN CASE WHEN session_user() = '{login}' THEN value ELSE '***' END",
    )
    run_sql(
        owner,
        f"CREATE FUNCTION {schema}.mask_all(value STRING) RETURNS STRING "
        f"RETURN CASE WHEN session_user() = 'nobody' THEN value ELSE '***' END",
    )
    run_sql(
        owner,
        f"CREATE TABLE {schema}.masked "
        f"(a STRING MASK {schema}.mask_owner, b STRING MASK {schema}.mask_all)",
    )
    run_sql(owner, f"INSERT INTO {schema}.masked VALUES ('synthetic', 'synthetic')")
    if run_sql(owner, f"SELECT a, b FROM {schema}.masked") != [["synthetic", "***"]]:
        raise CheckFailed("the owner didn't see exactly one real and one masked value")
    return "owner sees the value, anyone else would see ***"


def check_insert_overwrite(owner: WorkspaceClient, schema: str) -> str:
    """INSERT OVERWRITE replaces the rows but keeps the column's tag and mask."""
    table = f"{schema}.overwritten"
    run_sql(
        owner,
        f"CREATE FUNCTION {schema}.mask_overwrite(value STRING) RETURNS STRING RETURN '***'",
    )
    run_sql(owner, f"CREATE TABLE {table} (id INT, a STRING MASK {schema}.mask_overwrite)")
    run_sql(owner, f"ALTER TABLE {table} ALTER COLUMN a SET TAGS ('lgpd_class' = 'sensivel')")
    run_sql(owner, f"INSERT INTO {table} VALUES (1, 'old')")

    def state() -> list[list[str]]:
        catalog, schema_name = schema.split(".")
        tag = scalar(
            owner,
            f"SELECT count(*) FROM {catalog}.information_schema.column_tags "
            "WHERE schema_name = :s AND table_name = 'overwritten' AND column_name = 'a' "
            "AND tag_name = 'lgpd_class' AND tag_value = 'sensivel'",
            s=schema_name,
        )
        return [[tag], *run_sql(owner, f"SELECT id, a FROM {table} ORDER BY id")]

    if state() != [["1"], ["1", "***"]]:
        raise CheckFailed("the tag or mask was missing before the overwrite")
    run_sql(owner, f"INSERT OVERWRITE {table} VALUES (2, 'new'), (3, 'new')")
    if state() != [["1"], ["2", "***"], ["3", "***"]]:
        raise CheckFailed("the rows, the tag or the mask are wrong after the overwrite")
    return "rows replaced, tag and mask kept"


def check_sql_function(owner: WorkspaceClient, schema: str) -> str:
    """A custom SQL function that loops over digits, as the CPF check in T4 will."""
    run_sql(
        owner,
        f"CREATE FUNCTION {schema}.digit_sum(value STRING) RETURNS INT RETURN "
        "aggregate(transform(sequence(1, length(value)), "
        "i -> CAST(substring(value, i, 1) AS INT)), 0, (total, digit) -> total + digit)",
    )
    if scalar(owner, f"SELECT {schema}.digit_sum('12345')") != "15":
        raise CheckFailed("the function gave a wrong result")
    return "created and called"


def check_restricted(
    owner: WorkspaceClient, restricted: WorkspaceClient, schema: str, scope: str
) -> str:
    """The restricted identity signs in, is refused by default, and sees masked values."""
    catalog = schema.split(".")[0]
    principal = scalar(restricted, "SELECT session_user()")
    if principal != os.environ["RESTRICTED_CLIENT_ID"]:
        raise CheckFailed("signed in as someone other than the restricted identity")

    # REVIEW: only a permission error counts as a refusal. Otherwise a stopped warehouse
    # or a missing table would look like working access control.
    try:
        run_sql(restricted, f"SELECT a, b FROM {schema}.masked")
        raise CheckFailed("read a table without any grant")
    except QueryFailed as error:
        if not error.error_class.startswith("INSUFFICIENT_PERMISSIONS"):
            raise
    try:
        scalar(restricted, f"SELECT secret('{scope}', '{SECRET_KEY_NAME}') IS NOT NULL")
        raise CheckFailed("read the owner's secret")
    except QueryFailed as error:
        if not error.error_class.startswith(("INVALID_SECRET_LOOKUP", "INSUFFICIENT_PERM")):
            raise

    grants = [
        ("USE CATALOG", f"CATALOG {catalog}"),
        ("USE SCHEMA", f"SCHEMA {schema}"),
        ("SELECT", f"TABLE {schema}.masked"),
    ]
    try:
        for privilege, target in grants:
            run_sql(owner, f"GRANT {privilege} ON {target} TO `{principal}`")
        if run_sql(restricted, f"SELECT a, b FROM {schema}.masked") != [["***", "***"]]:
            raise CheckFailed("saw a value the mask should hide")
    finally:
        for privilege, target in grants:
            run_sql(owner, f"REVOKE {privilege} ON {target} FROM `{principal}`")
    return "signs in; refused table and secret; sees *** once granted"


def check_gemini() -> str:
    """The model asks for a tool, gets the answer, and uses it in its reply."""
    client = genai.Client(
        vertexai=True,
        project=os.environ["GOOGLE_CLOUD_PROJECT"],
        location="global",
        http_options=types.HttpOptions(timeout=30_000),
    )
    tool = types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name="get_article_title",
                description="Returns the title of an article of the demo policy.",
                parameters_json_schema={
                    "type": "object",
                    "properties": {"article": {"type": "integer"}},
                    "required": ["article"],
                },
            )
        ]
    )
    config = types.GenerateContentConfig(tools=[tool], max_output_tokens=1024)
    question = types.Content(
        role="user",
        parts=[types.Part(text="What is the title of article 46 of the demo policy?")],
    )
    failures = []
    for model in GEMINI_MODELS:
        try:
            first = client.models.generate_content(model=model, contents=[question], config=config)
            calls = first.function_calls or []
            if [(c.name, c.args) for c in calls] != [("get_article_title", {"article": 46})]:
                raise CheckFailed("didn't call the tool as declared")
            answer = types.Part.from_function_response(
                name="get_article_title", response={"title": "Blue Lantern"}
            )
            second = client.models.generate_content(
                model=model,
                contents=[
                    question,
                    first.candidates[0].content,
                    types.Content(role="user", parts=[answer]),
                ],
                config=config,
            )
            if "Blue Lantern" not in (second.text or ""):
                raise CheckFailed("didn't use the tool's answer")
            before = f"; first choice failed: {failures[0]}" if failures else ""
            return f"{model} called the tool and used its answer{before}"
        except Exception as error:  # noqa: BLE001 - each model's failure is recorded
            failures.append(f"{model}: {error_class(error)}")
    raise CheckFailed("; ".join(failures))


# --- Running ---------------------------------------------------------------------------


def attempt(name: str, check: Callable[[], str]) -> Result:
    """Run one check and turn any error into a recorded failure."""
    try:
        return Result(name, "pass", check())
    except Exception as error:  # noqa: BLE001 - one failed check must not stop the others
        return Result(name, "FAIL", error_class(error))


def clean_up(owner: WorkspaceClient, schema: str, scope: str) -> None:
    """Remove this run's schema and secret scope, and say so if that fails."""
    steps: list[tuple[str, Callable[[], object]]] = [
        (f"schema {schema}", lambda: run_sql(owner, f"DROP SCHEMA IF EXISTS {schema} CASCADE")),
        (f"secret scope {scope}", lambda: owner.secrets.delete_scope(scope=scope)),
    ]
    for label, step in steps:
        try:
            step()
        except Exception as error:  # noqa: BLE001 - try every step
            print(f"Not removed: {label} ({error_class(error)})")


def main() -> int:
    """Run every check and print the results."""
    load_settings()
    started = time.monotonic()
    run_id = secrets.token_hex(4)
    scope = f"platform_check_{run_id}"

    print("Signing in to Databricks. A browser window may open.", flush=True)
    owner = owner_client()
    restricted = restricted_client()

    # Gemini needs nothing from Databricks, so it runs from the start.
    with ThreadPoolExecutor(max_workers=6) as pool:
        gemini = pool.submit(attempt, "Gemini function calling", check_gemini)
        catalog = attempt("Create a catalog from SQL", lambda: check_catalog(owner))
        schema = f"{CATALOG if catalog.status == 'pass' else FALLBACK_CATALOG}.{scope}"
        try:
            run_sql(owner, f"CREATE SCHEMA {schema} COMMENT 'Synthetic. Temporary platform check.'")
            checks: list[tuple[str, Callable[[], str]]] = [
                ("Secret scope and secret() in SQL", lambda: check_secret(owner, scope)),
                ("Built-in hmac()", lambda: check_hmac(owner)),
                ("Column mask with session_user()", lambda: check_mask(owner, schema)),
                (
                    "INSERT OVERWRITE keeps tags and masks",
                    lambda: check_insert_overwrite(owner, schema),
                ),
                ("Custom SQL function", lambda: check_sql_function(owner, schema)),
            ]
            results = list(pool.map(lambda check: attempt(*check), checks))

            # Runs last, because it uses the masked table and the secret from the checks above.
            identity = "Service principal with OAuth secret"
            if restricted is None:
                service_principal = Result(identity, "not run", "RESTRICTED_CLIENT_* not in .env")
            else:
                service_principal = attempt(
                    identity, lambda: check_restricted(owner, restricted, schema, scope)
                )
        finally:
            clean_up(owner, schema, scope)
        results = [catalog, service_principal, *results, gemini.result()]

    print()
    for result in results:
        print(f"{result.status:<8} {result.name:<40} {result.detail}")
    print(f"\nFinished in {time.monotonic() - started:.0f}s")
    return 0 if all(result.status == "pass" for result in results) else 1


if __name__ == "__main__":
    sys.exit(main())
