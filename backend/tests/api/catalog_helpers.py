"""Shared helpers of the catalog tests: build a CSV, upload it, look into the database."""

HEADER = "title,artist,ai_tool,target_platforms,monetize"
ROW = "Song A,Artist,suno,spotify|youtube_channel,true"
BAD_CODE = {"X-Access-Code": "wrong"}


def csv_bytes(*rows: str, header: str = HEADER) -> bytes:
    return "\n".join([header, *rows]).encode()


def upload(client, data: bytes, **kwargs):
    return client.post("/catalogs", files={"file": ("catalog.csv", data, "text/csv")}, **kwargs)


def create(client, *rows: str) -> dict:
    response = upload(client, csv_bytes(*(rows or (ROW,))))
    assert response.status_code == 201, response.text
    return response.json()


async def _count(db, table: str) -> int:
    async with db.execute(f"SELECT COUNT(*) FROM {table}") as cursor:  # fixed names only
        return (await cursor.fetchone())[0]


def stored(client, table: str) -> int:
    """Rows in a table (the connection lives in the client's loop, so ask through its portal)."""
    return client.portal.call(_count, client.app.state.db, table)


def stream(client, run_id: str):
    return client.get(f"/runs/{run_id}/stream")
