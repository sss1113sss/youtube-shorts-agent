"""Step 5 — upload to YouTube via the official Data API v3 (OAuth)."""
import json
import os
import time
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from .config import Config

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def authorize_interactive(cfg: Config):
    """One-time: opens the browser, you log in to the channel's Google account."""
    flow = InstalledAppFlow.from_client_secrets_file(str(cfg.client_secret_file), SCOPES)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    cfg.token_file.write_text(creds.to_json())
    print(f"✓ Token saved to {cfg.token_file}")


def _credentials(cfg: Config) -> Credentials:
    raw = os.getenv("YT_TOKEN_JSON")  # used on GitHub Actions (secret)
    refresh = os.getenv("YT_REFRESH_TOKEN")  # e.g. obtained in Google OAuth Playground
    if refresh and not raw:
        raw = json.dumps({"client_id": os.getenv("YT_CLIENT_ID"),
                          "client_secret": os.getenv("YT_CLIENT_SECRET"),
                          "refresh_token": refresh,
                          "token_uri": "https://oauth2.googleapis.com/token"})
    if raw:
        creds = Credentials.from_authorized_user_info(json.loads(raw), SCOPES)
    elif cfg.token_file.exists():
        creds = Credentials.from_authorized_user_file(str(cfg.token_file), SCOPES)
    else:
        raise RuntimeError("No YouTube token. Run:  python main.py --auth")
    if not creds.valid:
        creds.refresh(Request())
        if not raw:
            cfg.token_file.write_text(creds.to_json())
    return creds


def upload(cfg: Config, video: Path, script: dict) -> str:
    yt = build("youtube", "v3", credentials=_credentials(cfg), cache_discovery=False)
    body = {
        "snippet": {
            "title": script["title"][:100],
            "description": script["description"][:4900],
            "tags": script.get("tags", [])[:15],
            "categoryId": cfg.category_id,
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
        },
        "status": {
            "privacyStatus": cfg.privacy_status,
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": cfg.contains_synthetic_media,
        },
    }
    if script.get("publish_at"):  # YouTube opens the video itself at this time (UTC)
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = script["publish_at"]
    request = yt.videos().insert(
        part="snippet,status", body=body,
        media_body=MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 << 20, resumable=True))

    response, retries = None, 0
    while response is None:
        try:
            status, response = request.next_chunk()
            if status:
                print(f"  ↑ {int(status.progress() * 100)}%")
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and retries < 5:
                retries += 1
                time.sleep(2 ** retries)
                continue
            raise
    return response["id"]
