"""A chat model that plays a script (no network): the answers of a test, one per model call."""

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field


class ScriptedModel(BaseChatModel):
    script: list  # AIMessage answers, or an Exception to raise; the last one repeats
    calls: int = 0
    seen: list = Field(default_factory=list)  # message texts of every call
    bound: list = Field(default_factory=list)  # tool names offered to the model

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        self.bound = [getattr(t, "__name__", None) or getattr(t, "name", str(t)) for t in tools]
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls += 1
        self.seen.append([str(m.content) for m in messages])
        item = self.script[min(self.calls, len(self.script)) - 1]
        if isinstance(item, Exception):
            raise item
        return ChatResult(generations=[ChatGeneration(message=item)])
