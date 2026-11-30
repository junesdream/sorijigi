"""Shared helpers of the baseline eval tests: the real case, the track and a fake finding.

The evals/ folder is on sys.path through conftest.py.
"""

import baseline_eval as be
from run_cases import load_cases

from music_rights_agent.schemas.report import Finding
from music_rights_agent.schemas.track import TrackInput

CASE = next(c for c in load_cases(None) if c.id == "ai_persona_multi")
NODES = be.node_order(CASE)  # license_check, spotify, apple_music, soundcloud
THIRD = NODES[2]
TRACK = TrackInput(title="S", artist="A", ai_tool="suno", target_platforms=["spotify"],
                   monetize=True)


def unclear(check: str) -> Finding:
    return Finding(check=check, verdict="unclear", reasoning="r", monetization="unclear",
                   monetization_note="n")
