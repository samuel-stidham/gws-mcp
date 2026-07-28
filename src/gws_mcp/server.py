"""gws-mcp stdio server. Thirteen tools, two accounts, stderr-only logging."""

import logging
import sys
from typing import Literal

from mcp.server.fastmcp import FastMCP

from . import docs as docs_api
from . import drive as drive_api
from . import gcal as gcal_api
from . import gmail as gmail_api
from . import sheets as sheets_api
from .transport import GoogleSession

logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(name)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # request lines carry query strings

mcp = FastMCP("gws-mcp")

Account = Literal["personal", "professional"]

_sessions: dict[str, GoogleSession] = {}


def _session(account: str) -> GoogleSession:
    if account not in _sessions:
        _sessions[account] = GoogleSession(account)
    return _sessions[account]


@mcp.tool()
def gmail_search(account: Account, query: str, max_results: int = 10, page_token: str = "") -> str:
    """Search Gmail with Gmail query syntax; returns message metadata."""
    max_results = max(1, min(max_results, 50))
    messages, next_token = gmail_api.search(_session(account), query, max_results, page_token)
    if not messages:
        return "No messages matched."
    lines = [
        f"{m['id']} thread:{m['thread_id']} | {m['date']} | {m['from']} | {m['subject']} | {m['snippet']}"
        for m in messages
    ]
    if next_token:
        lines.append(f"next_page_token: {next_token}")
    return "\n".join(lines)


@mcp.tool()
def gmail_read(account: Account, message_id: str = "", thread_id: str = "") -> str:
    """Read the decoded body of one message or a whole thread; pass exactly one id."""
    if bool(message_id) == bool(thread_id):
        return "Pass exactly one of message_id or thread_id."
    sess = _session(account)
    if message_id:
        return gmail_api.read_message(sess, message_id)
    return gmail_api.read_thread(sess, thread_id)


@mcp.tool()
def gmail_send(
    account: Account,
    to: str,
    subject: str,
    body: str,
    cc: str = "",
    bcc: str = "",
    thread_id: str = "",
    draft: bool = False,
) -> str:
    """Send an email, or save a draft; thread_id makes it a reply."""
    return gmail_api.send(_session(account), to, subject, body, cc, bcc, thread_id, draft)


@mcp.tool()
def gmail_modify(
    account: Account,
    message_ids: list[str] | None = None,
    thread_ids: list[str] | None = None,
    add_labels: list[str] | None = None,
    remove_labels: list[str] | None = None,
) -> str:
    """Add or remove labels by name on messages or threads; covers archive, read state, star, trash."""
    if not message_ids and not thread_ids:
        return "Pass message_ids or thread_ids."
    if not add_labels and not remove_labels:
        return "Pass add_labels or remove_labels."
    results = gmail_api.modify(
        _session(account), message_ids or [], thread_ids or [], add_labels or [], remove_labels or []
    )
    return "\n".join(results)


@mcp.tool()
def drive_search(account: Account, query: str = "", mime_type: str = "", page_token: str = "") -> str:
    """Search Drive with Drive query syntax, optional MIME filter."""
    return drive_api.search(_session(account), query, mime_type, page_token)


@mcp.tool()
def drive_get(account: Account, file_id: str) -> str:
    """Fetch a file: Docs export as Markdown, Sheets as CSV, text files raw."""
    return drive_api.get(_session(account), file_id)


@mcp.tool()
def drive_update(
    account: Account,
    file_ids: list[str],
    name: str = "",
    parent_id: str = "",
    trashed: bool | None = None,
) -> str:
    """Move (parent_id), rename (name), or trash (trashed) files and folders; reports per file."""
    if not name and not parent_id and trashed is None:
        return "Pass name, parent_id, or trashed."
    return "\n".join(drive_api.update(_session(account), file_ids, name, parent_id, trashed))


@mcp.tool()
def drive_folder_create(account: Account, name: str, parent_id: str = "") -> str:
    """Create a folder, optionally under a parent."""
    return drive_api.create_folder(_session(account), name, parent_id)


@mcp.tool()
def docs_create(account: Account, title: str, markdown: str, parent_id: str = "") -> str:
    """Create a Google Doc from Markdown, optionally in a folder."""
    return drive_api.create_doc_from_markdown(_session(account), title, markdown, parent_id)


@mcp.tool()
def docs_update(
    account: Account,
    document_id: str,
    append_text: str = "",
    find: str = "",
    replace: str = "",
) -> str:
    """Append text to a Doc, or replace every occurrence of find with replace."""
    if append_text and not find:
        return docs_api.append(_session(account), document_id, append_text)
    if find and not append_text:
        return docs_api.replace_all(_session(account), document_id, find, replace)
    return "Pass append_text alone, or find (with replace) alone."


@mcp.tool()
def sheets_read(account: Account, spreadsheet_id: str, a1_range: str) -> str:
    """Read values from an A1 range."""
    return sheets_api.read(_session(account), spreadsheet_id, a1_range)


@mcp.tool()
def sheets_write(
    account: Account,
    spreadsheet_id: str,
    a1_range: str,
    values: list[list[str]],
    append: bool = False,
) -> str:
    """Write values to an A1 range, or append them as new rows."""
    return sheets_api.write(_session(account), spreadsheet_id, a1_range, values, append)


@mcp.tool()
def calendar_event_create(
    account: Account,
    summary: str,
    start: str,
    end: str = "",
    description: str = "",
    recurrence: str = "",
    reminder_minutes: int = -1,
    calendar_id: str = "primary",
) -> str:
    """Create an event: YYYY-MM-DD start is all-day, RFC3339-with-offset start is timed; recurrence takes an RRULE like FREQ=WEEKLY;INTERVAL=2; reminder_minutes >= 0 sets a popup."""
    return gcal_api.create_event(
        _session(account), calendar_id, summary, start, end, description, recurrence, reminder_minutes
    )


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
