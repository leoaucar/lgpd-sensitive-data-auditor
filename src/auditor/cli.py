"""The `auditor` command."""

import argparse
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from auditor.adapters.databricks.lakehouse import SCHEMAS, VOLUME, Lakehouse, WrongDataset
from auditor.adapters.databricks.metadata import DatabricksMetadata
from auditor.adapters.databricks.profiler import DatabricksProfiler
from auditor.adapters.databricks.protection import DatabricksProtection
from auditor.adapters.databricks.sink import AuditLog
from auditor.adapters.databricks.sql_runner import QueryFailed, SqlRunner, owner_client
from auditor.config import CATALOG, ROOT, ConfigError, check_google_login, load_settings
from auditor.core.contract import Contract, ContractError, load_contracts
from auditor.core.models import ColumnInfo, ColumnProtection, TableProfile, TableRef
from auditor.datagen.generate import COLUMNS, file_name, generate, write_csv
from auditor.ingest import upload

# Bronze is out of scope: raw data is expected there.
AUDITED_LAYERS = ["silver", "gold"]
REVIEW_QUEUE = TableRef(schema_name=f"{CATALOG}.gold", table="review_queue")


@dataclass(frozen=True)
class Measurements:
    """What one run learned about the tables of one contract."""

    columns: list[ColumnInfo]
    protections: dict[TableRef, dict[str, ColumnProtection]]
    profiles: dict[TableRef, TableProfile]
    # Every table, with the kind of error if it couldn't be measured.
    errors: dict[TableRef, str | None]


def main() -> None:
    """Read the command line and run one command."""
    parser = argparse.ArgumentParser(prog="auditor", description="LGPD Sensitive-Data Auditor")
    commands = parser.add_subparsers(dest="command", required=True)

    dataset = argparse.ArgumentParser(add_help=False)
    dataset.add_argument("--seed", type=int, default=42)
    dataset.add_argument("--people", type=int, default=10_000)
    dataset.add_argument("--folder", type=Path, default=Path("data"))

    commands.add_parser("generate", parents=[dataset], help="write the synthetic CSV files")
    load_parser = commands.add_parser("load", parents=[dataset], help="fill every layer")
    load_parser.add_argument("--source", choices=["bucket", "local"], default="bucket")
    commands.add_parser("audit", help="measure every column of Silver and Gold")
    commands.add_parser("reset", help="drop the demo schemas")

    args = parser.parse_args()
    try:
        if args.command == "generate":
            if args.people < 1:
                parser.error("--people must be at least 1")
            write_dataset(args.seed, args.people, args.folder)
        elif args.command == "load":
            counts = load(args.seed, args.people, args.folder, args.source)
            for table, rows in counts.items():
                print(f"{table}: {rows} rows")
        elif args.command == "audit":
            for audited, error in audit().items():
                print(f"{audited.full_name}: {f'NOT CHECKED, {error}' if error else 'checked'}")
        else:
            reset()
    except (ConfigError, ContractError, QueryFailed, WrongDataset, FileNotFoundError) as error:
        sys.exit(f"Stopped. {error}")


def write_dataset(seed: int, people: int, folder: Path) -> None:
    """Generate the synthetic data and write it to CSV files."""
    data = generate(seed, people)
    paths = write_csv(data, folder, seed, people)
    for path, rows in zip(paths, data.values(), strict=True):
        print(f"{path}: {len(rows)} synthetic rows")


def load(seed: int, people: int, folder: Path, source: str) -> dict[str, int]:
    """Take the CSV files through the bucket and the Volume to Gold. Returns the row counts."""
    names = {table: file_name(table, seed, people) for table in COLUMNS}
    paths = [folder / name for name in names.values()]
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(f"{path} doesn't exist. Run `auditor generate` first.")

    settings = load_settings(google=source == "bucket")
    if source == "bucket":
        check_google_login(settings.google_project)
    client = owner_client(settings)
    lakehouse = Lakehouse(
        client, SqlRunner(client, settings.warehouse_id), settings.restricted_client_id
    )
    lakehouse.set_up()
    lakehouse.check_dataset(names)
    if source == "bucket":
        upload.through_bucket(client, paths, VOLUME, settings.google_project, settings.bucket)
    else:
        upload.from_local(client, paths, VOLUME)
    return lakehouse.build(names)


def audit() -> dict[TableRef, str | None]:
    """Measure the audited layers and save the results. Returns each table's error, if any."""
    contracts = load_contracts(ROOT / "contracts")
    settings = load_settings(google=False)
    client = owner_client(settings)
    runner = SqlRunner(client, settings.warehouse_id)
    Lakehouse(client, runner, settings.restricted_client_id).set_up_audit()

    run_id = uuid4().hex
    log = AuditLog(runner, run_id)
    log.start(git_sha(), "rules_only")
    errors: dict[TableRef, str | None] = {}
    for contract in contracts.values():
        found = measure(runner, contract, run_id)
        log.save_inventory(found.columns, found.protections)
        log.save_profiles(list(found.profiles.values()))
        log.save_coverage(found.errors)
        errors |= found.errors
    log.finish("completed_with_gaps" if any(errors.values()) else "completed")
    return errors


def measure(runner: SqlRunner, contract: Contract, run_id: str) -> Measurements:
    """Read the inventory and protection of a contract's tables, then measure each one."""
    schemas = [contract.layers[layer] for layer in AUDITED_LAYERS if layer in contract.layers]
    # The queue is the auditor's own output, so it isn't audited.
    columns = [
        column
        for column in DatabricksMetadata(runner).list_columns(schemas)
        if column.table != REVIEW_QUEUE
    ]
    tables = list(dict.fromkeys(column.table for column in columns))
    with ThreadPoolExecutor(max_workers=4) as pool:
        protection = DatabricksProtection(runner)
        protections = dict(zip(tables, pool.map(protection.get_protection, tables), strict=True))
        profiler = DatabricksProfiler(runner, contract, columns, protections)

        # REVIEW: one table that fails doesn't stop the others, and it is never taken for clean.
        def attempt(table: TableRef) -> TableProfile | str:
            try:
                return profiler.profile_table(table, run_id)
            except QueryFailed as error:
                return error.error_class

        results = dict(zip(tables, pool.map(attempt, tables), strict=True))
    return Measurements(
        columns=columns,
        protections=protections,
        profiles={t: found for t, found in results.items() if isinstance(found, TableProfile)},
        errors={t: found if isinstance(found, str) else None for t, found in results.items()},
    )


def git_sha() -> str:
    """Return the version of the code that is running, marked if it has unsaved changes."""
    command = ["git", "describe", "--always", "--abbrev=40", "--exclude=*", "--dirty"]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    return result.stdout.strip() or "unknown"


def reset() -> None:
    """Drop the demo schemas, after the user types the catalog name."""
    print(f"This drops {', '.join(SCHEMAS)} in {CATALOG}, with every table and decision in them.")
    if input("Type the catalog name to confirm: ").strip() != CATALOG:
        sys.exit("Stopped. Nothing was dropped.")
    settings = load_settings(google=False)
    client = owner_client(settings)
    Lakehouse(
        client, SqlRunner(client, settings.warehouse_id), settings.restricted_client_id
    ).drop()
    print("Dropped.")
