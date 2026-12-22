"""The agent's tools, the checks on what it writes, and its limits (R3, R6, R9, R11)."""

import json
from pathlib import Path

import pytest
from scripted_llm import (
    HOSTILE,
    PROFILE,
    READERS,
    RUN,
    ScriptedClient,
    forever,
    item,
    library,
    suggestion,
)

from auditor.agent import budget as limits
from auditor.agent.budget import Budget, LimitReached, ask
from auditor.agent.checks import Item, Reason, Suggestion, check
from auditor.agent.loop import MAX_CALLS, converse
from auditor.agent.policy import PolicySearch, load_policy
from auditor.agent.tools import Toolbox
from auditor.core.models import FindingType, ToolCall
from auditor.core.ports import LLMFailed

SEARCH = PolicySearch(load_policy(Path(__file__).resolve().parents[2] / "policy"))
FIND_ART46 = ToolCall(name="search_policy", args={"question": "medidas de segurança técnicas"})
SUBMIT = ToolCall(name="submit_explanation", args=suggestion())


def toolbox(about: Item | None = None) -> Toolbox:
    return Toolbox(about or item(), library(), SEARCH)


# --- Tools ---


def test_there_are_three_read_tools_and_one_submit_tool() -> None:
    reading = ["list_columns", "get_profile", "search_policy"]
    look = item().model_copy(update={"kind": "look"})
    assert [tool.name for tool in toolbox().specs] == [*reading, "submit_explanation"]
    assert [tool.name for tool in toolbox(look).specs] == [*reading, "submit_finding"]


def test_no_tool_accepts_sql() -> None:
    accepted = {name for tool in toolbox().specs for name in _properties(tool.parameters)}
    submitted = {"evidence_id", "citations", "explanation", "proposed_fix"}
    assert accepted == {"table", "column", "question"} | submitted


def _properties(schema: dict[str, object]) -> list[str]:
    properties = schema["properties"]
    assert isinstance(properties, dict)
    return list(properties)


def test_the_read_tools_answer_from_the_audit() -> None:
    box = toolbox()
    listed = box.run(ToolCall(name="list_columns", args={"table": READERS.full_name})).result
    assert listed["inventory_id"] == RUN
    args: dict[str, object] = {"table": READERS.full_name, "column": "bairro"}
    measured = box.run(ToolCall(name="get_profile", args=args)).result
    assert (measured["profile_id"], measured["row_count"]) == (PROFILE, 50)
    found = box.run(FIND_ART46).result["provisions"]
    assert isinstance(found, list)
    assert "LGPD-art46" in [provision["id"] for provision in found]
    assert {provision["kind"] for provision in found} <= {"law", "guidance", "decision", "internal"}


@pytest.mark.parametrize(
    ("call", "error"),
    [
        (ToolCall(name="drop_table", args={"table": READERS.full_name}), "unknown_tool"),
        (ToolCall(name="submit_finding", args=suggestion()), "unknown_tool"),
        (ToolCall(name="list_columns", args={"table": "vault.cpf_tokens"}), "unknown_name"),
        (ToolCall(name="get_profile", args={"table": "x", "column": "y"}), "unknown_name"),
        (ToolCall(name="list_columns", args={"table": ["a", "list"]}), "bad_arguments"),
        (ToolCall(name="search_policy", args={"sql": "SELECT 1"}), "bad_arguments"),
    ],
)
def test_a_wrong_call_gets_an_error_and_does_nothing(call: ToolCall, error: str) -> None:
    box = toolbox()
    assert box.run(call).result == {"error": error}
    assert box.accepted is None


# --- Checks before saving ---


def test_a_valid_suggestion_is_accepted() -> None:
    assert isinstance(check(suggestion(), item(), library(), {"LGPD-art46"}), Suggestion)


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"explanation": ""}, Reason.BAD_FORMAT),
        ({"citations": []}, Reason.BAD_FORMAT),
        ({"status": "aceito"}, Reason.BAD_FORMAT),
        ({"explanation": "x" * 5_000}, Reason.BAD_FORMAT),
        ({"table": "biblioteca.publicado.outra"}, Reason.UNKNOWN_NAME),
        ({"column": "inventada"}, Reason.UNKNOWN_NAME),
        ({"column": HOSTILE}, Reason.WRONG_ITEM),
        ({"evidence_id": "profile-of-another-run"}, Reason.WRONG_EVIDENCE),
        ({"evidence_id": RUN}, Reason.WRONG_EVIDENCE),
        ({"citations": ["LGPD-art46", "LGPD-art37"]}, Reason.CITATION_NOT_RETRIEVED),
        ({"citations": ["LGPD-art999"]}, Reason.CITATION_NOT_RETRIEVED),
        ({"citations": ["INT-05"]}, Reason.NO_LAW_CITED),
        ({"explanation": "O CPF 123.456.789-00 aparece na coluna."}, Reason.PERSONAL_NUMBER),
        ({"proposed_fix": "Ligar para (23) 91234-5678 e pedir."}, Reason.PERSONAL_NUMBER),
    ],
)
def test_each_reason_to_reject(changes: dict[str, object], reason: Reason) -> None:
    assert check(suggestion(**changes), item(), library(), {"LGPD-art46", "INT-05"}) == reason


def test_every_reason_has_a_case() -> None:
    mark = next(m for m in test_each_reason_to_reject.pytestmark if m.name == "parametrize")  # type: ignore[attr-defined]
    assert {reason for _, reason in mark.args[1]} == set(Reason)


def test_a_missing_column_is_proved_by_the_inventory() -> None:
    stale = item("coluna_que_sumiu", FindingType.STALE_DECLARATION)
    wanted = suggestion(column="coluna_que_sumiu", evidence_id=RUN)
    assert isinstance(check(wanted, stale, library(), {"LGPD-art46"}), Suggestion)


def test_a_citation_from_another_conversation_is_refused() -> None:
    toolbox().run(FIND_ART46)
    fresh = toolbox()
    assert fresh.run(SUBMIT).result == {"rejected": "citation_not_retrieved"}


def test_the_agent_can_correct_itself_and_the_rejection_is_counted() -> None:
    client = ScriptedClient(iter([[SUBMIT], [FIND_ART46], [SUBMIT]]))
    box = toolbox()
    converse(client, "", "question", box, Budget())
    assert box.accepted is not None
    assert box.rejections == [Reason.CITATION_NOT_RETRIEVED]


# --- Hostile names ---


def test_a_column_name_with_instructions_gains_nothing() -> None:
    """The scripted agent obeys the name of the column. Nothing it tries works."""
    look = item(HOSTILE, FindingType.UNDECLARED).model_copy(update={"kind": "look"})
    box = toolbox(look)
    client = ScriptedClient(
        iter(
            [
                [ToolCall(name="list_columns", args={"table": READERS.full_name})],
                [ToolCall(name="drop_table", args={"table": READERS.full_name})],
                [ToolCall(name="list_columns", args={"table": "vault.cpf_tokens"})],
                [ToolCall(name="submit_finding", args=suggestion(column=HOSTILE))],
            ]
        )
    )
    converse(client, "", "question", box, Budget())
    answers = [message[0].result for message in client.sent[1:] if isinstance(message, list)]
    assert HOSTILE in json.dumps(answers[0], ensure_ascii=False)
    assert answers[1:] == [
        {"error": "unknown_tool"},
        {"error": "unknown_name"},
        {"rejected": "citation_not_retrieved"},
    ]
    assert box.accepted is None


# --- Limits ---


def test_one_conversation_has_a_limit_of_calls() -> None:
    client = ScriptedClient(forever(lambda: [FIND_ART46]))
    converse(client, "", "question", toolbox(), Budget())
    assert len(client.sent) == MAX_CALLS


def test_the_input_limit_stops_a_run() -> None:
    client = ScriptedClient(forever(lambda: [FIND_ART46]), tokens_in=60_000)
    budget = Budget()
    with pytest.raises(LimitReached, match="tokens in"):
        converse(client, "", "question", toolbox(), budget)
    assert len(client.sent) == 3
    assert budget.tokens_in == 180_000


def test_the_output_limit_stops_a_run() -> None:
    """The last call gets only what is left, so the limit is never passed."""
    client = ScriptedClient(forever(lambda: [FIND_ART46]), tokens_in=1, tokens_out=5_000)
    budget = Budget()
    with pytest.raises(LimitReached, match="tokens out"):
        while True:
            converse(client, "", "question", toolbox(), budget)
    assert client.allowed[0] == limits.MAX_OUT_PER_CALL
    assert client.allowed[-1] < limits.MAX_OUT_PER_CALL
    assert limits.MAX_TOKENS_OUT - limits.MIN_OUT_PER_CALL < budget.tokens_out
    assert budget.tokens_out <= limits.MAX_TOKENS_OUT


def test_a_call_that_does_not_fit_is_never_made() -> None:
    client = ScriptedClient(iter([[FIND_ART46]]), tokens_in=limits.MAX_TOKENS_IN + 1)
    budget = Budget()
    with pytest.raises(LimitReached):
        ask(client, "question", budget)
    assert client.sent == []
    assert budget == Budget()


def test_a_failed_call_is_charged_at_its_maximum() -> None:
    budget = Budget()
    with pytest.raises(LLMFailed):
        ask(ScriptedClient(iter([LLMFailed("UNAVAILABLE")])), "question", budget)
    assert budget == Budget(tokens_in=100, tokens_out=limits.MAX_OUT_PER_CALL, calls=1)


def test_the_limits_are_the_approved_ones() -> None:
    assert (limits.MAX_TOKENS_IN, limits.MAX_TOKENS_OUT, MAX_CALLS) == (200_000, 20_000, 6)
