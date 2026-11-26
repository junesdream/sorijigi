from pathlib import Path

import pytest
import yaml

POLICIES_DIR = Path(__file__).resolve().parents[1] / "data" / "policies"
REQUIRED_KEYS = {"source", "source_type", "authority", "title", "url", "revised", "as_of"}
SOURCE_TYPES = {"platform", "ai_tool", "distributor"}
AUTHORITIES = {"official", "press"}

POLICY_FILES = sorted(POLICIES_DIR.glob("*.md"))


def read_frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path.name}: missing frontmatter"
    _, frontmatter, _ = text.split("---\n", 2)
    return yaml.safe_load(frontmatter)


def test_policy_files_exist() -> None:
    assert POLICY_FILES, f"no policy snapshots in {POLICIES_DIR}"


@pytest.mark.parametrize("path", POLICY_FILES, ids=lambda p: p.name)
def test_policy_frontmatter(path: Path) -> None:
    meta = read_frontmatter(path)

    missing = REQUIRED_KEYS - meta.keys()
    assert not missing, f"{path.name}: missing keys {sorted(missing)}"
    assert meta["source_type"] in SOURCE_TYPES, f"{path.name}: bad source_type"
    assert meta["authority"] in AUTHORITIES, f"{path.name}: bad authority"
