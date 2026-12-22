"""Compares each run with the ones before it. Data in, states out: no database, no files."""

from collections import Counter
from datetime import datetime
from enum import StrEnum

from auditor.core.comparison import NotComparable
from auditor.core.models import FindingType, Identifier, Model, TableRef

PENDING = "pending"


class State(StrEnum):
    """What happened to a finding since the last time its table was checked."""

    NEW = "new"
    REOPENED = "reopened"
    OPEN = "open"
    RESOLVED = "resolved"
    NOT_CHECKED = "not_checked"


class FindingKey(Model):
    """What makes two findings the same problem. It is the key of the review queue."""

    contract_id: str
    table: TableRef
    column: str
    finding_type: FindingType


class SeenFinding(Model):
    """A finding as one run saw it, with the decision that was in the queue at that moment."""

    key: FindingKey
    article_id: str
    kinds: list[Identifier]
    status: str


class PastRun(Model):
    """One run. `tables` has every table that existed, and whether it was checked."""

    run_id: str
    started_at: datetime
    finished: bool
    tables: dict[str, bool]
    findings: list[SeenFinding]


class QueueEntry(Model):
    """A row of the review queue, as it is now."""

    key: FindingKey
    article_id: str
    status: str
    source: str
    first_seen_run: str
    last_seen_run: str
    # The agent reported it before the rules did, so its first run isn't the rules' first run.
    agent_first: bool = False


class Change(Model):
    """The state of one finding after the latest run, next to the person's decision."""

    key: FindingKey
    article_id: str
    state: State
    age_days: int
    status: str
    # REVIEW: true if there is a kind of data that wasn't there when the person decided.
    changed: bool


class Exposure(Model):
    """The size of the problem in one run. No findings recorded is None, which isn't zero."""

    run_id: str
    findings: dict[FindingType, int] | None
    undeclared_columns: int
    tables_checked: int
    tables_total: int


class Changes(Model):
    """What changed in the latest run, and the exposure in it and in the run before."""

    findings: list[Change]
    from_agent: list[QueueEntry]
    now: Exposure
    before: Exposure | None


def compare(runs: list[PastRun], queue: list[QueueEntry]) -> list[Change]:
    """Return the state of every rule finding after the latest run."""
    history = recorded_runs(runs, queue)
    entries = {entry.key: entry for entry in queue if entry.source == "rules"}
    # Findings from before runs saved their findings. Only the queue remembers these.
    began = {run.run_id: run.started_at for run in runs}
    known = {
        key: began[entry.first_seen_run]
        for key, entry in entries.items()
        if not entry.agent_first
        and entry.first_seen_run in began
        and began[entry.first_seen_run] < history[0].started_at
    }
    seen: dict[FindingKey, list[SeenFinding]] = {key: [] for key in known}
    for run in history:
        for finding in run.findings:
            seen.setdefault(finding.key, []).append(finding)

    changes = []
    for key, times in seen.items():
        followed = _follow(key, history, known.get(key))
        if followed is None:
            continue
        state, since = followed
        entry = entries.get(key)
        status = entry.status if entry else times[-1].status
        present = state not in (State.RESOLVED, State.NOT_CHECKED)
        changes.append(
            Change(
                key=key,
                article_id=entry.article_id if entry else times[-1].article_id,
                state=state,
                age_days=(history[-1].started_at - since).days,
                status=status,
                changed=present and _changed_since_decision(times, status),
            )
        )
    order = list(State)
    return sorted(
        changes, key=lambda c: (order.index(c.state), c.key.table.full_name, c.key.column)
    )


def waiting_from_agent(queue: list[QueueEntry]) -> list[QueueEntry]:
    """List the agent's findings that nobody decided on. The rules can't confirm or resolve them."""
    return [entry for entry in queue if entry.source == "agent" and entry.status == PENDING]


def exposure(run: PastRun, undeclared_columns: int, recorded: bool = True) -> Exposure:
    """Count what one run found and how much of the lakehouse it checked.

    A run that isn't one of `recorded_runs` has unknown findings, and unknown must not look like 0.
    """
    counts = Counter(finding.key.finding_type for finding in run.findings)
    return Exposure(
        run_id=run.run_id,
        findings=dict(counts) if recorded else None,
        undeclared_columns=undeclared_columns,
        tables_checked=sum(run.tables.values()),
        tables_total=len(run.tables),
    )


def _saved_its_findings(run: PastRun, queue: list[QueueEntry]) -> bool:
    """Tell a run that found nothing from an old one that didn't save what it found."""
    return bool(run.findings) or not any(
        entry.source == "rules" and entry.last_seen_run == run.run_id for entry in queue
    )


def recorded_runs(runs: list[PastRun], queue: list[QueueEntry]) -> list[PastRun]:
    """Return the finished runs in order, from the first one that saved its findings."""
    ordered = sorted(runs, key=lambda run: run.started_at)
    if not ordered or not ordered[-1].finished:
        raise NotComparable("The latest run didn't finish. Run `auditor audit` first.")
    if not _saved_its_findings(ordered[-1], queue):
        raise NotComparable("The latest run is from before runs were compared. Run `auditor audit`")
    finished = [run for run in ordered if run.finished]
    first = next((i for i, run in enumerate(finished) if run.findings), len(finished) - 1)
    return finished[first:]


def _follow(
    key: FindingKey, history: list[PastRun], known_since: datetime | None
) -> tuple[State, datetime] | None:
    """Walk through the runs and return how the finding ended up, and since when it is there."""
    since = known_since  # None means that it was never seen
    there = known_since is not None
    state: State | None = None
    for run in history:
        if any(finding.key == key for finding in run.findings):
            if there:
                state = State.OPEN
            else:
                state = State.NEW if since is None else State.REOPENED
                since = run.started_at
            there = True
        elif not there:
            state = None  # never seen, or already reported as resolved
        elif _was_checked(key, run):
            state, there = State.RESOLVED, False
        else:
            # REVIEW: `there` stays true. Nobody looked, so nothing is claimed about it, and next
            # week it is still the same finding and not a reopened one.
            state = State.NOT_CHECKED
    return (state, since) if state and since else None


def _was_checked(key: FindingKey, run: PastRun) -> bool:
    """Tell whether a missing finding is really gone. A table that no longer exists counts."""
    if key.finding_type == FindingType.STALE_DECLARATION:
        return True  # it comes from the list of columns, which every finished run has
    return run.tables.get(key.table.full_name, True)


def _changed_since_decision(times: list[SeenFinding], status: str) -> bool:
    """Tell whether the finding has a kind of data that the person who decided couldn't see."""
    if status == PENDING:
        return False
    # REVIEW: the queue has no date for a decision. The first run that finds a new status dates it:
    # the person must have seen the run before that one.
    reference = times[0].kinds
    for before, after in zip(times, times[1:], strict=False):
        if after.status != before.status:
            reference = before.kinds
    if status != times[-1].status:
        reference = times[-1].kinds  # decided after the latest run
    return bool(set(times[-1].kinds) - set(reference))
