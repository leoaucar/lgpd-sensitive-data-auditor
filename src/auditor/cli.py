"""The `auditor` command."""

import argparse
import sys
from pathlib import Path

from auditor.adapters.databricks.lakehouse import SCHEMAS, VOLUME, Lakehouse, WrongDataset
from auditor.adapters.databricks.sql_runner import QueryFailed, SqlRunner, owner_client
from auditor.config import CATALOG, ConfigError, check_google_login, load_settings
from auditor.datagen.generate import COLUMNS, file_name, generate, write_csv
from auditor.ingest import upload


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
        else:
            reset()
    except (ConfigError, QueryFailed, WrongDataset, FileNotFoundError) as error:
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
