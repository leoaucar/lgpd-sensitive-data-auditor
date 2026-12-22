"""Decides whether what the agent wrote may be saved. The model has no say in it."""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, ValidationError

from auditor.core.detectors import CPF_IN_TEXT, PHONE_IN_TEXT
from auditor.core.models import (
    ColumnInfo,
    ColumnProtection,
    FindingType,
    Model,
    TableProfile,
    TableRef,
)

LAW = "LGPD-"
PERSONAL_NUMBER = re.compile(f"{CPF_IN_TEXT}|{PHONE_IN_TEXT}")

Name = Annotated[str, StringConstraints(min_length=1, max_length=300)]


class Reason(StrEnum):
    """Why a suggestion was rejected."""

    BAD_FORMAT = "bad_format"
    UNKNOWN_NAME = "unknown_name"
    WRONG_ITEM = "wrong_item"
    WRONG_EVIDENCE = "wrong_evidence"
    CITATION_NOT_RETRIEVED = "citation_not_retrieved"
    NO_LAW_CITED = "no_law_cited"
    PERSONAL_NUMBER = "personal_number"


class Item(Model):
    """One thing to work on: a finding to explain, or an undeclared column to look at."""

    kind: Literal["explain", "look"]
    contract_id: str
    table: TableRef
    column: str
    finding_type: FindingType
    # Empty for a column to look at, because nobody has found anything there.
    summary: str = ""


@dataclass(frozen=True)
class Snapshot:
    """What one audit recorded. It is read once, and the agent can see nothing else."""

    audit_run_id: str
    columns: list[ColumnInfo]
    protections: dict[TableRef, dict[str, ColumnProtection]]
    profiles: dict[TableRef, TableProfile]

    def has_column(self, table: str, column: str) -> bool:
        """Return True if the audit saw this column."""
        return any((c.table.full_name, c.name) == (table, column) for c in self.columns)

    def evidence_id(self, item: Item) -> str:
        """Return the measurement behind an item, or the audit run if it has none."""
        profile = self.profiles.get(item.table)
        if profile is None or item.finding_type == FindingType.STALE_DECLARATION:
            return self.audit_run_id
        return profile.profile_id


class Suggestion(Model):
    """What the agent wants to save about one item."""

    table: Name = Field(description="Full table name, exactly as given")
    column: Name = Field(description="Column name, exactly as given")
    evidence_id: Name = Field(
        description="The profile_id from get_profile. If the column doesn't exist or its table "
        "has no measurements, the inventory_id from list_columns"
    )
    citations: list[Name] = Field(
        min_length=1,
        max_length=4,
        description="IDs returned by search_policy. At least one must be an LGPD article",
    )
    explanation: str = Field(min_length=20, max_length=1_200)
    proposed_fix: str = Field(min_length=10, max_length=600)


# REVIEW: a citation counts only if the search returned it in this same conversation. An ID that
# the model remembers or invents is refused, even if it happens to exist.
def check(
    args: dict[str, object], item: Item, snapshot: Snapshot, retrieved: set[str]
) -> Suggestion | Reason:
    """Return the suggestion if it can be saved, or the first reason why it can't."""
    try:
        wanted = Suggestion.model_validate(args)
    except ValidationError:
        return Reason.BAD_FORMAT
    if (wanted.table, wanted.column) != (item.table.full_name, item.column):
        known = snapshot.has_column(wanted.table, wanted.column)
        return Reason.WRONG_ITEM if known else Reason.UNKNOWN_NAME
    if wanted.evidence_id != snapshot.evidence_id(item):
        return Reason.WRONG_EVIDENCE
    if not set(wanted.citations) <= retrieved:
        return Reason.CITATION_NOT_RETRIEVED
    if not any(citation.startswith(LAW) for citation in wanted.citations):
        return Reason.NO_LAW_CITED
    if PERSONAL_NUMBER.search(f"{wanted.explanation}\n{wanted.proposed_fix}"):
        return Reason.PERSONAL_NUMBER
    return wanted
