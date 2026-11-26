"""Which errors are transient, and the node-level retry policy for the check nodes.

Retries exist on two levels, both for transient errors only:
- one model/tool call is retried by the agent middleware (graph/agent.py), MAX_RETRIES times;
- a check node that still fails with a transient error is run once more by LangGraph
  (NODE_MAX_ATTEMPTS attempts in total). On the last attempt run_check turns the error into an
  "unclear" finding instead of raising, so the graph never crashes.
"""

import openai
from langchain_core.exceptions import ModelError
from langgraph.types import RetryPolicy

from music_rights_agent.config import get_settings

NODE_MAX_ATTEMPTS = 2


def is_transient(exc: BaseException) -> bool:
    """Rate limit (429), server error (5xx), connection problem or timeout of a single call.

    Everything else (invalid request, authentication, validation, programming errors) is not
    retried: a second attempt would fail the same way."""
    if isinstance(exc, ModelError):  # provider-neutral classification, when a provider uses it
        return exc.is_retryable
    return isinstance(
        exc,
        openai.RateLimitError | openai.InternalServerError | openai.APIConnectionError
        | ConnectionError,  # APIConnectionError includes openai.APITimeoutError
    )


def node_retry_policy() -> RetryPolicy:
    return RetryPolicy(
        initial_interval=get_settings().retry_initial_delay_s,
        max_attempts=NODE_MAX_ATTEMPTS,
        retry_on=is_transient,
    )
