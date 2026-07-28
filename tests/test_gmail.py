"""Gmail body decoding and label-name resolution."""

import base64
from email.message import EmailMessage

import pytest

from gws_mcp import server


def _raw_multipart_message() -> str:
    msg = EmailMessage()
    msg["From"] = "sender@example.com"
    msg["To"] = "dqfan2012@gmail.com"
    msg["Subject"] = "Receipt for café order"
    msg["Date"] = "Mon, 27 Jul 2026 10:00:00 -0500"
    msg.set_content("Total: 12,50 € — merci beaucoup.\nSee you soon.", cte="quoted-printable")
    msg.add_alternative(
        "<html><body><b>Total: 12,50 &euro;</b> merci beaucoup.</body></html>",
        subtype="html",
    )
    return base64.urlsafe_b64encode(msg.as_bytes()).decode()


class TestBodyDecoding:
    def test_quoted_printable_multipart_yields_the_plain_part(self, respx_mock):
        respx_mock.get(
            host="gmail.googleapis.com", path="/gmail/v1/users/me/messages/m1"
        ).respond(
            json={"id": "m1", "threadId": "t1", "labelIds": ["INBOX"], "raw": _raw_multipart_message()}
        )

        result = server.gmail_read("personal", message_id="m1")

        assert "Total: 12,50 € — merci beaucoup." in result
        assert "<html>" not in result
        assert "Subject: Receipt for café order" in result

    def test_html_only_mail_is_stripped_to_text(self, respx_mock):
        msg = EmailMessage()
        msg["From"] = "a@b.c"
        msg["Subject"] = "x"
        msg.set_content(
            "<html><style>p{color:red}</style><p>Hello&nbsp;<b>world</b></p></html>",
            subtype="html",
            cte="base64",
        )
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        respx_mock.get(
            host="gmail.googleapis.com", path="/gmail/v1/users/me/messages/m2"
        ).respond(json={"id": "m2", "raw": raw})

        result = server.gmail_read("personal", message_id="m2")

        assert "Hello" in result and "world" in result
        assert "<p>" not in result and "color:red" not in result


class TestLabelResolution:
    def test_an_unknown_label_fails_listing_the_real_labels(self, respx_mock):
        labels = respx_mock.get(
            host="gmail.googleapis.com", path="/gmail/v1/users/me/labels"
        ).respond(
            json={
                "labels": [
                    {"id": "INBOX", "name": "INBOX"},
                    {"id": "Label_8", "name": "Work/Receipts"},
                ]
            }
        )

        with pytest.raises(RuntimeError, match=r"Unknown label.*Nope.*Work/Receipts"):
            server.gmail_modify("personal", message_ids=["m1"], add_labels=["Nope"])
        assert labels.call_count == 2  # cache miss forces one refetch before failing

    def test_thread_modify_resolves_names_and_hits_the_thread_endpoint(self, respx_mock):
        respx_mock.get(host="gmail.googleapis.com", path="/gmail/v1/users/me/labels").respond(
            json={"labels": [{"id": "Label_8", "name": "Work/Receipts"}, {"id": "INBOX", "name": "INBOX"}]}
        )
        modify = respx_mock.post(
            host="gmail.googleapis.com", path="/gmail/v1/users/me/threads/t9/modify"
        ).respond(json={"id": "t9"})

        result = server.gmail_modify(
            "personal", thread_ids=["t9"], add_labels=["Work/Receipts"], remove_labels=["INBOX"]
        )

        assert "thread t9: ok" in result
        import json

        body = json.loads(modify.calls[0].request.content)
        assert body == {"addLabelIds": ["Label_8"], "removeLabelIds": ["INBOX"]}

    def test_trash_routes_to_the_trash_endpoint(self, respx_mock):
        trash = respx_mock.post(
            host="gmail.googleapis.com", path="/gmail/v1/users/me/threads/t3/trash"
        ).respond(json={"id": "t3"})

        result = server.gmail_modify("personal", thread_ids=["t3"], add_labels=["TRASH"])

        assert "thread t3: ok" in result
        assert trash.call_count == 1
