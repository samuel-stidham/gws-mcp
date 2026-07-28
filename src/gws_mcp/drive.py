"""Drive REST operations. Every call passes supportsAllDrives."""

import json
import secrets

from .transport import AuthError, GoogleSession

BASE = "https://www.googleapis.com/drive/v3"
UPLOAD_BASE = "https://www.googleapis.com/upload/drive/v3"

FOLDER_MIME = "application/vnd.google-apps.folder"
DOC_MIME = "application/vnd.google-apps.document"
SHEET_MIME = "application/vnd.google-apps.spreadsheet"

MAX_CHARS = 100_000
MAX_DOWNLOAD_BYTES = 10_000_000


def search(sess: GoogleSession, query: str, mime_type: str, page_token: str, page_size: int = 20) -> str:
    q = query
    if mime_type:
        mt = mime_type.replace("\\", "\\\\").replace("'", "\\'")
        q = f"({query}) and mimeType = '{mt}'" if query else f"mimeType = '{mt}'"
    params: dict = {
        "pageSize": page_size,
        "fields": "nextPageToken,files(id,name,mimeType,parents,webViewLink,modifiedTime)",
        "supportsAllDrives": "true",
        "includeItemsFromAllDrives": "true",
    }
    if q:
        params["q"] = q
    if page_token:
        params["pageToken"] = page_token
    data = sess.request("GET", f"{BASE}/files", params=params).json()
    files = data.get("files", [])
    if not files:
        return "No files matched."
    lines = []
    for f in files:
        parents = ",".join(f.get("parents", [])) or "-"
        lines.append(
            f"{f['id']}  {f['name']}  [{f['mimeType']}]  parents:{parents}  {f.get('webViewLink', '')}"
        )
    if data.get("nextPageToken"):
        lines.append(f"next_page_token: {data['nextPageToken']}")
    return "\n".join(lines)


def _truncate(text: str) -> str:
    if len(text) <= MAX_CHARS:
        return text
    return text[:MAX_CHARS] + f"\n\n[truncated at {MAX_CHARS} characters]"


def get(sess: GoogleSession, file_id: str) -> str:
    meta = sess.request(
        "GET",
        f"{BASE}/files/{file_id}",
        params={"fields": "id,name,mimeType,size", "supportsAllDrives": "true"},
    ).json()
    mime = meta["mimeType"]
    header = f"{meta['name']} [{mime}]\n\n"
    if mime == DOC_MIME:
        resp = sess.request(
            "GET", f"{BASE}/files/{file_id}/export", params={"mimeType": "text/markdown"}
        )
        return header + _truncate(resp.text)
    if mime == SHEET_MIME:
        resp = sess.request(
            "GET", f"{BASE}/files/{file_id}/export", params={"mimeType": "text/csv"}
        )
        return header + _truncate(resp.text) + "\n\n[CSV export covers the first tab only; use sheets_read for others]"
    if mime.startswith("application/vnd.google-apps."):
        return header + "Unsupported Google-native type. Only Docs and Sheets export is implemented."
    size = int(meta.get("size", 0))
    if size > MAX_DOWNLOAD_BYTES:
        return header + f"File is {size} bytes, over the {MAX_DOWNLOAD_BYTES}-byte cap. Not fetched."
    resp = sess.request(
        "GET", f"{BASE}/files/{file_id}", params={"alt": "media", "supportsAllDrives": "true"}
    )
    try:
        return header + _truncate(resp.content.decode("utf-8"))
    except UnicodeDecodeError:
        return header + f"Binary file, {len(resp.content)} bytes. Content not returned."


def update(
    sess: GoogleSession,
    file_ids: list[str],
    name: str,
    parent_id: str,
    trashed: bool | None,
) -> list[str]:
    results = []
    for fid in file_ids:
        try:
            params: dict = {"supportsAllDrives": "true"}
            body: dict = {}
            if name:
                body["name"] = name
            if trashed is not None:
                body["trashed"] = trashed
            if parent_id:
                meta = sess.request(
                    "GET",
                    f"{BASE}/files/{fid}",
                    params={"fields": "parents", "supportsAllDrives": "true"},
                ).json()
                current = meta.get("parents", [])
                # Never remove the target parent: add+remove of the same id
                # could leave the file with no parent at all.
                if parent_id not in current:
                    params["addParents"] = parent_id
                stale = [p for p in current if p != parent_id]
                if stale:
                    params["removeParents"] = ",".join(stale)
            if not body and "addParents" not in params and "removeParents" not in params:
                results.append(f"{fid}: ok (already in place)")
                continue
            sess.request("PATCH", f"{BASE}/files/{fid}", params=params, json=body)
            results.append(f"{fid}: ok")
        except AuthError:
            raise
        except Exception as e:  # noqa: BLE001 - per-item report, batch continues
            results.append(f"{fid}: FAILED {e}")
    return results


def create_folder(sess: GoogleSession, name: str, parent_id: str) -> str:
    body: dict = {"name": name, "mimeType": FOLDER_MIME}
    if parent_id:
        body["parents"] = [parent_id]
    data = sess.request(
        "POST",
        f"{BASE}/files",
        params={"supportsAllDrives": "true", "fields": "id,name,webViewLink"},
        json=body,
    ).json()
    return f"Created folder '{data['name']}', id {data['id']}, {data.get('webViewLink', '')}"


def create_doc_from_markdown(sess: GoogleSession, title: str, markdown: str, parent_id: str) -> str:
    meta: dict = {"name": title, "mimeType": DOC_MIME}
    if parent_id:
        meta["parents"] = [parent_id]
    boundary = f"gws_mcp_{secrets.token_hex(16)}"
    while boundary in markdown or boundary in title:
        boundary = f"gws_mcp_{secrets.token_hex(16)}"
    body = (
        f"--{boundary}\r\n"
        "Content-Type: application/json; charset=UTF-8\r\n\r\n"
        f"{json.dumps(meta)}\r\n"
        f"--{boundary}\r\n"
        "Content-Type: text/markdown; charset=UTF-8\r\n\r\n"
        f"{markdown}\r\n"
        f"--{boundary}--"
    ).encode("utf-8")
    data = sess.request(
        "POST",
        f"{UPLOAD_BASE}/files",
        params={"uploadType": "multipart", "supportsAllDrives": "true", "fields": "id,name,webViewLink"},
        content=body,
        headers={"Content-Type": f"multipart/related; boundary={boundary}"},
    ).json()
    return f"Created doc '{data['name']}', id {data['id']}, {data.get('webViewLink', '')}"
