"""A failing check must leave its full traceback in the server log (the report only keeps
"ExceptionType: message")."""

import logging

from music_rights_agent.graph import agent
from music_rights_agent.schemas.track import TrackInput

TRACK = TrackInput(
    title="Song", artist="Artist", ai_tool="suno", target_platforms=["spotify"], monetize=True
)


class FailingAgent:
    async def ainvoke(self, _input):
        raise RuntimeError("boom from the agent")


async def test_a_failing_check_logs_the_traceback(monkeypatch, caplog) -> None:
    monkeypatch.setattr(agent, "_check_agent", lambda sources: FailingAgent())

    with caplog.at_level(logging.WARNING, logger=agent.logger.name):
        update = await agent.run_check("spotify", ["spotify"], TRACK)

    record = next(r for r in caplog.records if r.levelno == logging.ERROR)
    assert record.exc_info is not None and record.exc_info[0] is RuntimeError
    assert "spotify" in record.getMessage()
    assert "Traceback" in caplog.text and "boom from the agent" in caplog.text
    # the user-facing result is unchanged: an unclear finding and a short error line
    assert update["findings"][0].verdict == "unclear"
    assert update["errors"] == ["spotify: RuntimeError: boom from the agent"]
