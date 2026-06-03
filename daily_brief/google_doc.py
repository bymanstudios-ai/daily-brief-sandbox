"""
Creates a formatted Google Doc from the brief text and returns its public URL.

Requirements:
  - A Google service account JSON file with Docs + Drive API enabled.
  - Set GOOGLE_CREDENTIALS_FILE env var to the path of that JSON.
  - Optionally set GOOGLE_DRIVE_FOLDER_ID to organise docs in a specific folder.
"""

import logging
import os
import re

from google.oauth2 import service_account
from googleapiclient.discovery import build

logger = logging.getLogger(__name__)

_SCOPES = [
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/drive",
]


def _build_services():
    creds_file = os.environ.get("GOOGLE_CREDENTIALS_FILE", "google_credentials.json")
    creds = service_account.Credentials.from_service_account_file(creds_file, scopes=_SCOPES)
    docs  = build("docs",  "v1", credentials=creds)
    drive = build("drive", "v3", credentials=creds)
    return docs, drive


def _strip_bold(text: str) -> tuple[str, list[tuple[int, int]]]:
    """Strip **markers** and return (clean_text, bold_char_ranges)."""
    parts = []
    bold_ranges = []
    pos = 0
    clean_len = 0
    for m in re.finditer(r'\*\*(.*?)\*\*', text):
        before = text[pos:m.start()]
        parts.append(before)
        clean_len += len(before)
        bold_text = m.group(1)
        bold_ranges.append((clean_len, clean_len + len(bold_text)))
        parts.append(bold_text)
        clean_len += len(bold_text)
        pos = m.end()
    parts.append(text[pos:])
    return ''.join(parts), bold_ranges


def _parse_document(text: str) -> list[dict]:
    """
    Parse markdown text into document segments.
    Each segment: {level: str, text: str, bold_ranges: list[tuple[int,int]]}
    level is one of: 'H1', 'H2', 'H3', 'BODY'

    Heading markers (# / ## / ###) are stripped from the returned text so they
    do not appear literally in the Google Doc — paragraph styles handle the
    visual distinction instead.
    """
    segments = []
    for line in text.splitlines():
        if line.startswith("### "):
            segments.append({"level": "H3", "text": line[4:], "bold_ranges": []})
        elif line.startswith("## "):
            segments.append({"level": "H2", "text": line[3:], "bold_ranges": []})
        elif line.startswith("# "):
            segments.append({"level": "H1", "text": line[2:], "bold_ranges": []})
        else:
            clean, bold_ranges = _strip_bold(line)
            segments.append({"level": "BODY", "text": clean, "bold_ranges": bold_ranges})
    return segments


def create_google_doc(title: str, content: str) -> tuple[str, str]:
    """
    Create a Google Doc, populate it with formatted content, share publicly,
    and return (url, doc_id).
    """
    docs, drive = _build_services()

    doc = docs.documents().create(body={"title": title}).execute()
    doc_id = doc["documentId"]
    logger.info("Created Google Doc: %s", doc_id)

    segments = _parse_document(content)

    # Build clean text: headings without # markers, body without ** markers.
    # Lines are joined with \n; a trailing \n is appended so the last paragraph
    # is well-formed in the Docs index space.
    full_text = "\n".join(seg["text"] for seg in segments) + "\n"

    batch_requests: list[dict] = [
        {"insertText": {"location": {"index": 1}, "text": full_text}}
    ]

    # Walk segments in order, tracking the 1-based character index inside the
    # document.  Each segment occupies len(text) + 1 chars (the trailing \n).
    index = 1
    for seg in segments:
        line_len = len(seg["text"]) + 1  # +1 for the \n separator

        if seg["level"] in ("H1", "H2", "H3"):
            named_style = {
                "H1": "HEADING_1",
                "H2": "HEADING_2",
                "H3": "HEADING_3",
            }[seg["level"]]
            batch_requests.append({
                "updateParagraphStyle": {
                    "range": {"startIndex": index, "endIndex": index + line_len},
                    "paragraphStyle": {"namedStyleType": named_style},
                    "fields": "namedStyleType",
                }
            })

        for bold_start, bold_end in seg["bold_ranges"]:
            if bold_start < bold_end:
                batch_requests.append({
                    "updateTextStyle": {
                        "range": {
                            "startIndex": index + bold_start,
                            "endIndex": index + bold_end,
                        },
                        "textStyle": {"bold": True},
                        "fields": "bold",
                    }
                })

        index += line_len

    docs.documents().batchUpdate(
        documentId=doc_id,
        body={"requests": batch_requests},
    ).execute()

    # Move to folder if configured
    folder_id = os.environ.get("GOOGLE_DRIVE_FOLDER_ID", "").strip()
    if folder_id:
        drive.files().update(
            fileId=doc_id,
            addParents=folder_id,
            removeParents="root",
            fields="id, parents",
        ).execute()

    # Share with anyone who has the link
    drive.permissions().create(
        fileId=doc_id,
        body={"type": "anyone", "role": "reader"},
    ).execute()

    url = f"https://docs.google.com/document/d/{doc_id}/edit"
    logger.info("Google Doc available at: %s", url)
    return url, doc_id
