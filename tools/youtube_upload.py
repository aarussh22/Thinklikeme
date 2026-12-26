"""Upload a Short to YouTube as PRIVATE so Aarush can check it and make it public.

Only switch this on after Google has approved your API project (the
"YouTube API compliance audit"). Before that, API uploads stay locked to
private and can't be made public. See SETUP.md, section 9.

Env (GitHub secrets): YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN
"""
import json
import os
import urllib.parse
import urllib.request


def access_token():
    data = urllib.parse.urlencode({
        "client_id": os.environ["YOUTUBE_CLIENT_ID"],
        "client_secret": os.environ["YOUTUBE_CLIENT_SECRET"],
        "refresh_token": os.environ["YOUTUBE_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    }).encode()
    with urllib.request.urlopen("https://oauth2.googleapis.com/token", data=data, timeout=30) as r:
        return json.loads(r.read())["access_token"]


def upload(path, title, description, tags=("chess", "chess puzzle", "shorts")):
    token = access_token()
    size = os.path.getsize(path)
    meta = {
        "snippet": {"title": title[:100], "description": description[:4900], "tags": list(tags), "categoryId": "27"},
        "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False},
    }
    start = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        data=json.dumps(meta).encode(), method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    with urllib.request.urlopen(start, timeout=60) as r:
        location = r.headers["Location"]
    with open(path, "rb") as fh:
        put = urllib.request.Request(location, data=fh.read(), method="PUT",
                                     headers={"Content-Type": "video/mp4", "Content-Length": str(size)})
    with urllib.request.urlopen(put, timeout=300) as r:
        return json.loads(r.read())["id"]
