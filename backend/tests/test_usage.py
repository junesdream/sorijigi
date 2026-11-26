"""Usage recording from model calls: tokens and the cost OpenRouter reports (never estimated)."""

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from music_rights_agent.graph.usage import UsageRecorder, record_usage


def reply(tokens_in=100, tokens_out=10, cost: float | None = 0.002) -> AIMessage:
    """An AIMessage shaped like a ChatOpenAI response from OpenRouter."""
    raw = {"prompt_tokens": tokens_in, "completion_tokens": tokens_out}
    if cost is not None:
        raw["cost"] = cost
    return AIMessage(
        content="x",
        usage_metadata={
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "total_tokens": tokens_in + tokens_out,
        },
        response_metadata={"token_usage": raw},
    )


def end(recorder: UsageRecorder, message: AIMessage) -> None:
    recorder.on_chat_model_start({}, [[]])
    recorder.on_llm_end(LLMResult(generations=[[ChatGeneration(message=message)]]))


def test_sums_tokens_and_cost_over_calls():
    recorder = UsageRecorder()
    end(recorder, reply(100, 10, 0.002))
    end(recorder, reply(300, 20, 0.005))
    usage = recorder.snapshot("spotify", 1.23456)
    assert (usage.node, usage.tokens_in, usage.tokens_out) == ("spotify", 400, 30)
    assert usage.cost_usd == 0.007
    assert usage.duration_s == 1.235


def test_cost_is_none_when_openrouter_returns_none():
    recorder = UsageRecorder()
    end(recorder, reply(cost=None))
    usage = recorder.snapshot("spotify", 0.1)
    assert usage.cost_usd is None  # never estimated from tokens
    assert usage.tokens_in == 100
    assert recorder.known_cost_usd == 0.0


def test_one_unpriced_call_makes_the_node_cost_unknown_but_keeps_the_known_part():
    recorder = UsageRecorder()
    end(recorder, reply(cost=0.002))
    end(recorder, reply(cost=None))
    assert recorder.snapshot("n", 0.1).cost_usd is None
    assert recorder.known_cost_usd == 0.002


def test_call_still_running_counts_as_unpriced():
    recorder = UsageRecorder()
    end(recorder, reply(cost=0.002))
    recorder.on_chat_model_start({}, [[]])  # e.g. cancelled by a timeout, no response
    assert recorder.snapshot("n", 0.1).cost_usd is None


def test_no_model_calls_cost_nothing():
    usage = UsageRecorder().snapshot("n", 0.0)
    assert (usage.tokens_in, usage.tokens_out, usage.cost_usd) == (0, 0, 0.0)


def test_non_numeric_cost_is_ignored():
    recorder = UsageRecorder()
    end(recorder, reply(cost=None).model_copy(
        update={"response_metadata": {"token_usage": {"cost": "0.5"}}}
    ))
    assert recorder.snapshot("n", 0.1).cost_usd is None


def test_record_usage_sees_model_calls_through_the_callback_hook():
    model = GenericFakeChatModel(messages=iter([reply(100, 10, 0.002), reply(50, 5, 0.001)]))
    with record_usage() as recorder:
        model.invoke("hi")
        model.invoke("again")
    model.messages = iter([reply()])
    model.invoke("outside the block")  # not recorded
    usage = recorder.snapshot("n", 0.0)
    assert (usage.tokens_in, usage.tokens_out) == (150, 15)
    assert usage.cost_usd == 0.003
