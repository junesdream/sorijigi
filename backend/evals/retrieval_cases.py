"""The question sets of evals/retrieval_eval.py.

Development sets (they exist): p1, v2, agent. Held-out sets (to be written, plan section 2):
h-ret (same file format as v2), h-agent (same as agent); both may give `also_acceptable_sections`
for a question with two defensible answers. A held-out set can only be run after it was frozen
(evals/freeze.py).
"""

import json
from dataclasses import dataclass
from pathlib import Path

import frontmatter
from pydantic import BaseModel, ConfigDict, Field

HERE = Path(__file__).parent
DEV_SETS = ("p1", "v2", "agent")
HELDOUT_SETS = ("h-ret", "h-agent")
FILES = {
    "p1": "retrieval_cases.json",
    "v2": "retrieval_cases_v2.json",
    "agent": "retrieval_cases_agent.json",
    "h-ret": "retrieval_cases_heldout.json",
    "h-agent": "retrieval_cases_heldout_agent.json",
}


class P1Item(BaseModel):
    model_config = ConfigDict(extra="ignore")

    question: str
    sources: list[str]
    expected_file: str


class QuestionItem(BaseModel):
    """v2 and h-ret: a creator's question; the filter is the source of the expected file."""

    model_config = ConfigDict(extra="ignore")

    id: str
    question: str
    expected_source: str
    expected_section: str
    also_acceptable_sections: list[str] = Field(default_factory=list)


class AgentItem(BaseModel):
    """agent and h-agent: a query an agent wrote, with the sources of its node."""

    model_config = ConfigDict(extra="ignore")

    id: str
    query: str
    sources: list[str]
    expected_source: str
    expected_section: str
    also_acceptable_sections: list[str] = Field(default_factory=list)


@dataclass
class Case:
    set: str
    id: str
    question: str
    sources: list[str]  # the filter of the "filtered" mode
    expected_file: str
    expected_sections: tuple[str, ...]  # empty: only the file is labelled (p1)

    @property
    def expected_section(self) -> str | None:
        return self.expected_sections[0] if self.expected_sections else None


def source_ids(policies_dir: Path) -> dict[str, str]:
    """file name -> `source` of its front matter (the id the nodes filter on)."""
    return {p.name: frontmatter.load(p).metadata["source"] for p in policies_dir.glob("*.md")}


def set_path(name: str) -> Path:
    return HERE / FILES[name]


def read(name: str) -> list[dict]:
    path = set_path(name)
    if not path.exists():
        raise SystemExit(f"set {name!r} is not written yet: {path.name} does not exist "
                         "(docs/evaluation/retrieval_experiment_plan.md, section 2)")
    return json.loads(path.read_text("utf-8"))


def load_set(name: str, source_of: dict[str, str]) -> list[Case]:
    raw = read(name)
    if name == "p1":
        return [
            Case("p1", f"p1-{n:02d}", item.question, item.sources, item.expected_file, ())
            for n, item in enumerate((P1Item.model_validate(r) for r in raw), 1)
        ]
    if name in ("v2", "h-ret"):
        items = [QuestionItem.model_validate(r) for r in raw]
        return [
            Case(name, i.id, i.question, [source_of[i.expected_source]], i.expected_source,
                 (i.expected_section, *i.also_acceptable_sections))
            for i in items
        ]
    agent_items = [AgentItem.model_validate(r) for r in raw]
    return [
        Case(name, i.id, i.query, i.sources, i.expected_source,
             (i.expected_section, *i.also_acceptable_sections))
        for i in agent_items
    ]


def load_cases(policies_dir: Path, names: tuple[str, ...]) -> list[Case]:
    source_of = source_ids(policies_dir)
    return [case for name in names for case in load_set(name, source_of)]
