"""Docs REST operations: append and replace-all only, by design."""

from .transport import GoogleSession

BASE = "https://docs.googleapis.com/v1/documents"


def append(sess: GoogleSession, document_id: str, text: str) -> str:
    sess.request(
        "POST",
        f"{BASE}/{document_id}:batchUpdate",
        json={"requests": [{"insertText": {"endOfSegmentLocation": {"segmentId": ""}, "text": text}}]},
    )
    return f"Appended {len(text)} characters to {document_id}"


def replace_all(sess: GoogleSession, document_id: str, find: str, replace: str) -> str:
    data = sess.request(
        "POST",
        f"{BASE}/{document_id}:batchUpdate",
        json={
            "requests": [
                {
                    "replaceAllText": {
                        "containsText": {"text": find, "matchCase": True},
                        "replaceText": replace,
                    }
                }
            ]
        },
    ).json()
    changed = data.get("replies", [{}])[0].get("replaceAllText", {}).get("occurrencesChanged", 0)
    return f"Replaced {changed} occurrence(s) in {document_id}"
