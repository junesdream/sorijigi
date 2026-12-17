"""CSV of a catalog -> validated TrackInput rows.

One column per field of TrackInput (same names, same rules: every row is validated by that
model, there is no second rule set). List fields hold their values separated by `|`
(`spotify|deezer`), an empty cell means "not given" (the field's default), booleans are what
Pydantic accepts (`true`/`false`, `yes`/`no`, `1`/`0`). The delimiter is `,` or `;` (Excel in
many countries writes `;`), taken from the header line. A BOM is accepted.

Nothing is created unless every row is valid: errors of all rows are collected and raised
together, so a creator fixes the file once.
"""

import csv
import io
from collections.abc import Iterator

from pydantic import ValidationError

from music_rights_agent.schemas.catalog import MAX_CATALOG_TRACKS, CatalogRowError
from music_rights_agent.schemas.track import Language, TrackInput

LIST_SEPARATOR = "|"
LIST_FIELDS = {"ai_parts", "human_parts", "target_platforms"}
FREE_TEXT_FIELDS = {"title", "artist", "notes", "ai_tool_other_name"}  # case is kept
MAX_ERRORS = 50  # reported at most; the rest would only repeat the same hint

COLUMNS = set(TrackInput.model_fields)
REQUIRED_COLUMNS = {name for name, field in TrackInput.model_fields.items() if field.is_required()}


class CatalogCsvError(Exception):
    """The file is rejected; `errors` say why (row 0 = the file as a whole)."""

    def __init__(self, detail: str, errors: list[CatalogRowError]) -> None:
        super().__init__(detail)
        self.detail = detail
        self.errors = errors[:MAX_ERRORS]


def _whole_file(message: str, field: str | None = None) -> CatalogRowError:
    return CatalogRowError(row=0, field=field, message=message)


def _reader(data: bytes) -> Iterator[list[str]]:
    """A csv reader over the decoded file (positional rows: a long row can be told from a
    short one, which a DictReader would hide)."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise CatalogCsvError(
            "The file is not valid UTF-8.", [_whole_file("Save the CSV as UTF-8.")]
        ) from None
    header = text.split("\n", 1)[0]
    delimiter = ";" if header.count(";") > header.count(",") else ","
    return csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, skipinitialspace=True)


def _check_header(names: list[str] | None) -> list[str]:
    if not names:
        raise CatalogCsvError("The CSV is empty.", [_whole_file("No header line.")])
    names = [name.strip().lower() for name in names]
    errors = [_whole_file("Unknown column.", name) for name in dict.fromkeys(names)
              if name not in COLUMNS]
    errors += [_whole_file("Column appears twice.", name) for name in dict.fromkeys(names)
               if names.count(name) > 1]
    errors += [_whole_file("Required column is missing.", name)
               for name in sorted(REQUIRED_COLUMNS - set(names))]
    if errors:
        raise CatalogCsvError("The header does not match the track fields.", errors)
    return names


def _cell_values(names: list[str], cells: list[str]) -> dict[str, object]:
    """The non-empty cells of a row as input for TrackInput."""
    values: dict[str, object] = {}
    for name, cell in zip(names, cells, strict=False):
        cell = cell.strip()
        if not cell:
            continue
        if name in LIST_FIELDS:
            values[name] = [
                item.strip().lower() for item in cell.split(LIST_SEPARATOR) if item.strip()
            ]
        else:
            values[name] = cell if name in FREE_TEXT_FIELDS else cell.lower()
    return values


def _validate(
    row: int, values: dict[str, object]
) -> tuple[TrackInput | None, list[CatalogRowError]]:
    try:
        return TrackInput.model_validate(values), []
    except ValidationError as exc:
        return None, [
            CatalogRowError(
                row=row, field=".".join(str(part) for part in e["loc"]) or None, message=e["msg"]
            )
            for e in exc.errors()
        ]


def parse_catalog_csv(data: bytes, language: Language = Language.EN) -> list[TrackInput]:
    """The tracks of the CSV in file order. Raises CatalogCsvError (nothing is partly accepted).

    `language` is the one of a row without its own `language` cell (the page the CSV came from)."""
    reader = _reader(data)
    try:
        names = _check_header(next(reader, None))
        tracks: list[TrackInput] = []
        errors: list[CatalogRowError] = []
        filled = 0
        for cells in reader:
            if not any(cell.strip() for cell in cells):
                continue  # blank line (trailing newline, empty spreadsheet row): not a row
            filled += 1
            number = filled  # rows are numbered as tracks: 1 = the first track below the header
            if filled > MAX_CATALOG_TRACKS:
                raise CatalogCsvError(
                    f"A catalog has at most {MAX_CATALOG_TRACKS} tracks.",
                    [_whole_file(f"More than {MAX_CATALOG_TRACKS} rows.")],
                )
            if len(cells) > len(names):
                errors.append(CatalogRowError(row=number, message="More cells than columns."))
                continue
            track, row_errors = _validate(
                number, {"language": language.value} | _cell_values(names, cells)
            )
            errors += row_errors
            if track is not None:
                tracks.append(track)
    except csv.Error as exc:
        raise CatalogCsvError("The file is not a readable CSV.", [_whole_file(str(exc))]) from exc
    if errors:
        raise CatalogCsvError("Some rows are invalid. Nothing was created.", errors)
    if not tracks:
        raise CatalogCsvError("The CSV has no rows.", [_whole_file("Add at least one track.")])
    return tracks
