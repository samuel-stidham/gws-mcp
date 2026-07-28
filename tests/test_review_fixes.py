"""Regressions for the independent-review findings."""

import base64
import os
import re
import stat

import httpx
import pytest

from gws_mcp import config, db, server, transport

TOKEN = {"method": "POST", "host": "oauth2.googleapis.com", "path": "/token"}


class TestCharsetFallback:
    def test_an_unregistered_charset_decodes_by_force_instead_of_crashing(self, respx_mock):
        raw_mail = (
            b"From: a@b.c\r\n"
            b"Subject: bounced\r\n"
            b"Content-Type: text/plain; charset=unknown-8bit\r\n"
            b"Content-Transfer-Encoding: 8bit\r\n\r\n"
            b"Delivery failed for caf\xe9 order\r\n"
        )
        respx_mock.get(
            host="gmail.googleapis.com", path="/gmail/v1/users/me/messages/m1"
        ).respond(json={"id": "m1", "raw": base64.urlsafe_b64encode(raw_mail).decode()})

        result = server.gmail_read("personal", message_id="m1")

        assert "Delivery failed for caf" in result

    def test_one_bad_message_does_not_kill_a_thread_read(self, respx_mock):
        good = (
            b"From: a@b.c\r\nSubject: ok\r\nContent-Type: text/plain\r\n\r\nreadable body\r\n"
        )
        respx_mock.get(
            host="gmail.googleapis.com", path="/gmail/v1/users/me/threads/t1"
        ).respond(json={"messages": [{"id": "m1"}, {"id": "m2"}]})
        respx_mock.get(
            host="gmail.googleapis.com", path="/gmail/v1/users/me/messages/m1"
        ).respond(json={"id": "m1", "raw": base64.urlsafe_b64encode(good).decode()})
        respx_mock.get(
            host="gmail.googleapis.com", path="/gmail/v1/users/me/messages/m2"
        ).respond(500, json={"error": {"message": "backend"}})

        result = server.gmail_read("personal", thread_id="t1")

        assert "readable body" in result
        assert "message m2: FAILED" in result


class TestAuthErrorStopsBatches:
    def test_a_revoked_grant_fails_the_batch_with_one_token_post(self, respx_mock):
        respx_mock.get(host="www.googleapis.com", path__regex=r"/drive/v3/files/.*").respond(401)
        token = respx_mock.route(**TOKEN).respond(400, json={"error": "invalid_grant"})

        with pytest.raises(transport.AuthError, match="invalid_grant"):
            server.drive_update("personal", ["f1", "f2", "f3"], parent_id="P")
        assert token.call_count == 1


class TestSameParentMove:
    def test_moving_into_the_current_sole_parent_is_a_no_op(self, respx_mock):
        respx_mock.get(host="www.googleapis.com", path="/drive/v3/files/fileA").respond(
            json={"parents": ["P1"]}
        )
        patch = respx_mock.patch(host="www.googleapis.com", path="/drive/v3/files/fileA").respond(
            json={"id": "fileA"}
        )

        result = server.drive_update("personal", ["fileA"], parent_id="P1")

        assert "fileA: ok (already in place)" in result
        assert patch.call_count == 0

    def test_the_target_parent_is_never_in_remove_parents(self, respx_mock):
        respx_mock.get(host="www.googleapis.com", path="/drive/v3/files/fileA").respond(
            json={"parents": ["P1", "old"]}
        )
        patch = respx_mock.patch(host="www.googleapis.com", path="/drive/v3/files/fileA").respond(
            json={"id": "fileA"}
        )

        server.drive_update("personal", ["fileA"], parent_id="P1")

        params = patch.calls[0].request.url.params
        assert params["removeParents"] == "old"
        assert "addParents" not in params


class TestMultipartBoundary:
    def test_the_boundary_is_random_and_absent_from_the_content(self, respx_mock):
        upload = respx_mock.post(host="www.googleapis.com", path="/upload/drive/v3/files").respond(
            json={"id": "d1", "name": "notes"}
        )
        markdown = "Notes on MIME uploads:\n--gws_mcp_multipart_boundary\n"

        server.docs_create("personal", "notes", markdown)

        request = upload.calls[0].request
        boundary = re.search(r"boundary=(\S+)", request.headers["Content-Type"]).group(1)
        assert boundary not in markdown
        assert request.content.count(f"--{boundary}".encode()) == 3


class TestTokenStorePermissions:
    def test_the_db_file_is_0600_and_the_directory_0700(self):
        path = config.db_path()
        db.get_account("personal")

        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
        assert stat.S_IMODE(os.stat(path.parent).st_mode) == 0o700


class TestSearchClamp:
    def test_max_results_is_capped_at_fifty(self, respx_mock):
        listing = respx_mock.get(
            host="gmail.googleapis.com", path="/gmail/v1/users/me/messages"
        ).respond(json={"messages": []})

        server.gmail_search("personal", "is:unread", max_results=500)

        assert listing.calls[0].request.url.params["maxResults"] == "50"


class TestSelfHealingRefresh:
    def test_a_reauthed_grant_is_picked_up_without_a_restart(self, respx_mock):
        api = respx_mock.get(host="gmail.googleapis.com", path="/gmail/v1/users/me/messages")
        api.side_effect = [httpx.Response(401), httpx.Response(200, json={"messages": []})]
        token = respx_mock.route(**TOKEN)
        token.side_effect = [
            httpx.Response(400, json={"error": "invalid_grant"}),
            httpx.Response(200, json={"access_token": "tok-new", "expires_in": 3600}),
        ]

        session = server._session("personal")
        db.save_account(
            "personal", "dqfan2012@gmail.com", "tok-x", "rtok-fresh", None, "[]", "cid", "csec"
        )
        result = server.gmail_search("personal", "anything")

        assert result == "No messages matched."
        assert session.rec["refresh_token"] == "rtok-fresh"
        assert token.call_count == 2
