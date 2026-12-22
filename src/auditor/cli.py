"""The `auditor` command."""

import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from auditor.adapters.databricks.agent_store import (
    AgentStore,
    read_agent_runs,
    read_snapshot,
    read_unexplained,
)
from auditor.adapters.databricks.history import read_history
from auditor.adapters.databricks.job import JobFailed, run_audit_job, save_job_settings
from auditor.adapters.databricks.lakehouse import SCHEMAS, VOLUME, Lakehouse, WrongDataset
from auditor.adapters.databricks.metadata import DatabricksMetadata
from auditor.adapters.databricks.profiler import DatabricksProfiler
from auditor.adapters.databricks.protection import DatabricksProtection
from auditor.adapters.databricks.sink import (
    AuditLog,
    NoFinishedRun,
    ReviewQueue,
    read_columns,
    read_latest_run,
)
from auditor.adapters.databricks.sql_runner import (
    QueryFailed,
    SqlRunner,
    owner_client,
    restricted_client,
)
from auditor.adapters.github.issues import GitHubFailed, GitHubIssues
from auditor.adapters.vertex.llm import VertexClient
from auditor.agent.budget import Budget
from auditor.agent.checks import Item
from auditor.agent.loop import Worked, list_items, work_through
from auditor.agent.policy import PolicySearch, load_policy
from auditor.agent.prompts import prompt_hash
from auditor.config import CATALOG, ROOT, ConfigError, check_google_login, load_settings
from auditor.core.comparison import NotComparable, latest_runs, render_comparison
from auditor.core.contract import Contract, ContractError, load_contracts
from auditor.core.evaluation import GROUND_TRUTH, load_ground_truth, render_report
from auditor.core.history import (
    Changes,
    Exposure,
    FindingKey,
    compare,
    exposure,
    recorded_runs,
    waiting_from_agent,
)
from auditor.core.models import (
    ColumnInfo,
    ColumnProtection,
    Finding,
    TableProfile,
    TableRef,
    UpsertResult,
)
from auditor.core.notice import failures_in, write_notice
from auditor.core.ports import LLMClient
from auditor.core.rules import AUDITED_LAYERS, evaluate, load_articles, undeclared_columns
from auditor.datagen.generate import COLUMNS, file_name, generate, write_csv
from auditor.ingest import upload

REVIEW_QUEUE = TableRef(schema_name=f"{CATALOG}.gold", table="review_queue")
CONTRACTS = ROOT / "contracts"
REPORT = ROOT / "eval" / "reports" / "day1.md"
COMPARISON = ROOT / "eval" / "reports" / "day2.md"
POLICY = ROOT / "policy"
ARTICLES = POLICY / "rule_article_map.yaml"


class NothingToAudit(Exception):
    """The audited layers have no tables, which would make every declared column look missing."""


@dataclass(frozen=True)
class Measurements:
    """What one run learned about the tables of one contract."""

    columns: list[ColumnInfo]
    protections: dict[TableRef, dict[str, ColumnProtection]]
    profiles: dict[TableRef, TableProfile]
    # Every table, with the kind of error if it couldn't be measured.
    errors: dict[TableRef, str | None]


@dataclass(frozen=True)
class AuditResult:
    """What one audit did: each table's error, if any, and the findings it saved."""

    errors: dict[TableRef, str | None]
    findings: list[Finding]
    saved: UpsertResult


def main() -> None:
    """Read the command line and run one command."""
    parser = argparse.ArgumentParser(prog="auditor", description="LGPD Sensitive-Data Auditor")
    commands = parser.add_subparsers(dest="command", required=True)

    dataset = argparse.ArgumentParser(add_help=False)
    dataset.add_argument("--seed", type=int, default=42)
    dataset.add_argument("--people", type=int, default=10_000)
    dataset.add_argument("--folder", type=Path, default=Path("data"))

    commands.add_parser("generate", parents=[dataset], help="write the synthetic CSV files")
    source = argparse.ArgumentParser(add_help=False)
    source.add_argument("--source", choices=["bucket", "local"], default="bucket")
    commands.add_parser("load", parents=[dataset, source], help="fill every layer")
    commands.add_parser("audit", help="measure Silver and Gold, and fill the review queue")
    commands.add_parser("changes", help="show what changed since the runs before")
    commands.add_parser("evaluate", help="score the latest audit and write the report")
    commands.add_parser(
        "day1", parents=[dataset, source], help="generate, load, audit and evaluate"
    )
    explaining = commands.add_parser("explain", help="let the AI agent explain the latest audit")
    how_much = explaining.add_mutually_exclusive_group()
    how_much.add_argument("--runs", type=int, choices=[1, 2, 3], default=1)
    how_much.add_argument(
        "--missing", action="store_true", help="only findings of the rules with no explanation"
    )
    commands.add_parser("deploy", help="create or update the weekly job on Databricks")
    commands.add_parser("inspect", help="start the weekly audit job on Databricks and wait")
    notifying = commands.add_parser("notify", help="open a GitHub issue if something needs it")
    for step in ("audit", "explain"):
        notifying.add_argument(f"--{step}", required=True, help="how GitHub says that step ended")
    commands.add_parser("compare", help="score the rules and three agent runs, side by side")
    commands.add_parser("reset", help="drop the demo schemas")

    args = parser.parse_args()
    try:
        if args.command == "reset":
            reset()
        # `day1` is the other four commands, in order.
        if args.command in ("generate", "day1"):
            if args.people < 1:
                parser.error("--people must be at least 1")
            write_dataset(args.seed, args.people, args.folder)
        if args.command in ("load", "day1"):
            counts = load(args.seed, args.people, args.folder, args.source)
            for table, rows in counts.items():
                print(f"{table}: {rows} rows")
        if args.command in ("audit", "day1"):
            print_audit(audit())
        if args.command == "changes":
            settings = load_settings(google=False)
            # REVIEW: this only reads the audit tables, so the restricted identity is enough.
            print_changes(
                read_changes(SqlRunner(restricted_client(settings), settings.warehouse_id))
            )
        if args.command in ("evaluate", "day1"):
            write_report()
        if args.command == "explain":
            if args.missing:
                explain_missing()
            else:
                explain_with_gemini(args.runs)
        if args.command == "deploy":
            deploy()
        if args.command == "inspect":
            run_audit_job(restricted_client(load_settings(google=False)))
            print("The audit job finished.")
        if args.command == "notify":
            notify(audit_ok=args.audit == "success", agent_ok=args.explain == "success")
        if args.command == "compare":
            write_comparison()
    except (
        ConfigError,
        ContractError,
        NoFinishedRun,
        NotComparable,
        NothingToAudit,
        QueryFailed,
        WrongDataset,
        FileNotFoundError,
        GitHubFailed,
        JobFailed,
    ) as error:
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

    settings = load_settings(google=source == "bucket", bucket=source == "bucket")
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


def audit() -> AuditResult:
    """Run one audit from this computer, signed in as the owner through the browser."""
    settings = load_settings(google=False)
    client = owner_client(settings)
    runner = SqlRunner(client, settings.warehouse_id)
    return run_audit(runner, Lakehouse(client, runner, settings.restricted_client_id))


def run_audit(runner: SqlRunner, lakehouse: Lakehouse) -> AuditResult:
    """Measure the audited layers, compare them with the contracts and fill the review queue."""
    contracts = load_contracts(CONTRACTS)
    articles = load_articles(ARTICLES)
    lakehouse.set_up_audit()

    run_id = uuid4().hex
    log = AuditLog(runner, run_id)
    log.start(git_sha(), "rules_only")
    errors: dict[TableRef, str | None] = {}
    findings: list[Finding] = []
    for contract in contracts.values():
        found = measure(runner, contract, run_id)
        log.save_inventory(found.columns, found.protections)
        log.save_profiles(list(found.profiles.values()))
        log.save_coverage(found.errors)
        errors |= found.errors
        findings += evaluate(
            contract, found.columns, found.protections, found.profiles, articles, run_id
        )
    log.save_findings(findings)
    # REVIEW: the evidence is saved first and the queue last, in one step. If the run stops
    # before this line, the queue is unchanged and the run stays marked as `running`.
    saved = ReviewQueue(runner).upsert(findings, run_id)
    log.finish("completed_with_gaps" if any(errors.values()) else "completed")
    return AuditResult(errors, findings, saved)


def print_audit(result: AuditResult) -> None:
    """Show which tables were checked and what was found."""
    for table, error in result.errors.items():
        print(f"{table.full_name}: {f'NOT CHECKED, {error}' if error else 'checked'}")
    for finding in result.findings:
        print(f"{finding.finding_type}: {finding.table.full_name}.{finding.column}")
    print(f"Review queue: {result.saved.inserted} new, {result.saved.updated} seen before")


def read_changes(runner: SqlRunner) -> Changes:
    """Compare the latest run with all the ones before it."""
    runs, queue = read_history(runner)
    findings = compare(runs, queue)
    contracts = load_contracts(CONTRACTS)

    def measured(position: int) -> Exposure:
        run = finished[position]
        columns = read_columns(runner, run.run_id)
        # Both runs are held against today's contract, or a new declaration would look like a fix.
        undeclared = sum(len(undeclared_columns(c, columns, [])) for c in contracts.values())
        return exposure(run, undeclared, recorded=run in recorded)

    finished = [run for run in runs if run.finished]
    recorded = recorded_runs(runs, queue)
    return Changes(
        findings=findings,
        from_agent=waiting_from_agent(queue),
        now=measured(-1),
        before=measured(-2) if len(finished) > 1 else None,
    )


def print_changes(changes: Changes) -> None:
    """Show the state of each finding next to the decision, then the exposure."""
    for change in changes.findings:
        place = f"{change.key.table.full_name}.{change.key.column}"
        mark = ", CHANGED SINCE THE DECISION" if change.changed else ""
        print(
            f"{change.state}: {change.key.finding_type} {place} "
            f"({change.age_days} days, {change.status}{mark})"
        )
    for entry in changes.from_agent:
        print(f"from the agent, not decided: {entry.key.table.full_name}.{entry.key.column}")
    for label, run in (("This run", changes.now), ("The run before", changes.before)):
        if run is None:
            continue
        found = "findings not recorded"
        if run.findings is not None:
            each = ", ".join(f"{count} {kind}" for kind, count in sorted(run.findings.items()))
            found = f"{sum(run.findings.values())} findings ({each or 'none'})"
        print(
            f"{label}: {found}, {run.undeclared_columns} undeclared columns, "
            f"{run.tables_checked} of {run.tables_total} tables checked"
        )


def write_report() -> None:
    """Score the latest run against the planted cases, and save the report."""
    settings = load_settings(google=False)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    report = build_report(SqlRunner(owner_client(settings), settings.warehouse_id))
    REPORT.write_text(report, encoding="utf-8", newline="\n")
    for line in report.splitlines():
        if line.startswith(("- **Precision", "- **Recall")):
            print(line.removeprefix("- ").replace("*", ""))
    print(f"Report: {REPORT.relative_to(ROOT).as_posix()}")


def build_report(runner: SqlRunner) -> str:
    """Write the report of the latest run as text."""
    truth = load_ground_truth(ROOT / GROUND_TRUTH)
    return render_report(
        truth, load_contracts(CONTRACTS)[truth.contract_id], read_latest_run(runner)
    )


@dataclass(frozen=True)
class Explained:
    """How one agent run ended."""

    status: str
    done: list[Worked]
    budget: Budget


def explain_with_gemini(runs: int) -> None:
    """Run the agent over the latest audit, signed in as the restricted identity."""
    settings = load_settings(google=True)
    check_google_login(settings.google_project)
    # REVIEW: the owner's login is never used here, so the agent can't read what it may not.
    runner = SqlRunner(restricted_client(settings), settings.warehouse_id)
    client = VertexClient(settings.google_project, settings.gemini_model)
    for number in range(1, runs + 1):
        result = explain(runner, client, settings.gemini_model)
        print(f"Agent run {number} of {runs}: {result.status}")
        for worked in result.done:
            end = worked.records()[-1]
            problem = f", {end.reason}" if end.reason else ""
            rejected = f", {len(worked.rejections)} rejected" if worked.rejections else ""
            place = f"{end.table.full_name}.{end.column}"
            print(f"  {end.kind} {place}: {end.outcome}{problem}{rejected}")
        used = result.budget
        print(f"  {used.calls} calls, {used.tokens_in} tokens in, {used.tokens_out} out")


def explain_missing() -> None:
    """Let the agent explain only the rules' findings that have no explanation yet."""
    settings = load_settings(google=True)
    runner = SqlRunner(restricted_client(settings), settings.warehouse_id)
    missing = read_unexplained(runner, read_latest_run(runner).run_id)
    # REVIEW: with nothing to explain, it ends here, before anything that could cost money.
    if not missing:
        print("Every finding has an explanation. No model was called.")
        return
    check_google_login(settings.google_project)
    client = VertexClient(settings.google_project, settings.gemini_model)
    result = explain(runner, client, settings.gemini_model, only=missing)
    accepted = sum(worked.accepted is not None for worked in result.done)
    print(f"Explained {accepted} of {len(missing)} findings: {result.status}")
    if result.status != "completed":
        sys.exit("Stopped. The agent didn't finish.")


def explain(
    runner: SqlRunner, client: LLMClient, model: str, only: set[FindingKey] | None = None
) -> Explained:
    """Let the agent work through the latest audit once, and save what was accepted.

    With `only`, it explains those findings and doesn't look at undeclared columns.
    """
    contracts = load_contracts(CONTRACTS)
    search = PolicySearch(load_policy(POLICY))
    audited = read_latest_run(runner)
    snapshot = read_snapshot(runner, audited.run_id)
    items = list_items(contracts, audited.findings, snapshot)
    if only is not None:
        items = [item for item in items if item.kind == "explain" and key_of(item) in only]
    store = AgentStore(runner, uuid4().hex, audited.run_id, model)
    store.start(git_sha(), prompt_hash())
    budget = Budget()
    done = work_through(client, items, snapshot, search, budget)
    store.save(done, contracts)
    status = "incomplete" if any(worked.problem for worked in done) else "completed"
    store.finish(status, budget)
    return Explained(status, done, budget)


def key_of(item: Item) -> FindingKey:
    """Return the key that the review queue uses for the same finding."""
    return FindingKey(
        contract_id=item.contract_id,
        table=item.table,
        column=item.column,
        finding_type=item.finding_type,
    )


def notify(audit_ok: bool, agent_ok: bool) -> None:
    """Open one GitHub issue if something needs a person, and fail if something went wrong."""
    names = ["GITHUB_REPOSITORY", "GITHUB_TOKEN", "GITHUB_RUN_ID"]
    repo, token, workflow_run = (os.environ.get(name, "") for name in names)
    if not (repo and token and workflow_run):
        raise ConfigError(f"this command only runs on GitHub, which sets {', '.join(names)}")
    changes = None
    # REVIEW: after a failed audit, the latest finished run is last week's. Showing it as this
    # week's result would hide the failure, so nothing is compared.
    if audit_ok:
        try:
            settings = load_settings(google=False)
            runner = SqlRunner(restricted_client(settings), settings.warehouse_id)
            changes = read_changes(runner)
        except (ConfigError, NotComparable, QueryFailed) as error:
            print(f"Not compared. {error}")
    failures = failures_in(changes, audit_ok, agent_ok)
    notice = write_notice(changes, failures, datetime.now(UTC), workflow_run)
    if notice is None:
        print("Nothing needs attention. No issue was opened.")
    else:
        opened = GitHubIssues(repo, token).open_once(notice)
        print("Opened an issue." if opened else "There is already an issue for this run.")
    if failures:
        sys.exit("Stopped. The inspection isn't complete.")


def write_comparison() -> None:
    """Score the rules and the last three agent runs, and save the report."""
    settings = load_settings(google=False)
    runner = SqlRunner(owner_client(settings), settings.warehouse_id)
    truth = load_ground_truth(ROOT / GROUND_TRUTH)
    audited = read_latest_run(runner)
    runs = latest_runs(read_agent_runs(runner, audited.run_id))
    contract = load_contracts(CONTRACTS)[truth.contract_id]
    report = render_comparison(truth, contract, load_articles(ARTICLES), audited, runs)
    COMPARISON.write_text(report, encoding="utf-8", newline="\n")
    for line in report.splitlines():
        if line.startswith(("| Precision", "| Recall")):
            print(line)
    print(f"Report: {COMPARISON.relative_to(ROOT).as_posix()}")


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
    if not tables:
        raise NothingToAudit("There are no tables to audit. Run `auditor load` first.")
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
    if (ROOT / "VERSION").is_file():
        return (ROOT / "VERSION").read_text(encoding="utf-8").strip()  # packed with the job
    command = ["git", "describe", "--always", "--abbrev=40", "--exclude=*", "--dirty"]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    return result.stdout.strip() or "unknown"


def deploy() -> None:
    """Create or update the weekly job. Needs one `databricks auth login` before the first time."""
    settings = load_settings(google=False)
    save_job_settings(owner_client(settings), settings)
    environment = {
        **os.environ,
        "DATABRICKS_HOST": settings.databricks_host,
        "BUNDLE_VAR_restricted_client_id": settings.restricted_client_id,
    }
    done = subprocess.run(
        ["databricks", "bundle", "deploy"], cwd=ROOT, env=environment, check=False
    )
    if done.returncode:
        sys.exit("Stopped. The job was not deployed.")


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
