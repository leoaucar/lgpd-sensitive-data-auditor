"""Writes the public message about one inspection, and decides whether there is one.

The message holds names, counts, states and article IDs. It never holds a value, an error message,
a text written by AI, the name of a person or a decision note.
"""

import re
from datetime import datetime
from enum import StrEnum

from auditor.core.detectors import CPF_PATTERN, PHONE_IN_TEXT
from auditor.core.history import PENDING, Change, Changes, Exposure, State
from auditor.core.models import Model

# How a person may write a decision. The column is free text, so anything else is only "decided".
DECISIONS = {
    PENDING: PENDING,
    "accepted": "accepted",
    "aceito": "accepted",
    "rejected": "rejected",
    "rejeitado": "rejected",
}


class Failure(StrEnum):
    """What can go wrong in an inspection. The text is fixed, so it can't carry an error message."""

    AUDIT = "The audit didn't finish, so nothing is known about this week."
    COMPARISON = "The audit finished, but it couldn't be compared with the runs before."
    UNCHECKED = "Some tables couldn't be checked. Their findings are not resolved."
    AGENT = "The AI agent didn't finish. The findings are right, but some have no explanation."


class Notice(Model):
    """One message. The marker is hidden in the body, and finds the message again."""

    title: str
    body: str
    marker: str


def needs_attention(change: Change) -> bool:
    """Tell whether a finding is worth an issue by itself."""
    if change.changed or change.state == State.NEW:
        return True
    # REVIEW: a person already said that a rejected finding is no problem. If it goes away and
    # comes back the same, nobody is told again. It still appears in every list.
    return change.state == State.REOPENED and decision(change.status) != "rejected"


def failures_in(changes: Changes | None, audit_ok: bool, agent_ok: bool) -> list[Failure]:
    """List what went wrong, from how each step ended."""
    found = []
    if not audit_ok:
        found.append(Failure.AUDIT)
    elif changes is None:
        found.append(Failure.COMPARISON)
    elif changes.now.tables_checked < changes.now.tables_total:
        found.append(Failure.UNCHECKED)
    if audit_ok and not agent_ok:
        found.append(Failure.AGENT)
    return found


def write_notice(
    changes: Changes | None, failures: list[Failure], today: datetime, workflow_run: str
) -> Notice | None:
    """Write the message, or return None if there is nothing to tell."""
    findings = changes.findings if changes else []
    attention = any(needs_attention(change) for change in findings)
    if not attention and not failures:
        return None
    # REVIEW: repeating a workflow makes a new audit but keeps the workflow's ID. A failure is
    # therefore marked with the workflow, and findings with the audit, or a repeated failure would
    # open a second issue and a first failure would hide the findings of the next try.
    source = f"audit-{changes.now.run_id}" if changes and attention else f"workflow-{workflow_run}"
    marker = f"<!-- auditor:{re.sub('[^0-9A-Za-z-]', '', source)} -->"

    count = {state: sum(c.state == state for c in findings) for state in State}
    counts = f"{count[State.NEW]} new, {count[State.REOPENED]} reopened, {count[State.OPEN]} open"
    if failures:
        counts = f"INCOMPLETE, {counts}" if changes else "FAILED"
    lines = [
        marker,
        "**The data is synthetic.** No real person is behind any of these findings.",
        "",
        *(f"- **Problem:** {failure}" for failure in failures),
    ]
    if changes:
        lines += _exposure(changes.now, changes.before)
        changed = [c for c in findings if c.changed]
        lines += _table("Changed since the decision", changed)
        for state, title in (
            (State.NEW, "New"),
            (State.REOPENED, "Reopened"),
            (State.RESOLVED, "Resolved"),
            (State.NOT_CHECKED, "Not checked"),
            (State.OPEN, "Still open"),
        ):
            lines += _table(title, [c for c in findings if c.state == state and not c.changed])
        if changes.from_agent:
            total = len(changes.from_agent)
            lines += ["", f"**From the AI agent, not decided yet:** {total}. See the review queue."]
        lines += ["", "Decide in `gold.review_queue`. This issue doesn't change the queue."]
    return Notice(
        title=f"[SYNTHETIC] Inspection {today:%Y-%m-%d}: {counts}",
        body="\n".join(lines) + "\n",
        marker=marker,
    )


def decision(status: str) -> str:
    """Return the decision in one known word, because a person can type anything."""
    return DECISIONS.get(status.strip().lower(), "decided")


def safe_name(name: str) -> str:
    """Make a table or column name safe to publish, whatever someone called it."""
    for pattern in (PHONE_IN_TEXT, CPF_PATTERN):
        name = re.sub(pattern, "[number]", name)
    # No backtick, pipe, @, <, > or line break is left, so it can't close the code marks.
    return "`" + re.sub(r"[^\w.+\[\] -]", "?", name)[:120] + "`"


def _table(title: str, changes: list[Change]) -> list[str]:
    """List some findings under a title, or nothing if there are none."""
    if not changes:
        return []
    rows = [
        f"| {safe_name(_place(c))} | {c.key.finding_type} | {safe_name(c.article_id)} "
        f"| {c.age_days} | {decision(c.status)} |"
        for c in changes
    ]
    header = ["| Where | Problem | Article | Days | Decision |", "|---|---|---|---|---|"]
    return ["", f"### {title} ({len(changes)})", "", *header, *rows]


def _place(change: Change) -> str:
    """Name the column without the catalog, which is always the same."""
    return ".".join([*change.key.table.full_name.split(".")[-2:], change.key.column])


def _exposure(now: Exposure, before: Exposure | None) -> list[str]:
    """Show the totals of this run next to the run before."""
    runs = [now, before] if before else [now]
    kinds = sorted({kind for run in runs for kind in run.findings or {}})
    rows = [
        [kind, *("not recorded" if r.findings is None else r.findings.get(kind, 0) for r in runs)]
        for kind in kinds
    ]
    rows.append(["undeclared columns", *(run.undeclared_columns for run in runs)])
    rows.append(
        ["tables checked", *(f"{run.tables_checked} of {run.tables_total}" for run in runs)]
    )
    names = ["This run", "The run before"][: len(runs)]
    return [
        "",
        f"| | {' | '.join(names)} |",
        "|---" * (len(runs) + 1) + "|",
        *(f"| {' | '.join(str(cell) for cell in row)} |" for row in rows),
    ]
