"""Licence classes of the audio stages: the non-commercial ones need the flag."""

import pytest

from music_rights_agent.audio.stages import LICENCE_CLASS, allowed
from music_rights_agent.config import Settings


def test_clear_stages_always_run_and_noncommercial_ones_need_the_flag():
    off = Settings(_env_file=None, audio_noncommercial=False)
    on = Settings(_env_file=None, audio_noncommercial=True)
    for stage, kind in LICENCE_CLASS.items():
        assert allowed(stage, on)
        assert allowed(stage, off) == (kind == "clear")


def test_the_classes_are_those_of_the_licence_table():
    clear = {s for s, k in LICENCE_CLASS.items() if k == "clear"}
    assert clear == {"A2", "B", "E", "G"}  # A2: a paid plan allows commercial use
    assert set(LICENCE_CLASS) == {*"ABCDEFG", "A2"}


def test_an_unknown_stage_is_an_error_not_a_no():
    with pytest.raises(KeyError):
        allowed("Z", Settings(_env_file=None))
