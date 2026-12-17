"""evals/freeze.py: a held-out set can only be run unchanged since its freeze."""

import json

import freeze
import pytest


@pytest.fixture
def heldout(tmp_path, monkeypatch):
    path = tmp_path / "heldout.json"
    path.write_text(json.dumps([{"id": "a"}, {"id": "b"}]))
    cases = tmp_path / "cases_heldout"
    cases.mkdir()
    (cases / "x.json").write_text("{}")
    monkeypatch.setattr(freeze, "HELDOUT_PATHS", {"h-ret": path, "h-agent": tmp_path / "none.json",
                                                   "h-e2e": cases})
    return path, tmp_path / "freeze.json"


def test_an_unfrozen_set_cannot_be_run(heldout) -> None:
    _, freeze_path = heldout

    with pytest.raises(SystemExit, match="not frozen"):
        freeze.require_frozen(["h-ret"], freeze_path)


def test_a_frozen_set_returns_its_hash(heldout) -> None:
    path, freeze_path = heldout
    written = freeze.write_freeze(freeze_path=freeze_path)

    hashes = freeze.require_frozen(["h-ret"], freeze_path)

    assert set(written.sets) == {"h-ret", "h-e2e"}  # h-agent does not exist yet
    assert hashes["h-ret"] == written.sets["h-ret"].sha256 == freeze.digest(path)[0]
    assert written.sets["h-ret"].n == 2 and written.sets["h-e2e"].n == 1


def test_a_set_changed_after_the_freeze_is_burnt(heldout) -> None:
    path, freeze_path = heldout
    freeze.write_freeze(freeze_path=freeze_path)
    path.write_text(json.dumps([{"id": "a"}, {"id": "b"}, {"id": "c"}]))

    with pytest.raises(SystemExit, match="changed after the freeze"):
        freeze.require_frozen(["h-ret"], freeze_path)


def test_a_changed_case_directory_is_detected_too(heldout) -> None:
    _, freeze_path = heldout
    written = freeze.write_freeze(freeze_path=freeze_path)
    cases = freeze.HELDOUT_PATHS["h-e2e"]
    (cases / "y.json").write_text("{}")

    with pytest.raises(SystemExit, match="changed after the freeze"):
        freeze.require_frozen(["h-e2e"], freeze_path)
    assert written.sets["h-e2e"].n == 1


def test_a_second_freeze_needs_force(heldout) -> None:
    _, freeze_path = heldout
    freeze.write_freeze(freeze_path=freeze_path)

    with pytest.raises(SystemExit, match="--force"):
        freeze.write_freeze(freeze_path=freeze_path)
    assert freeze.write_freeze(force=True, freeze_path=freeze_path).sets


def test_nothing_to_freeze_is_an_error(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(freeze, "HELDOUT_PATHS", {"h-ret": tmp_path / "missing.json"})

    with pytest.raises(SystemExit, match="no held-out set"):
        freeze.write_freeze(freeze_path=tmp_path / "f.json")


def test_a_frozen_but_deleted_set_is_reported(heldout) -> None:
    path, freeze_path = heldout
    freeze.write_freeze(freeze_path=freeze_path)
    path.unlink()

    with pytest.raises(SystemExit, match="does not exist"):
        freeze.require_frozen(["h-ret"], freeze_path)


def test_the_development_sets_need_no_freeze() -> None:
    assert freeze.require_frozen([]) == {}
