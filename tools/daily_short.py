"""Make today's Short and email it to Aarush, ready to post from his phone.

Run by .github/workflows/daily-short.yml around 7 PM Toronto time.
Env: SUPABASE_URL, SUPABASE_SERVICE_KEY, Gmail settings (see notify.py),
optional SITE_URL, and optional YouTube settings (see youtube_upload.py).
"""
import datetime as dt
import json
import os
import sys
import tempfile
import urllib.request
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
from build_week import choose_short, short_entry  # noqa: E402
from captions import captions, post_text  # noqa: E402
from make_short import ROOT, Short  # noqa: E402
from notify import send  # noqa: E402

TZ = ZoneInfo("America/Toronto")


def main():
    now = dt.datetime.now(TZ)
    # The Action runs at two UTC times so one of them lands at 7 PM all year.
    if os.environ.get("ONLY_AT_HOUR") and now.hour != int(os.environ["ONLY_AT_HOUR"]):
        print(f"It's {now:%H:%M} in Toronto, not the planned hour. Skipping.")
        return
    day = os.environ.get("DAY") or now.date().isoformat()

    url, key = os.environ["SUPABASE_URL"].rstrip("/"), os.environ["SUPABASE_SERVICE_KEY"]
    req = urllib.request.Request(f"{url}/rest/v1/daily_puzzles?select=*&day=eq.{day}&order=idx",
                                 headers={"apikey": key, "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        rows = json.loads(r.read())
    if len(rows) < 10:
        send(f"ACTION NEEDED: no puzzles for {day}",
             "Today's puzzles are missing, so there's no Short today.\n"
             "Open GitHub → Actions → 'Weekly puzzles and Shorts' → Run workflow.")
        return

    p = short_entry(choose_short(rows))
    out = os.path.join(ROOT, "shorts", "daily")
    os.makedirs(out, exist_ok=True)
    mp4 = os.path.join(out, f"ThinkLikeMe_{day}.mp4")
    frames = tempfile.mkdtemp()
    seconds = Short(p, frames).render(mp4)
    txt = os.path.join(out, f"ThinkLikeMe_{day}_captions.txt")
    with open(txt, "w") as fh:
        fh.write(post_text(p, seconds))

    c = captions(p)
    yt_note = ""
    if os.environ.get("YOUTUBE_REFRESH_TOKEN") and os.environ.get("YOUTUBE_UPLOAD", "yes") != "no":
        from youtube_upload import publish_time, upload
        try:
            if not publish_time(day):
                raise RuntimeError("8 PM has already passed for this day, so it was not uploaded")
            vid, _ = upload(mp4, c["title"], c["youtube"], day=day)
            yt_note = (f"\nIT'S ALREADY ON YOUTUBE, scheduled to go public at 8:05 PM tonight:\n"
                       f"https://studio.youtube.com/video/{vid}/edit\n"
                       "Open that link to check it. Nothing to do if it looks good. To stop it, set it to Private.\n"
                       "Then add the pinned comment below from the YouTube app.\n")
        except Exception as e:  # keep the email going even if YouTube fails
            yt_note = f"\n(YouTube upload failed: {e}. Post it from your phone instead.)\n"

    body = f"""Today's Short is attached ({seconds:.0f} seconds). Post it at 8:00 PM Eastern, after the challenge closes.
{yt_note}
HOW TO POST FROM YOUR PHONE
1. Open the attached video, then tap Share → Save video.
2. YouTube app → + → Short → pick the video → paste the title and description below.
3. Instagram app → + → Reel → pick the video → paste the Instagram caption below.
4. Optional: add a trending sound in each app, keeping its volume low.

{post_text(p, seconds)}"""
    if os.environ.get("SEND_EMAIL", "yes") == "no":
        print("Email skipped (send_email = no).")
        return
    send(f"Today's Short ({day}): {c['headline'][1]}. Post at 8 PM", body, [mp4, txt])


if __name__ == "__main__":
    main()
