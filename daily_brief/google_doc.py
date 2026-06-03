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
    Split the brief into (heading_level, text) tuples.
    heading_level: 'H1' | 'H2' | 'H3' | 'BODY'
    """
    segments = []
    for line in text.splitlines(keepends=True):
        stripped = line.lstrip()
        if stripped.startswith("### "):
            segments.append(("H3", stripped[4:].rstrip()))
        elif stripped.startswith("## "):
            segments.append(("H2", stripped[3:].rstrip()))
        elif stripped.startswith("# "):
            segments.append(("H1", stripped[2:].rstrip()))
        else:
            segments.append(("BODY", line.rstrip("\n")))
    return segments


def create_google_doc(title: str, content: str) -> tuple[str, str]:
    """
    Create a Google Doc, populate it with formatted content, share publicly,
    and return (url, doc_id).
    """
    docs, drive = _build_services()

    # Create blank document
    doc = docs.documents().create(body={"title": title}).execute()
    doc_id = doc["documentId"]
    logger.info("Created Google Doc: %s", doc_id)

    # Build batchUpdate requests
    # Strategy: insert the full plain text first, then apply paragraph styles
    full_text = content + "\n"  # ensure trailing newline

    requests = [
        {
            "insertText": {
                "location": {"index": 1},
                "text": full_text,
            }
        }
    ]

    # Apply heading styles by scanning for section markers
    index = 1  # Google Docs 1-based indexing
    style_requests = []
    for level, text in _parse_sections(content):
        line_len = len(text) + 1  # +1 for newline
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
        body={"requests": requests + style_requests},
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
