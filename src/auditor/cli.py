"""The `auditor` command."""

import argparse
from pathlib import Path

from auditor.datagen.generate import generate, write_csv


def main() -> None:
    """Read the command line and run one command."""
    parser = argparse.ArgumentParser(prog="auditor", description="LGPD Sensitive-Data Auditor")
    commands = parser.add_subparsers(dest="command", required=True)

    generate_command = commands.add_parser("generate", help="write the synthetic CSV files")
    generate_command.add_argument("--seed", type=int, default=42)
    generate_command.add_argument("--people", type=int, default=10_000)
    generate_command.add_argument("--folder", type=Path, default=Path("data"))

    args = parser.parse_args()
    if args.people < 1:
        parser.error("--people must be at least 1")

    data = generate(args.seed, args.people)
    for path, rows in zip(
        write_csv(data, args.folder, args.seed, args.people), data.values(), strict=True
    ):
        print(f"{path}: {len(rows)} synthetic rows")
