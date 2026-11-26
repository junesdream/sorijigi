"""Token and cost usage of one graph node, as reported by the model provider."""

from pydantic import BaseModel, ConfigDict, Field


class NodeUsage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node: str
    tokens_in: int = Field(ge=0)
    tokens_out: int = Field(ge=0)
    # Cost in USD exactly as OpenRouter returned it. None = not (fully) reported; never estimated.
    cost_usd: float | None
    duration_s: float = Field(ge=0)
