"""Step 5 — upload the finished Short to YouTube as a PRIVATE video (you publish it yourself)."""
from __future__ import annotations

from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def upload_private(video: Path, *, title: str, description: str, tags: list[str], yt_cfg: dict,
                   client_id: str, client_secret: str, refresh_token: str) -> str:
    creds = Credentials(None, refresh_token=refresh_token, client_id=client_id, client_secret=client_secret,
                        token_uri="https://oauth2.googleapis.com/token", scopes=SCOPES)
    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": tags[:15],
            "categoryId": str(yt_cfg.get("category_id", "26")),
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en-US",
        },
        "status": {
            "privacyStatus": "private",  # never public automatically — you approve every video
            "selfDeclaredMadeForKids": bool(yt_cfg.get("made_for_kids", False)),
            "containsSyntheticMedia": bool(yt_cfg.get("synthetic_media", True)),
        },
    }
    request = youtube.videos().insert(part="snippet,status", body=body,
                                      media_body=MediaFileUpload(str(video), mimetype="video/mp4",
                                                                 chunksize=-1, resumable=True))
    response = None
    while response is None:
        _, response = request.next_chunk()
    return response["id"]
