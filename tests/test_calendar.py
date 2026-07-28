"""Calendar event creation: boundary parsing, recurrence, reminders."""

import json

from gws_mcp import server


class TestCalendarEventCreate:
    def test_all_day_event_gets_exclusive_end_rrule_prefix_and_reminder(self, respx_mock):
        create = respx_mock.post(
            host="www.googleapis.com", path="/calendar/v3/calendars/primary/events"
        ).respond(json={"id": "evt1", "htmlLink": "https://calendar.google.com/event?eid=evt1"})

        result = server.calendar_event_create(
            "personal",
            "Payday Alert",
            "2026-08-07",
            recurrence="FREQ=WEEKLY;INTERVAL=2;BYDAY=FR",
            reminder_minutes=540,
        )

        body = json.loads(create.calls[0].request.content)
        assert body["start"] == {"date": "2026-08-07"}
        assert body["end"] == {"date": "2026-08-08"}
        assert body["recurrence"] == ["RRULE:FREQ=WEEKLY;INTERVAL=2;BYDAY=FR"]
        assert body["reminders"] == {
            "useDefault": False,
            "overrides": [{"method": "popup", "minutes": 540}],
        }
        assert "recurring all-day event evt1" in result

    def test_timed_event_defaults_to_one_hour_and_calendar_reminders(self, respx_mock):
        create = respx_mock.post(
            host="www.googleapis.com", path="/calendar/v3/calendars/primary/events"
        ).respond(json={"id": "evt2", "htmlLink": "link"})

        server.calendar_event_create("personal", "Standup", "2026-08-07T09:00:00-05:00")

        body = json.loads(create.calls[0].request.content)
        assert body["start"] == {"dateTime": "2026-08-07T09:00:00-05:00"}
        assert body["end"] == {"dateTime": "2026-08-07T10:00:00-05:00"}
        assert "reminders" not in body
        assert "recurrence" not in body

    def test_naive_datetime_is_rejected_before_any_request(self, respx_mock):
        result = server.calendar_event_create("personal", "Standup", "2026-08-07T09:00:00")

        assert "offset" in result
        assert not respx_mock.calls

    def test_mixed_date_and_datetime_boundaries_are_rejected(self, respx_mock):
        result = server.calendar_event_create(
            "personal", "Trip", "2026-08-07", end="2026-08-07T17:00:00Z"
        )

        assert "both" in result
        assert not respx_mock.calls
