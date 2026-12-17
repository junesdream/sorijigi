"""Freeze the held-out sets before any variant is run (plan section 2, rule 1).

  uv run python evals/freeze.py write    record the SHA-256 of every held-out set that exists
  uv run python evals/freeze.py check    compare the files with the record

`write` refuses to replace an existing record (that would burn the sets): use --force and say so
in the run notes. retrieval_eval.py and run_cases.py call `require_frozen` before they read a
held-out set, so a set that changed after the freeze cannot be run."""

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from manifest import git
from pydantic import BaseModel

HERE = Path(__file__).parent
FREEZE_PATH = HERE / "heldout_freeze.json"
HELDOUT_PATHS = {
    "h-ret": HERE / "retrieval_cases_heldout.json",
    "h-agent": HERE / "retrieval_cases_heldout_agent.json",
    "h-e2e": HERE / "cases_heldout",  # a directory of case files, like evals/cases
}


class FrozenSet(BaseModel):
    path: str
    sha256: str
    n: int


class FreezeFile(BaseModel):
    frozen_at: str
    commit: str | None
    sets: dict[str, FrozenSet]


def digest(path: Path) -> tuple[str, int]:
    """SHA-256 and number of items of a set: a JSON list, or a directory of case files."""
    if path.is_dir():
        files = sorted(path.glob("*.json"))
        sha = hashlib.sha256()
        for file in files:
            sha.update(file.name.encode())
            sha.update(file.read_bytes())
        return sha.hexdigest(), len(files)
    data = path.read_bytes()
    return hashlib.sha256(data).hexdigest(), len(json.loads(data))


def load_freeze(path: Path = FREEZE_PATH) -> FreezeFile | None:
    return FreezeFile.model_validate_json(path.read_text("utf-8")) if path.exists() else None


def require_frozen(names: list[str], freeze_path: Path = FREEZE_PATH) -> dict[str, str]:
    """The SHA-256 of each named held-out set, or SystemExit: not frozen, or changed since."""
    freeze = load_freeze(freeze_path)
    hashes: dict[str, str] = {}
    for name in names:
        path = HELDOUT_PATHS[name]
        if freeze is None or name not in freeze.sets:
            raise SystemExit(f"{name} is not frozen: run `uv run python evals/freeze.py write`")
        if not path.exists():
            raise SystemExit(f"{name} is frozen, but {path.name} does not exist")
        sha, _ = digest(path)
        if sha != freeze.sets[name].sha256:
            raise SystemExit(f"{name} changed after the freeze ({path.name}): the set is burnt; "
                             "a new version needs a new freeze, said in the run notes")
        hashes[name] = sha
    return hashes


def write_freeze(force: bool = False, freeze_path: Path = FREEZE_PATH) -> FreezeFile:
    if freeze_path.exists() and not force:
        raise SystemExit(f"{freeze_path.name} exists; --force replaces it and burns the sets")
    sets = {}
    for name, path in HELDOUT_PATHS.items():
        if path.exists():
            sha, n = digest(path)
            sets[name] = FrozenSet(path=path.name, sha256=sha, n=n)
    if not sets:
        raise SystemExit("no held-out set exists yet (plan section 2)")
    freeze = FreezeFile(frozen_at=datetime.now(UTC).isoformat(), commit=git("rev-parse", "HEAD"),
                        sets=sets)
    freeze_path.write_text(freeze.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return freeze


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=["write", "check"])
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.action == "write":
        freeze = write_freeze(args.force)
        print(f"frozen {', '.join(f'{k} (n={v.n})' for k, v in freeze.sets.items())}")
        print("commit this file before the first variant run")
    else:
        freeze = load_freeze()
        if freeze is None:
            raise SystemExit("not frozen yet")
        require_frozen(list(freeze.sets))
        print("ok: " + ", ".join(freeze.sets))


if __name__ == "__main__":
    main()
