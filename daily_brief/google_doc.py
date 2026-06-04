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


def _parse_sections(text: str) -> list[tuple[str, str]]:
    """
    Split the brief into (heading_level, display_text) tuples.
    Heading markdown prefixes (# / ## / ###) are stripped so the inserted
    document text is clean — heading styles are applied separately.
    heading_level: 'H1' | 'H2' | 'H3' | 'BODY'
    """
    segments = []
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("### "):
            segments.append(("H3", stripped[4:].rstrip()))
        elif stripped.startswith("## "):
            segments.append(("H2", stripped[3:].rstrip()))
        elif stripped.startswith("# "):
            segments.append(("H1", stripped[2:].rstrip()))
        else:
            segments.append(("BODY", line))
    return segments


def _gdocs_len(s: str) -> int:
    """Character count in UTF-16 code units, which Google Docs API uses for indices."""
    return len(s.encode("utf-16-le")) // 2


def create_google_doc(title: str, content: str) -> tuple[str, str]:
    """
    Create a Google Doc, populate it with formatted content, share publicly,
    and return (url, doc_id).
    """
    docs, drive = _build_services()

    doc = docs.documents().create(body={"title": title}).execute()
    doc_id = doc["documentId"]
    logger.info("Created Google Doc: %s", doc_id)

    segments = _parse_sections(content)
    # Build clean text: heading markers stripped so ## / ### don't appear in the doc
    full_text = "\n".join(text for _, text in segments) + "\n"

    insert_requests = [
        {
            "insertText": {
                "location": {"index": 1},
                "text": full_text,
            }
        }
    ]

    # Apply heading paragraph styles.
    # index tracks UTF-16 position; line_len = UTF-16 length of display_text + 1 for \n.
    index = 1
    style_requests = []
    for level, text in segments:
        line_len = _gdocs_len(text) + 1
        if level in ("H1", "H2", "H3"):
            named_style = {"H1": "HEADING_1", "H2": "HEADING_2", "H3": "HEADING_3"}[level]
            style_requests.append({
                "updateParagraphStyle": {
                    "range": {"startIndex": index, "endIndex": index + line_len},
                    "paragraphStyle": {"namedStyleType": named_style},
                    "fields": "namedStyleType",
                }
            })
        index += line_len

    docs.documents().batchUpdate(
        documentId=doc_id,
        body={"requests": insert_requests + style_requests},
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
