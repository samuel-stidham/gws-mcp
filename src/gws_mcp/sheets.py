"""Sheets REST operations: A1-range read, write, append."""

from urllib.parse import quote

from .transport import GoogleSession

BASE = "https://sheets.googleapis.com/v4/spreadsheets"


def read(sess: GoogleSession, spreadsheet_id: str, a1_range: str) -> str:
    data = sess.request(
        "GET", f"{BASE}/{spreadsheet_id}/values/{quote(a1_range, safe='')}"
    ).json()
    values = data.get("values", [])
    if not values:
        return f"No values in {data.get('range', a1_range)}"
    rows = ["\t".join(str(c) for c in row) for row in values]
    return f"{data.get('range', a1_range)}\n" + "\n".join(rows)


def write(
    sess: GoogleSession,
    spreadsheet_id: str,
    a1_range: str,
    values: list[list[str]],
    append: bool,
) -> str:
    encoded = quote(a1_range, safe="")
    if append:
        data = sess.request(
            "POST",
            f"{BASE}/{spreadsheet_id}/values/{encoded}:append",
            params={"valueInputOption": "USER_ENTERED", "insertDataOption": "INSERT_ROWS"},
            json={"values": values},
        ).json()
        updates = data.get("updates", {})
        return (
            f"Appended {updates.get('updatedRows', 0)} row(s) at {updates.get('updatedRange', a1_range)}"
        )
    data = sess.request(
        "PUT",
        f"{BASE}/{spreadsheet_id}/values/{encoded}",
        params={"valueInputOption": "USER_ENTERED"},
        json={"values": values},
    ).json()
    return f"Updated {data.get('updatedCells', 0)} cell(s) in {data.get('updatedRange', a1_range)}"
