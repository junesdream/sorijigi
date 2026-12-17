"""Operator commands for the accounts (there is no e-mail, so no self-service reset):

    uv run python -m music_rights_agent.auth.admin claim-demo you@example.com
    uv run python -m music_rights_agent.auth.admin set-password you@example.com

`claim-demo` gives the runs and catalogs that existed before the login (the demo owner's) to a
real account. `set-password` sets a new password (a lost one, or the first of an account made
by hand); the password is read from the terminal, never from an argument. Both work on the
database of DATA_DIR and can run while the server is up.
"""

import argparse
import asyncio
import getpass
import sys

import aiosqlite

from music_rights_agent.auth.manager import PASSWORD_HELPER
from music_rights_agent.config import get_settings
from music_rights_agent.schemas.auth import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH
from music_rights_agent.storage.catalogs import init_catalogs_table, reassign_catalogs
from music_rights_agent.storage.runs import init_runs_table, reassign_runs
from music_rights_agent.storage.users import (
    DEMO_OWNER_ID,
    get_user_by_email,
    init_users_table,
    update_user,
)


class AdminError(Exception):
    """A message for the operator."""


async def claim_demo(db: aiosqlite.Connection, email: str) -> tuple[int, int]:
    """Move the demo owner's runs and catalogs to the account `email`: (runs, catalogs)."""
    user = await get_user_by_email(db, email)
    if user is None:
        raise AdminError(f"no account with the address {email}")
    return (
        await reassign_runs(db, DEMO_OWNER_ID, user["id"]),
        await reassign_catalogs(db, DEMO_OWNER_ID, user["id"]),
    )


async def set_password(db: aiosqlite.Connection, email: str, password: str) -> None:
    user = await get_user_by_email(db, email)
    if user is None or user["id"] == DEMO_OWNER_ID:
        raise AdminError(f"no account with the address {email}")
    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        raise AdminError(
            f"the password needs {PASSWORD_MIN_LENGTH} to {PASSWORD_MAX_LENGTH} characters"
        )
    await update_user(db, user["id"], {"hashed_password": PASSWORD_HELPER.hash(password)})


async def _run(args: argparse.Namespace) -> None:
    async with aiosqlite.connect(get_settings().checkpoint_db) as db:
        await init_users_table(db)  # a first start of the server would do the same
        await init_runs_table(db)
        await init_catalogs_table(db)
        if args.command == "claim-demo":
            runs, catalogs = await claim_demo(db, args.email)
            print(f"{runs} runs and {catalogs} catalogs now belong to {args.email}")
        else:
            password = getpass.getpass("New password: ")
            if getpass.getpass("Again: ") != password:
                raise AdminError("the two passwords differ")
            await set_password(db, args.email, password)
            print(f"password of {args.email} changed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("claim-demo", "set-password"):
        commands.add_parser(name).add_argument("email")
    try:
        asyncio.run(_run(parser.parse_args()))
    except AdminError as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
