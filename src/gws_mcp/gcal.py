"""Calendar REST operation: event creation with optional recurrence."""

import datetime
import re
from urllib.parse import quote

from .transport import GoogleSession

BASE = "https://www.googleapis.com/calendar/v3/calendars"

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_OFFSET = re.compile(r"(Z|[+-]\d{2}:\d{2})$")

_BOUNDARY_HINT = "must be YYYY-MM-DD, or RFC3339 with an offset like 2026-08-07T09:00:00-05:00."


def _parse_boundary(value: str) -> dict[str, str] | None:
    """A YYYY-MM-DD date, or an RFC3339 datetime carrying an offset."""
    if _DATE.match(value):
        return {"date": value}
    if "T" in value and _OFFSET.search(value):
        return {"dateTime": value}
    return None


def _default_end(start: dict[str, str]) -> dict[str, str]:
    if "date" in start:
        day = datetime.date.fromisoformat(start["date"]) + datetime.timedelta(days=1)
        return {"date": day.isoformat()}
    moment = datetime.datetime.fromisoformat(start["dateTime"].replace("Z", "+00:00"))
    return {"dateTime": (moment + datetime.timedelta(hours=1)).isoformat()}


def create_event(
    sess: GoogleSession,
    calendar_id: str,
    summary: str,
    start: str,
    end: str,
    description: str,
    recurrence: str,
    reminder_minutes: int,
) -> str:
    start_b = _parse_boundary(start)
    if start_b is None:
        return f"start {_BOUNDARY_HINT}"
    if end:
        end_b = _parse_boundary(end)
        if end_b is None:
            return f"end {_BOUNDARY_HINT}"
        if ("date" in start_b) != ("date" in end_b):
            return "start and end must both be dates, or both be datetimes."
    else:
        end_b = _default_end(start_b)

    body: dict = {"summary": summary, "start": start_b, "end": end_b}
    if description:
        body["description"] = description
    if recurrence:
        prefixed = recurrence.upper().startswith(("RRULE:", "RDATE", "EXDATE"))
        body["recurrence"] = [recurrence if prefixed else f"RRULE:{recurrence}"]
    if reminder_minutes >= 0:
        body["reminders"] = {
            "useDefault": False,
            "overrides": [{"method": "popup", "minutes": reminder_minutes}],
        }

    data = sess.request(
        "POST", f"{BASE}/{quote(calendar_id, safe='')}/events", json=body
    ).json()
    kind = "all-day" if "date" in start_b else "timed"
    recur = " recurring" if recurrence else ""
    return f"Created{recur} {kind} event {data.get('id', '?')}: {data.get('htmlLink', '')}"
