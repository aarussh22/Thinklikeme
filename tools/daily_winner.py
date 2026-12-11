"""Email Aarush today's Daily Challenge winner. Run by .github/workflows/daily.yml
just after the challenge closes (8 PM Toronto time).

Env: SUPABASE_URL, SUPABASE_SERVICE_KEY, plus the Gmail settings used by notify.py.
"""
import datetime as dt
import json
import os
import sys
import urllib.request
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
from notify import send  # noqa: E402


def fmt(ms):
    s = round(ms / 1000)
    return f"{s // 60}:{s % 60:02d}"


def main():
    url = os.environ["SUPABASE_URL"].rstrip("/")
    key = os.environ["SUPABASE_SERVICE_KEY"]
    day = os.environ.get("DAY") or dt.datetime.now(ZoneInfo("America/Toronto")).date().isoformat()
    req = urllib.request.Request(
        f"{url}/rest/v1/rpc/daily_winner", method="POST",
        data=json.dumps({"p_day": day}).encode(),
        headers={"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.loads(r.read())

    lines = [f"Daily Challenge results for {day}", "",
             f"Players: {d['players']}   Finished: {d['finished']}   Opted in to emails: {d['opted_in']}", ""]
    perfect = d["perfect"]
    if perfect:
        w = perfect[0]
        lines += [
            f"WINNER: {w['name']} <{w['email']}>  10/10 in {fmt(w['ms'])}",
            "",
            "To do: email them a 50%-off coupon for their first membership month",
            "(valid 14 days, one prize per person per month).",
        ]
        if w["suspicious"]:
            lines += ["", "WARNING: under 30 seconds for 10 puzzles. Check before sending a prize."]
        if len(perfect) > 1:
            lines += ["", "Other perfect scores:"]
            lines += [f"  {p['name']} <{p['email']}>  {fmt(p['ms'])}" for p in perfect[1:]]
    else:
        lines += ["Nobody solved all 10 today, so there's no prize."]
    if not d["tomorrow_ready"]:
        lines += ["", "PROBLEM: tomorrow's puzzles are missing. Open GitHub → Actions →",
                  "'Weekly puzzles and Shorts' → Run workflow."]

    subject = f"Daily Challenge {day}: " + (f"winner {perfect[0]['name']}" if perfect else f"{d['players']} players, no winner")
    if not d["tomorrow_ready"]:
        subject = "ACTION NEEDED: " + subject
    send(subject, "\n".join(lines))


if __name__ == "__main__":
    main()
