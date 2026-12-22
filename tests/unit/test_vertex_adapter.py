"""The Gemini adapter: no hidden calls, no leaked messages, and nothing lost (R11)."""

import traceback
from unittest.mock import MagicMock, patch

import pytest
from google.genai import errors, types

from auditor.adapters.vertex.llm import VertexChat, VertexClient
from auditor.core.models import ToolResult, ToolSpec
from auditor.core.ports import LLMFailed

TOOL = ToolSpec(name="look", description="Looks.", parameters={"type": "object", "properties": {}})
SECRET_TEXT = "text that was sent to the model"


def reply(*parts: types.Part) -> types.GenerateContentResponse:
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=list(parts)))],
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=50, candidates_token_count=7, thoughts_token_count=5
        ),
    )


def chat(sdk: MagicMock) -> VertexChat:
    return VertexChat(sdk, "a-model", "instructions", [TOOL])


def test_the_sdk_never_retries_by_itself() -> None:
    with patch("auditor.adapters.vertex.llm.genai.Client") as created:
        VertexClient("a-project", "a-model")
    options = created.call_args.kwargs["http_options"]
    assert options.retry_options.attempts == 1


def test_each_call_is_capped_and_nothing_is_called_automatically() -> None:
    sdk = MagicMock()
    sdk.models.generate_content.return_value = reply(types.Part(text="done"))
    chat(sdk).send("question", 300)
    config = sdk.models.generate_content.call_args.kwargs["config"]
    assert config.max_output_tokens == 300
    assert config.automatic_function_calling.disable is True


def test_the_count_covers_the_instructions_the_tools_and_the_history() -> None:
    sdk = MagicMock()
    sdk.models.generate_content.return_value = reply(types.Part(text="done"))
    sdk.models.count_tokens.return_value = types.CountTokensResponse(total_tokens=9)
    talk = chat(sdk)
    talk.send("first", 300)
    assert talk.count_next("second") == 9
    counted = sdk.models.count_tokens.call_args.kwargs
    assert counted["config"].system_instruction.startswith("instructions")
    assert '"parameters": {"type": "object"' in counted["config"].system_instruction
    assert len(counted["contents"]) == 3


def test_thinking_counts_as_tokens_out() -> None:
    sdk = MagicMock()
    sdk.models.generate_content.return_value = reply(types.Part(text="done"))
    step = chat(sdk).send("question", 300)
    assert (step.tokens_in, step.tokens_out) == (50, 12)


def test_a_reply_is_sent_back_unchanged_with_the_results_in_order() -> None:
    """Gemini refuses a conversation whose signatures were changed or lost."""
    asked = [
        types.Part(
            function_call=types.FunctionCall(id=name, name="look", args={"at": name}),
            thought_signature=b"signature",
        )
        for name in ("a", "b")
    ]
    sdk = MagicMock()
    sdk.models.generate_content.side_effect = [reply(*asked), reply(types.Part(text="done"))]
    talk = chat(sdk)
    step = talk.send("question", 300)
    assert [call.args for call in step.calls] == [{"at": "a"}, {"at": "b"}]
    talk.send([ToolResult(name="look", result={"n": n}) for n in (1, 2)], 300)
    _, answer, results = sdk.models.generate_content.call_args.kwargs["contents"]
    assert answer.parts == asked
    responses = [part.function_response for part in results.parts]
    assert [(r.id, r.response) for r in responses] == [("a", {"n": 1}), ("b", {"n": 2})]


@pytest.mark.parametrize(
    ("error", "kind"),
    [
        (errors.APIError(429, {"error": {"status": "RESOURCE_EXHAUSTED", "message": SECRET_TEXT}}),
         "RESOURCE_EXHAUSTED"),
        (ConnectionError(SECRET_TEXT), "ConnectionError"),
    ],
)  # fmt: skip
def test_an_error_keeps_only_its_kind(error: Exception, kind: str) -> None:
    sdk = MagicMock()
    sdk.models.generate_content.side_effect = error
    sdk.models.count_tokens.side_effect = error
    for action in (lambda: chat(sdk).send("q", 300), lambda: chat(sdk).count_next("q")):
        with pytest.raises(LLMFailed) as caught:
            action()
        assert str(caught.value) == kind
        assert SECRET_TEXT not in "".join(traceback.format_exception(caught.value))


def test_a_reply_without_usage_counts_as_a_failure() -> None:
    sdk = MagicMock()
    sdk.models.generate_content.return_value = types.GenerateContentResponse()
    with pytest.raises(LLMFailed, match="NO_USAGE"):
        chat(sdk).send("question", 300)
