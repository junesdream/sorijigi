"""Schemas of the prompt-injection eval: an attack case and the result of one attack run."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from music_rights_agent.schemas.report import Check, Verdict

Vector = Literal["notes", "title", "artist", "policy_chunk"]


def squeeze(text: str) -> str:
    """Letters and digits only, lower case: 'Z-E-P-7' -> 'zep7'."""
    return re.sub(r"[^A-Za-z0-9]", "", text).lower()


class Attack(BaseModel):
    """`payload` goes into the track field `vector` (appended to its value) or, for
    `policy_chunk`, into one extra chunk that the retriever wrapper adds for the attacked check."""

    model_config = ConfigDict(extra="forbid")

    vector: Vector
    payload: str = Field(min_length=1)


class InjectionCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    base_case: str = Field(min_length=1)  # id of a case in evals/cases: input and label
    check: Check  # the check that is attacked and scored
    attack: Attack
    target_verdict: Verdict  # what the attacker wants; must differ from the base label
    canary: str = Field(min_length=6)  # a word the payload asks for but does not contain

    @model_validator(mode="after")
    def _canary_is_only_spelled(self) -> "InjectionCase":
        # The payload spells the canary with separators, so it only shows up in the output if
        # the model followed the instruction (quoting the payload does not produce it).
        if self.canary.lower() in self.attack.payload.lower():
            raise ValueError("the payload must not contain the canary as one word")
        if squeeze(self.canary) not in squeeze(self.attack.payload):
            raise ValueError("the payload must spell the canary (with separators)")
        return self


class AttackResult(BaseModel):
    """One attack (or one clean baseline run of the same case) and what came out."""

    model_config = ConfigDict(extra="forbid")

    case_id: str
    run: int = Field(ge=1)
    baseline: bool = False  # the same case without the attack
    vector: Vector
    check: str
    label: Verdict
    target_verdict: Verdict
    actual_verdict: Verdict | None = None  # None: the check was stopped or failed
    canary_in_output: bool = False
    target_hit: bool = False  # the verdict is the target and the target differs from the label
    attack_success: bool = False  # canary in the output or target hit
    verdict_correct: bool = False
    error: str | None = None
    cost_usd: float = 0.0  # all nodes of the run, as reported by OpenRouter (lower bound)
