"""The interfaces between the core and a platform. Adapters implement them."""

from typing import Protocol

from auditor.core.models import (
    ColumnInfo,
    ColumnProtection,
    Finding,
    LLMStep,
    TableProfile,
    TableRef,
    ToolResult,
    ToolSpec,
    UpsertResult,
)


class MetadataSource(Protocol):
    """Reads which columns exist."""

    def list_columns(self, schemas: list[str]) -> list[ColumnInfo]:
        """Return every column of every table in the given schemas."""
        ...


class ProtectionChecker(Protocol):
    """Reads which tags and masks are really applied."""

    def get_protection(self, table: TableRef) -> dict[str, ColumnProtection]:
        """Return the protection of each column, by column name."""
        ...


class Profiler(Protocol):
    """Measures tables inside the platform, so raw values never leave it."""

    def profile_table(self, table: TableRef, run_id: str) -> TableProfile:
        """Return the measurements of one table."""
        ...


class FindingSink(Protocol):
    """Saves findings to the review queue."""

    def upsert(self, findings: list[Finding], run_id: str) -> UpsertResult:
        """Add new findings and refresh existing ones, keeping human decisions."""
        ...


class LLMFailed(Exception):
    """A failed call to the model, reduced to the kind of error."""


class LLMChat(Protocol):
    """One conversation. The adapter keeps its history, in the provider's own format."""

    def count_next(self, message: str | list[ToolResult]) -> int:
        """Return how many tokens `send` would take in, with the history and the tools."""
        ...

    def send(self, message: str | list[ToolResult], max_tokens_out: int) -> LLMStep:
        """Send a question or the results of the last calls. Raises LLMFailed."""
        ...


class LLMClient(Protocol):
    """A language model that can call tools."""

    def start_chat(self, instructions: str, tools: list[ToolSpec]) -> LLMChat:
        """Begin a conversation. Nothing is sent yet."""
        ...
