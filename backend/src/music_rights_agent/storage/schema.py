"""The app's tables in app.db, created in one place.

Every code path that opens the app database (the API, the operator commands, the retention
command, tests that drive the stream without the app) calls init_tables, so none of them can miss
a table that a shared function reads (the stream reads `upload_packs` for the stored cost). Each
init is idempotent and migrates tables of older versions. The checkpointer creates its own tables.
"""

import aiosqlite

from music_rights_agent.storage.audio_jobs import init_audio_jobs_table
from music_rights_agent.storage.catalogs import init_catalogs_table
from music_rights_agent.storage.policy_checks import init_policy_checks_table
from music_rights_agent.storage.rechecks import init_rechecks_table
from music_rights_agent.storage.runs import init_runs_table
from music_rights_agent.storage.upload_packs import init_upload_packs_table
from music_rights_agent.storage.users import init_users_table


async def init_tables(db: aiosqlite.Connection) -> None:
    """Create or migrate every table. Users come before runs: runs from before the login are
    given to the demo owner (storage/users.py)."""
    await init_users_table(db)
    await init_runs_table(db)
    await init_catalogs_table(db)
    await init_upload_packs_table(db)
    await init_policy_checks_table(db)
    await init_rechecks_table(db)
    await init_audio_jobs_table(db)
