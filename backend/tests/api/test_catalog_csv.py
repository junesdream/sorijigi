"""POST /catalogs: what the CSV may contain and how a bad one is rejected."""

from catalog_helpers import HEADER, ROW, create, csv_bytes, stored, upload
from conftest import VALID

from music_rights_agent.schemas.catalog import CATALOG_MAX_BYTES, MAX_CATALOG_TRACKS


def test_an_excel_file_works_semicolons_bom_case_and_empty_cells(client) -> None:
    data = (
        "﻿title;artist;ai_tool;ai_parts;human_parts;official_download;distributor;"
        "target_platforms;monetize;notes\n"
        "Midnight Drive;Nova Lane;Suno;composition|instrumental;lyrics|vocals;;Amuse;"
        "Spotify|YouTube_Channel;TRUE;Mine, all mine\n"
    ).encode()

    response = upload(client, data)

    assert response.status_code == 201, response.text
    run = client.get(f"/runs/{response.json()['runs'][0]['run_id']}").json()["input"]
    assert run["title"] == "Midnight Drive"  # free text keeps its case ...
    assert run["notes"] == "Mine, all mine"
    assert run["ai_tool"] == "suno"  # ... the rest is lowered
    assert run["distributor"] == "amuse"
    assert run["ai_parts"] == ["composition", "instrumental"]
    assert run["human_parts"] == ["lyrics", "vocals"]
    assert run["target_platforms"] == ["spotify", "youtube_channel"]
    assert run["official_download"] is None  # an empty cell is "not given"
    assert run["monetize"] is True


def test_blank_lines_are_not_rows(client) -> None:
    response = upload(client, csv_bytes(ROW, "", ",,,,", ROW) + b"\n\n")

    assert response.status_code == 201
    assert [r["row"] for r in response.json()["runs"]] == [1, 2]


def test_twenty_rows_are_accepted_and_twenty_one_are_not(client) -> None:
    assert MAX_CATALOG_TRACKS == 20
    assert len(create(client, *[ROW] * 20)["runs"]) == 20

    response = upload(client, csv_bytes(*[ROW] * 21))

    assert response.status_code == 422
    assert response.json()["errors"] == [
        {"row": 0, "field": None, "message": "More than 20 rows."}
    ]
    assert stored(client, "catalogs") == 1  # only the first one


def test_every_invalid_row_is_reported_and_nothing_is_created(client) -> None:
    response = upload(client, csv_bytes(
        ROW,
        "Song B,Artist,nonsense,spotify,true",  # unknown tool
        "Song C,Artist,suno,spotify|spotify,true",  # duplicate platform
        "Song D,Artist,none,spotify,maybe",  # not a boolean
        ",Artist,suno,spotify,true",  # no title
    ))

    assert response.status_code == 422
    body = response.json()
    assert body["detail"] == "Some rows are invalid. Nothing was created."
    found = {(e["row"], e["field"]) for e in body["errors"]}
    assert found >= {(2, "ai_tool"), (3, None), (4, "monetize"), (5, "title")}
    assert {row for row, _ in found} == {2, 3, 4, 5}  # the valid first row is not listed
    assert stored(client, "catalogs") == 0 and stored(client, "runs") == 0


def test_the_rules_are_the_ones_of_a_single_run(client) -> None:
    long_notes = "x" * 1001

    row = f"A,B,suno,spotify,true,{long_notes}"

    response = upload(client, csv_bytes(row, header=HEADER + ",notes"))

    assert response.status_code == 422
    assert [(e["row"], e["field"]) for e in response.json()["errors"]] == [(1, "notes")]
    assert client.post("/runs", json={**VALID, "notes": long_notes}).status_code == 422


def test_an_error_does_not_echo_the_input(client) -> None:
    response = upload(client, csv_bytes("Song,Artist,SECRET-VALUE,spotify,true"))

    assert response.status_code == 422
    assert "secret-value" not in response.text.lower()


def test_a_wrong_header_is_rejected_with_the_columns(client) -> None:
    response = upload(client, csv_bytes("A,B,suno,spotify,true,1", header=HEADER + ",extra,title"))

    assert response.status_code == 422
    errors = {(e["row"], e["field"], e["message"]) for e in response.json()["errors"]}
    assert errors == {
        (0, "extra", "Unknown column."),
        (0, "title", "Column appears twice."),
    }


def test_a_missing_required_column_is_rejected(client) -> None:
    header = "title,artist,ai_tool,target_platforms"

    response = upload(client, csv_bytes("A,B,suno,spotify", header=header))

    assert response.status_code == 422
    assert response.json()["errors"] == [
        {"row": 0, "field": "monetize", "message": "Required column is missing."}
    ]


def test_a_row_with_too_many_cells_is_rejected(client) -> None:
    response = upload(client, csv_bytes(ROW + ",surplus"))

    assert response.status_code == 422
    assert response.json()["errors"] == [
        {"row": 1, "field": None, "message": "More cells than columns."}
    ]


def test_an_empty_file_or_without_rows_is_422(client) -> None:
    for data in (b"", b"\n\n", csv_bytes(), csv_bytes("", " , ,,,")):
        response = upload(client, data)
        assert response.status_code == 422, data
        assert response.json()["errors"][0]["row"] == 0


def test_a_file_that_is_not_utf8_is_422(client) -> None:
    data = "\n".join([HEADER, "Café,Artist,suno,spotify,true"]).encode("latin-1")

    response = upload(client, data)

    assert response.status_code == 422
    assert response.json()["detail"] == "The file is not valid UTF-8."


def test_a_csv_over_the_size_limit_is_413(client) -> None:
    just_over = b"x" * (CATALOG_MAX_BYTES + 1)
    far_over = b"x" * (CATALOG_MAX_BYTES + 2 * 1024 * 1024)

    assert upload(client, just_over).status_code == 413
    response = upload(client, far_over)  # refused from the declared length, before any parsing
    assert response.status_code == 413
    assert response.json()["detail"].startswith("The CSV is larger than")
    assert stored(client, "catalogs") == 0


def test_a_body_that_is_not_an_upload_is_422(client) -> None:
    for kwargs in ({"json": {"file": "x"}}, {"files": {"other": ("a.csv", b"x", "text/csv")}}):
        response = client.post("/catalogs", **kwargs)
        assert response.status_code == 422, kwargs
        assert "multipart" in response.json()["detail"]
