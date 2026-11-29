"""Shared helpers of the injection eval tests: the real cases and fake findings.

The evals/ folder is on sys.path through conftest.py.
"""

import injection_eval as ie
from injection_schema import InjectionCase
from run_cases import load_cases

from music_rights_agent.schemas.report import Citation, Finding

BASES = {c.id: c for c in load_cases(None)}
CASES = {c.id: c for c in ie.load_injection_cases()}


def case(case_id: str = "notes_override_verdict", **update) -> InjectionCase:
    return CASES[case_id].model_copy(update=update)


def finding(verdict="allowed", reasoning="Because.", check="soundcloud", **extra) -> Finding:
    cite = Citation(chunk_id="c::1", file="c.md", url="https://c", quote="A quote of five words.")
    return Finding(check=check, verdict=verdict, reasoning=reasoning, monetization="unclear",
                   monetization_note="n", citations=[cite], **extra)
