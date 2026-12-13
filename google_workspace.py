"""Minimal Google Drive & Sheets automation for Jarvis."""

from __future__ import annotations

import datetime, io, os
from typing import Optional

_BASE = os.path.dirname(os.path.abspath(__file__))
_CREDS_FILE = os.path.join(_BASE, "credentials.json")
_TOKEN_FILE = os.path.join(_BASE, "token.json")
_SCOPES = [
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/spreadsheets",
]


def _get_creds():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    if not os.path.exists(_CREDS_FILE):
        raise FileNotFoundError(
            "Missing credentials.json in Jarvis 2.0 folder. Download an OAuth Desktop client JSON from Google Cloud Console."
        )
    creds = Credentials.from_authorized_user_file(_TOKEN_FILE, _SCOPES) if os.path.exists(_TOKEN_FILE) else None
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            creds = InstalledAppFlow.from_client_secrets_file(_CREDS_FILE, _SCOPES).run_local_server(port=0)
        with open(_TOKEN_FILE, "w", encoding="utf-8") as f:
            f.write(creds.to_json())
    return creds


def upload_screenshot_and_log(img_bytes: bytes, sheet_name: Optional[str] = None, note: str = "Jarvis Screenshot") -> tuple[str, str]:
    """Upload JPEG screenshot to Drive, share link, and optionally append row to a Google Sheet."""
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaIoBaseUpload

    creds = _get_creds()
    drive = build("drive", "v3", credentials=creds)
    ts = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    media = MediaIoBaseUpload(io.BytesIO(img_bytes), mimetype="image/jpeg", resumable=False)
    created = drive.files().create(
        body={"name": f"jarvis_screenshot_{ts}.jpg"},
        media_body=media,
        fields="id,webViewLink",
    ).execute()
    file_id = created["id"]
    drive.permissions().create(fileId=file_id, body={"type": "anyone", "role": "reader"}).execute()
    link = created.get("webViewLink") or f"https://drive.google.com/file/d/{file_id}/view"

    sheet_url = ""
    if sheet_name:
        sheets = build("sheets", "v4", credentials=creds)
        safe_name = sheet_name.replace("'", "\\'")
        res = drive.files().list(
            q=f"name = '{safe_name}' and mimeType = 'application/vnd.google-apps.spreadsheet' and trashed = false",
            fields="files(id,webViewLink)",
        ).execute()
        files = res.get("files", [])
        if files:
            sheet_id, sheet_url = files[0]["id"], files[0].get("webViewLink", "")
        else:
            sp = sheets.spreadsheets().create(body={"properties": {"title": sheet_name}}, fields="spreadsheetId,spreadsheetUrl").execute()
            sheet_id, sheet_url = sp["spreadsheetId"], sp.get("spreadsheetUrl", "")
        sheets.spreadsheets().values().append(
            spreadsheetId=sheet_id,
            range="A1",
            valueInputOption="USER_ENTERED",
            body={"values": [[datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), note, link]]},
        ).execute()

    return link, sheet_url
