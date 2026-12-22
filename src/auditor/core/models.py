"""Data that moves between the auditor's parts."""

from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt, model_validator

# What the detectors can recognize, and what a contract can expect in a column.
Identifier = Literal["cpf", "cpf_hash", "phone"]


class Model(BaseModel):
    """Base for all models: unknown fields are errors, and fields can't be reassigned."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class FindingType(StrEnum):
    """The five kinds of problem the auditor reports."""

    UNDECLARED = "undeclared"
    UNPROTECTED = "unprotected"
    WRONG_LAYER = "wrong_layer"
    TOO_IDENTIFIABLE = "too_identifiable"
    STALE_DECLARATION = "stale_declaration"


class TableRef(Model):
    """A table's full address, such as `lgpd_demo_synthetic.silver` + `pessoas`."""

    schema_name: str
    table: str

    @property
    def full_name(self) -> str:
        """The address as one text, for labels and records. SQL needs a quoted name instead."""
        return f"{self.schema_name}.{self.table}"


class ColumnInfo(Model):
    """A column that exists in the platform's catalog."""

    table: TableRef
    name: str
    data_type: str


class ColumnProtection(Model):
    """The tags and mask found on a column."""

    tags: dict[str, str] = Field(default_factory=dict)
    mask_name: str | None = None


# REVIEW: a profile has no field meant for a raw value, and unknown fields are errors.
class ColumnProfile(Model):
    """Measurements of one column: counts, lengths and a character shape, never values."""

    column: str
    null_count: NonNegativeInt
    distinct_count: NonNegativeInt
    min_length: NonNegativeInt | None = None
    max_length: NonNegativeInt | None = None
    detector_candidates: dict[Identifier, NonNegativeInt] = Field(default_factory=dict)
    detector_matches: dict[Identifier, NonNegativeInt] = Field(default_factory=dict)
    # Letters become A and digits become 9, so any other letter or digit is a leaked value.
    common_shape: str | None = Field(default=None, max_length=20, pattern=r"^[A9\W_]*$")


class TableProfile(Model):
    """Measurements of one table in one run."""

    profile_id: str
    run_id: str
    table: TableRef
    row_count: NonNegativeInt
    columns: list[ColumnProfile]
    smallest_group: NonNegativeInt | None = None


class Finding(Model):
    """One problem, with the contract entry, LGPD article and evidence behind it."""

    contract_id: str
    table: TableRef
    column: str
    finding_type: FindingType
    contract_ref: str = Field(min_length=1)
    article_id: str = Field(min_length=1)
    summary: str
    # What the detectors recognized, if the finding is about that. The names, never a value.
    kinds: list[Identifier] = Field(default_factory=list)
    profile_id: str | None = None
    inventory_run_id: str | None = None

    @model_validator(mode="after")
    def _has_one_kind_of_evidence(self) -> Self:
        if (self.profile_id is None) == (self.inventory_run_id is None):
            raise ValueError("a finding needs either profile_id or inventory_run_id, not both")
        return self


class ToolSpec(Model):
    """A tool offered to the agent. The parameters are a JSON schema."""

    name: str
    description: str
    parameters: dict[str, object]


class ToolCall(Model):
    """What the agent asked for. The arguments come from a model, so they are never trusted."""

    name: str
    args: dict[str, object] = Field(default_factory=dict)


class ToolResult(Model):
    """The answer to one tool call."""

    name: str
    result: dict[str, object]


class LLMStep(Model):
    """One reply of the model, and the tokens it used. Thinking counts as tokens out."""

    calls: list[ToolCall] = Field(default_factory=list)
    text: str = ""
    tokens_in: NonNegativeInt
    tokens_out: NonNegativeInt


class SuggestionRecord(Model):
    """What came out of one attempt of the agent. A rejected text is never kept."""

    contract_id: str
    table: TableRef
    column: str
    finding_type: FindingType
    kind: Literal["explain", "look"]
    outcome: Literal["accepted", "rejected", "nothing", "failed"]
    reason: str = ""
    evidence_id: str = ""
    citations: list[str] = Field(default_factory=list)


class UpsertResult(Model):
    """How many findings a save added and how many it refreshed."""

    inserted: NonNegativeInt
    updated: NonNegativeInt
