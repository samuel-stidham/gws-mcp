"""Drive batch semantics and Sheets append behavior."""

import json

from gws_mcp import server


class TestSheetsAppend:
    def test_append_uses_the_append_endpoint_and_insert_rows(self, respx_mock):
        append = respx_mock.post(
            host="sheets.googleapis.com",
            path="/v4/spreadsheets/sid1/values/Sheet1!A1:B2:append",
        ).respond(json={"updates": {"updatedRows": 2, "updatedRange": "Sheet1!A3:B4"}})

        result = server.sheets_write(
            "personal", "sid1", "Sheet1!A1:B2", [["a", "b"], ["c", "d"]], append=True
        )

        request = append.calls[0].request
        assert request.url.params["insertDataOption"] == "INSERT_ROWS"
        assert request.url.params["valueInputOption"] == "USER_ENTERED"
        assert json.loads(request.content) == {"values": [["a", "b"], ["c", "d"]]}
        assert "Appended 2 row(s) at Sheet1!A3:B4" in result

    def test_plain_write_uses_put_on_the_range(self, respx_mock):
        update = respx_mock.put(
            host="sheets.googleapis.com",
            path="/v4/spreadsheets/sid1/values/Sheet1!A1",
        ).respond(json={"updatedCells": 1, "updatedRange": "Sheet1!A1"})

        result = server.sheets_write("personal", "sid1", "Sheet1!A1", [["x"]], append=False)

        assert update.call_count == 1
        assert "Updated 1 cell(s)" in result


class TestDriveBatchUpdate:
    def test_a_failing_file_reports_per_file_and_the_rest_proceed(self, respx_mock):
        respx_mock.get(
            host="www.googleapis.com", path="/drive/v3/files/fileA"
        ).respond(json={"parents": ["oldParent"]})
        patch_a = respx_mock.patch(
            host="www.googleapis.com", path="/drive/v3/files/fileA"
        ).respond(json={"id": "fileA"})
        respx_mock.get(host="www.googleapis.com", path="/drive/v3/files/fileB").respond(
            404, json={"error": {"message": "File not found"}}
        )

        result = server.drive_update("personal", ["fileA", "fileB"], parent_id="newParent")

        assert "fileA: ok" in result
        assert "fileB: FAILED" in result and "404" in result
        params = patch_a.calls[0].request.url.params
        assert params["addParents"] == "newParent"
        assert params["removeParents"] == "oldParent"
        assert params["supportsAllDrives"] == "true"

    def test_search_passes_shared_drive_flags(self, respx_mock):
        listing = respx_mock.get(host="www.googleapis.com", path="/drive/v3/files").respond(
            json={"files": []}
        )

        server.drive_search("personal", query="name contains 'x'")

        params = listing.calls[0].request.url.params
        assert params["supportsAllDrives"] == "true"
        assert params["includeItemsFromAllDrives"] == "true"
