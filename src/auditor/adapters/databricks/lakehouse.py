"""Builds the demo lakehouse from the files in `sql/`, and removes it again."""

import re
import secrets
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from databricks.sdk import WorkspaceClient

from auditor.adapters.databricks.sql_runner import SqlRunner
from auditor.config import CATALOG, ROOT
from auditor.core.detectors import CPF_IN_TEXT, CPF_PATTERN, PHONE_IN_TEXT

SQL = ROOT / "sql"
SCHEMAS = ["bronze", "silver", "gold", "vault", "audit"]
VOLUME = f"/Volumes/{CATALOG}/bronze/landing"
SECRET_SCOPE = "lgpd_auditor"
SECRET_KEY = "cpf_hmac_key"

BRONZE = ["bronze.pessoas", "bronze.familias", "bronze.atendimentos"]
# Tables in the same step don't depend on each other, so they are built at the same time.
AFTER_BRONZE = [
    ["vault.cpf_tokens", "silver.pessoas", "silver.familias", "silver.atendimentos"],
    ["gold.resumo_faixa_etaria", "gold.perfil_territorial"],
]

DETECTOR_PATTERNS = {
    "cpf_pattern": CPF_PATTERN,
    "cpf_in_text": CPF_IN_TEXT,
    "phone_in_text": PHONE_IN_TEXT,
}

# Added to the queue after it was first released, so an older one gets them without a reset.
QUEUE_COLUMNS = {
    "source": "Who found it: rules or agent",
    "explanation": "WRITTEN BY AI. Check it before relying on it",
    "proposed_fix": "WRITTEN BY AI. Never applied automatically",
    "cited_chunks": "The policy provisions that the AI cites",
    "ai_model": "The model that wrote the explanation",
    "explained_run": "The agent run that wrote the explanation",
}


class WrongDataset(Exception):
    """Bronze already holds a different dataset."""


def read_statements(path: Path, values: dict[str, str]) -> list[str]:
    """Fill in a SQL file's {{placeholders}} and split it into statements."""
    text = path.read_text(encoding="utf-8")
    for name, value in values.items():
        text = text.replace(f"{{{{{name}}}}}", value)
    if left := re.search(r"\{\{\w+\}\}", text):
        raise ValueError(f"{path.name}: no value for {left.group()}")
    text = re.sub(r"^\s*--.*$", "", text, flags=re.MULTILINE)
    return [part.strip() for part in re.split(r";\s*$", text, flags=re.MULTILINE) if part.strip()]


class Lakehouse:
    """The five schemas of the demo catalog."""

    def __init__(self, client: WorkspaceClient, runner: SqlRunner, restricted_id: str) -> None:
        if not re.fullmatch(r"[0-9a-fA-F-]{36}", restricted_id):
            raise ValueError("RESTRICTED_CLIENT_ID is not a client ID")
        self._client = client
        self._runner = runner
        self._restricted_id = restricted_id

    def set_up(self) -> None:
        """Create the catalog, schemas, landing Volume, mask, grants and key, where missing."""
        self._runner.create_catalog(
            "SYNTHETIC DATA ONLY. Demo catalog of the LGPD Sensitive-Data Auditor."
        )
        # The login goes only into the mask function in Databricks, never into the repo.
        login = self._runner.scalar("SELECT session_user()", "read owner login")
        self._run_file(
            SQL / "setup" / "setup.sql",
            {
                "owner_login": login.replace("\\", "\\\\").replace("'", "\\'"),
                "restricted_id": self._restricted_id,
            },
        )
        self._ensure_key()

    def set_up_audit(self) -> None:
        """Create the audit tables and the queue where missing, and update the detectors."""
        values = {**DETECTOR_PATTERNS, "restricted_id": self._restricted_id}
        files = [SQL / "audit" / "tables.sql", SQL / "audit" / "functions.sql"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            # list() waits for both files, and raises the error if one failed.
            list(pool.map(lambda path: self._run_file(path, values), files))
        self._extend_queue()
        self._run_file(SQL / "audit" / "agent.sql", {"restricted_id": self._restricted_id})

    def _extend_queue(self) -> None:
        """Add the columns that an older queue doesn't have. Its rows and decisions stay."""
        rows = self._runner.run(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'gold' AND table_name = 'review_queue'",
            "read the queue's columns",
        )
        existing = {row[0] for row in rows}
        missing = {name: text for name, text in QUEUE_COLUMNS.items() if name not in existing}
        if missing:
            columns = ", ".join(f"{name} STRING COMMENT '{text}'" for name, text in missing.items())
            self._runner.run(
                f"ALTER TABLE gold.review_queue ADD COLUMNS ({columns})", "extend the queue"
            )
        # Only the rules existed before this column did. Checked every time, in case a run stopped
        # between the two statements.
        self._runner.run(
            "UPDATE gold.review_queue SET source = 'rules' WHERE source IS NULL",
            "label the older findings",
        )

    def check_dataset(self, file_names: dict[str, str]) -> None:
        """Stop if Bronze already holds other files, because loading would mix them."""
        for table in BRONZE:
            if not self._exists(table):
                continue
            others = self._runner.count(
                f"SELECT count(DISTINCT _source_file) FROM {table} WHERE _source_file <> :name",
                f"check files in {table}",
                name=file_names[table.split(".")[1]],
            )
            if others:
                raise WrongDataset(
                    f"{table} already holds another dataset. Run `auditor reset` first."
                )

    def build(self, file_names: dict[str, str]) -> dict[str, int]:
        """Load Bronze, then rebuild the other layers. Returns the row count of each table."""
        counts: dict[str, int] = {}
        for tables in [BRONZE, *AFTER_BRONZE]:
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = pool.map(lambda table: self._build_table(table, file_names), tables)
                counts.update(zip(tables, results, strict=True))
        return counts

    def drop(self) -> None:
        """Drop the five schemas with everything in them. The catalog and the key stay."""
        for schema in SCHEMAS:
            self._runner.run(f"DROP SCHEMA IF EXISTS {schema} CASCADE", f"drop {schema}")

    def _build_table(self, table: str, file_names: dict[str, str]) -> int:
        schema, name = table.split(".")
        # REVIEW: a table is created once, and tags and masks are set only then. Recreating it, or
        # setting them on every load, could undo what a person has changed since.
        if not self._exists(table):
            try:
                self._run_file(SQL / schema / f"{name}.create.sql", {})
            except Exception:
                # Still empty. Left behind, the next load would skip the missing tags.
                self._runner.run(f"DROP TABLE IF EXISTS {table}", f"undo create {table}")
                raise
        self._run_file(
            SQL / schema / f"{name}.load.sql",
            {
                "volume": VOLUME,
                "file_name": file_names.get(name, ""),
                "secret_scope": SECRET_SCOPE,
                "secret_key": SECRET_KEY,
            },
        )
        return self._runner.count(f"SELECT count(*) FROM {table}", f"count {table}")

    def _run_file(self, path: Path, values: dict[str, str]) -> None:
        for number, statement in enumerate(read_statements(path, values), start=1):
            self._runner.run(statement, f"{path.parent.name}/{path.name}, statement {number}")

    def _exists(self, table: str) -> bool:
        schema, name = table.split(".")
        found = self._runner.count(
            "SELECT count(*) FROM information_schema.tables "
            "WHERE table_schema = :schema AND table_name = :name",
            f"look for {table}",
            schema=schema,
            name=name,
        )
        return found > 0

    def _ensure_key(self) -> None:
        """Create the HMAC key on first use. An existing key is never replaced."""
        # REVIEW: the key lives only in the secret scope. A new key would change every token.
        api = self._client.secrets
        if SECRET_SCOPE not in [scope.name for scope in api.list_scopes()]:
            api.create_scope(scope=SECRET_SCOPE)
        if SECRET_KEY not in [secret.key for secret in api.list_secrets(scope=SECRET_SCOPE)]:
            api.put_secret(SECRET_SCOPE, SECRET_KEY, string_value=secrets.token_hex(32))
