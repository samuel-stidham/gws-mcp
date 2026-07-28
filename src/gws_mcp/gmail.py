"""Gmail REST operations: search, raw-parse read, send, label modify."""

import base64
import html as html_lib
import re
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser

from .transport import AuthError, GoogleSession

BASE = "https://gmail.googleapis.com/gmail/v1/users/me"

_label_cache: dict[str, dict[str, str]] = {}


def search(sess: GoogleSession, query: str, max_results: int, page_token: str) -> tuple[list[dict], str]:
    params: dict = {"q": query, "maxResults": max_results}
    if page_token:
        params["pageToken"] = page_token
    data = sess.request("GET", f"{BASE}/messages", params=params).json()
    out = []
    for m in data.get("messages", []):
        d = sess.request(
            "GET",
            f"{BASE}/messages/{m['id']}",
            params={"format": "metadata", "metadataHeaders": ["From", "To", "Subject", "Date"]},
        ).json()
        h = {x["name"].lower(): x["value"] for x in d.get("payload", {}).get("headers", [])}
        out.append(
            {
                "id": d["id"],
                "thread_id": d.get("threadId", ""),
                "from": h.get("from", ""),
                "subject": h.get("subject", "(no subject)"),
                "date": h.get("date", ""),
                "snippet": d.get("snippet", ""),
            }
        )
    return out, data.get("nextPageToken", "")


def _strip_html(text: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    return re.sub(r"[ \t]*\n[ \t]*", "\n", re.sub(r"[ \t]+", " ", text)).strip()


def _part_text(part) -> str:
    try:
        return part.get_content()
    except (LookupError, UnicodeDecodeError, KeyError):
        # Charsets like unknown-8bit have no Python codec; decode by force.
        payload = part.get_payload(decode=True) or b""
        return payload.decode("utf-8", errors="replace")


def _body_text(msg: EmailMessage) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return "(no readable body)"
    content = _part_text(part)
    if part.get_content_type() == "text/html":
        return _strip_html(content)
    return content.strip()


def read_message(sess: GoogleSession, message_id: str) -> str:
    data = sess.request("GET", f"{BASE}/messages/{message_id}", params={"format": "raw"}).json()
    msg = BytesParser(policy=policy.default).parsebytes(
        base64.urlsafe_b64decode(data["raw"] + "===")
    )
    lines = [
        f"Message-Id: {data['id']}  Thread-Id: {data.get('threadId', '')}",
        f"From: {msg.get('From', '')}",
        f"To: {msg.get('To', '')}",
    ]
    if msg.get("Cc"):
        lines.append(f"Cc: {msg['Cc']}")
    lines.append(f"Date: {msg.get('Date', '')}")
    lines.append(f"Subject: {msg.get('Subject', '(no subject)')}")
    lines.append(f"Labels: {', '.join(data.get('labelIds', []))}")
    lines.append("")
    lines.append(_body_text(msg))
    return "\n".join(lines)


def read_thread(sess: GoogleSession, thread_id: str) -> str:
    data = sess.request("GET", f"{BASE}/threads/{thread_id}", params={"format": "minimal"}).json()
    ids = [m["id"] for m in data.get("messages", [])]
    parts = [f"Thread {thread_id}: {len(ids)} message(s)"]
    for mid in ids:
        parts.append("=" * 40)
        try:
            parts.append(read_message(sess, mid))
        except AuthError:
            raise
        except Exception as e:  # noqa: BLE001 - one bad message must not kill the thread
            parts.append(f"message {mid}: FAILED {e}")
    return "\n".join(parts)


def send(
    sess: GoogleSession,
    to: str,
    subject: str,
    body: str,
    cc: str,
    bcc: str,
    thread_id: str,
    draft: bool,
) -> str:
    msg = EmailMessage()
    msg["To"] = to
    msg["Subject"] = subject
    if cc:
        msg["Cc"] = cc
    if bcc:
        msg["Bcc"] = bcc
    if thread_id:
        t = sess.request(
            "GET",
            f"{BASE}/threads/{thread_id}",
            params={"format": "metadata", "metadataHeaders": ["Message-ID"]},
        ).json()
        messages = t.get("messages", [])
        if messages:
            h = {x["name"].lower(): x["value"] for x in messages[-1]["payload"]["headers"]}
            rfc_id = h.get("message-id", "")
            if rfc_id:
                msg["In-Reply-To"] = rfc_id
                msg["References"] = rfc_id
    msg.set_content(body)
    payload: dict = {"raw": base64.urlsafe_b64encode(msg.as_bytes()).decode()}
    if thread_id:
        payload["threadId"] = thread_id
    if draft:
        r = sess.request("POST", f"{BASE}/drafts", json={"message": payload}).json()
        return f"Draft created, id {r['id']}"
    r = sess.request("POST", f"{BASE}/messages/send", json=payload).json()
    return f"Sent, message id {r['id']}, thread {r.get('threadId', '')}"


def _labels(sess: GoogleSession, force: bool = False) -> dict[str, str]:
    if force or sess.alias not in _label_cache:
        data = sess.request("GET", f"{BASE}/labels").json()
        _label_cache[sess.alias] = {l["name"]: l["id"] for l in data.get("labels", [])}
    return _label_cache[sess.alias]


def _resolve_labels(sess: GoogleSession, names: list[str]) -> list[str]:
    if not names:
        return []
    labels = _labels(sess)
    if any(n not in labels for n in names):
        labels = _labels(sess, force=True)
    missing = [n for n in names if n not in labels]
    if missing:
        known = ", ".join(sorted(labels))
        raise RuntimeError(
            f"Unknown label(s) {missing} on '{sess.alias}'. Labels there: {known}"
        )
    return [labels[n] for n in names]


def modify(
    sess: GoogleSession,
    message_ids: list[str],
    thread_ids: list[str],
    add_labels: list[str],
    remove_labels: list[str],
) -> list[str]:
    trash = "TRASH" in add_labels
    untrash = "TRASH" in remove_labels
    add_ids = _resolve_labels(sess, [n for n in add_labels if n != "TRASH"])
    remove_ids = _resolve_labels(sess, [n for n in remove_labels if n != "TRASH"])

    targets = [("messages", i) for i in message_ids] + [("threads", i) for i in thread_ids]
    results = []
    for kind, target_id in targets:
        try:
            if add_ids or remove_ids:
                body: dict = {}
                if add_ids:
                    body["addLabelIds"] = add_ids
                if remove_ids:
                    body["removeLabelIds"] = remove_ids
                sess.request("POST", f"{BASE}/{kind}/{target_id}/modify", json=body)
            if trash:
                sess.request("POST", f"{BASE}/{kind}/{target_id}/trash")
            if untrash:
                sess.request("POST", f"{BASE}/{kind}/{target_id}/untrash")
            results.append(f"{kind[:-1]} {target_id}: ok")
        except AuthError:
            raise
        except Exception as e:  # noqa: BLE001 - per-item report, batch continues
            results.append(f"{kind[:-1]} {target_id}: FAILED {e}")
    return results
