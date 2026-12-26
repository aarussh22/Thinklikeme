"""Pick the next 7 days of Daily Challenge puzzles and upload them to Supabase.

Run by .github/workflows/weekly.yml every Sunday (free on GitHub Actions).

  python tools/build_week.py --csv lichess_db_puzzle.csv.zst --out shorts/plan.json

Needs env SUPABASE_URL and SUPABASE_SERVICE_KEY (GitHub secrets), unless
--dry-run is given. Puzzles come from the Lichess open puzzle database
(public domain): https://database.lichess.org/#puzzles
"""
import argparse
import csv
import datetime as dt
import io
import json
import os
import random
import sys
import urllib.request
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(__file__))
from puzzlelib import LADDER, accept_map, check_line, san_line  # noqa: E402

TZ = ZoneInfo("America/Toronto")
BAND = 60                # +/- rating window around each ladder step
PER_BAND = 400           # candidates kept per step (plenty for weeks)
SHORT_SLOTS = (5, 6, 7, 4, 8)  # which daily puzzle becomes the Short, in order of preference


# ---------- Reading the Lichess CSV ----------

def open_csv(path):
    if path.endswith(".zst"):
        import zstandard
        fh = open(path, "rb")
        reader = zstandard.ZstdDecompressor().stream_reader(fh)
        return io.TextIOWrapper(reader, encoding="utf-8")
    return open(path, encoding="utf-8")


def good(row):
    try:
        moves = row["Moves"].split()
        return (
            int(row["Popularity"]) >= 90
            and int(row["NbPlays"]) >= 1000
            and int(row["RatingDeviation"]) <= 90
            and 2 <= len(moves) <= 8
        )
    except (KeyError, ValueError):
        return False


def sample_candidates(path, rng):
    """Reservoir-sample PER_BAND good puzzles around each ladder rating."""
    bands = {r: [] for r in LADDER}
    seen = {r: 0 for r in LADDER}
    with open_csv(path) as fh:
        for row in csv.DictReader(fh):
            try:
                rating = int(row["Rating"])
            except (KeyError, ValueError):
                continue
            target = next((r for r in LADDER if abs(rating - r) <= BAND), None)
            if target is None or not good(row):
                continue
            seen[target] += 1
            pool = bands[target]
            if len(pool) < PER_BAND:
                pool.append(row)
            else:
                j = rng.randrange(seen[target])
                if j < PER_BAND:
                    pool[j] = row
    for r in LADDER:
        rng.shuffle(bands[r])
        print(f"  rating {r}: {seen[r]} matching, kept {len(bands[r])}")
    return bands


# ---------- Supabase REST ----------

class Supabase:
    def __init__(self, url, key):
        self.url = url.rstrip("/")
        self.key = key

    def _req(self, method, path, body=None, headers=None):
        h = {"apikey": self.key, "Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        h.update(headers or {})
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"{self.url}/rest/v1/{path}", data=data, method=method, headers=h)
        with urllib.request.urlopen(req, timeout=60) as r:
            txt = r.read().decode()
            return json.loads(txt) if txt else None

    def used_ids(self):
        ids, start = set(), 0
        while True:
            rows = self._req("GET", "daily_puzzles?select=puzzle_id&order=day,idx",
                             headers={"Range": f"{start}-{start + 999}"})
            ids.update(r["puzzle_id"] for r in rows)
            if len(rows) < 1000:
                return ids
            start += 1000

    def rush_ids(self):
        ids, start = set(), 0
        while True:
            rows = self._req("GET", "rush_pool?select=puzzle_id&order=id", headers={"Range": f"{start}-{start + 999}"})
            ids.update(r["puzzle_id"] for r in rows)
            if len(rows) < 1000:
                return ids
            start += 1000

    def filled_days(self, first, last):
        rows = self._req("GET", f"daily_puzzles?select=day&day=gte.{first}&day=lte.{last}")
        count = {}
        for r in rows:
            count[r["day"]] = count.get(r["day"], 0) + 1
        return {d for d, n in count.items() if n >= 10}

    def day_rows(self, first, last):
        return self._req("GET", f"daily_puzzles?select=*&day=gte.{first}&day=lte.{last}&order=day,idx")

    def upsert(self, rows):
        self._req("POST", "daily_puzzles?on_conflict=day,idx", rows,
                  headers={"Prefer": "resolution=merge-duplicates,return=minimal"})


# ---------- Picking ----------

def make_row(day, idx, row):
    moves = row["Moves"].split()
    return {
        "day": day.isoformat(),
        "idx": idx,
        "puzzle_id": row["PuzzleId"],
        "fen": row["FEN"],
        "moves": moves,
        "accept": accept_map(row["FEN"], moves),
        "rating": int(row["Rating"]),
        "themes": row.get("Themes", ""),
        "game_url": row.get("GameUrl", ""),
    }


def pick_day(day, bands, used):
    rows = []
    for idx, rating in enumerate(LADDER, start=1):
        pool = bands[rating]
        while pool:
            cand = pool.pop()
            if cand["PuzzleId"] in used:
                continue
            if not check_line(cand["FEN"], cand["Moves"].split()):
                continue
            used.add(cand["PuzzleId"])
            rows.append(make_row(day, idx, cand))
            break
        else:
            raise SystemExit(f"Ran out of puzzles near rating {rating}")
    return rows


def choose_short(rows):
    by_idx = {r["idx"]: r for r in rows}
    for idx in SHORT_SLOTS:
        r = by_idx[idx]
        themes = r.get("themes") or ""
        if "mate" in themes or "sacrifice" in themes:
            return r
    return by_idx[SHORT_SLOTS[0]]


def short_entry(r):
    return {
        "day": r["day"], "idx": r["idx"], "puzzle_id": r["puzzle_id"], "fen": r["fen"],
        "moves": r["moves"], "san": san_line(r["fen"], r["moves"]), "rating": r["rating"],
        "themes": r.get("themes") or "", "game_url": r.get("game_url") or "",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True, help="lichess_db_puzzle.csv(.zst)")
    ap.add_argument("--days", type=int, default=8, help="days to fill, starting today")
    ap.add_argument("--out", default="shorts/plan.json")
    ap.add_argument("--dry-run", action="store_true", help="don't touch Supabase")
    ap.add_argument("--start", help="first day YYYY-MM-DD (default: today in Toronto)")
    args = ap.parse_args()

    first = dt.date.fromisoformat(args.start) if args.start else dt.datetime.now(TZ).date()
    days = [first + dt.timedelta(d) for d in range(args.days)]
    rng = random.Random(first.isoformat())

    sb = None if args.dry_run else Supabase(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
    used = (sb.used_ids() | sb.rush_ids()) if sb else set()
    # Never reuse Puzzle Rush puzzles: their answers are public in the browser.
    rush_ids = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "puzzles", "rush_ids.txt")
    if os.path.exists(rush_ids):
        used |= set(open(rush_ids).read().split())
    filled = sb.filled_days(days[0], days[-1]) if sb else set()
    print(f"{len(used)} puzzles already used; days already filled: {sorted(filled) or 'none'}")

    print("Reading puzzle database…")
    bands = sample_candidates(args.csv, rng)

    new_rows = []
    for day in days:
        if day.isoformat() in filled:
            continue
        rows = pick_day(day, bands, used)
        new_rows += rows
        # Action logs are public: print ratings only, never puzzle ids or moves.
        print(f"  {day}: ratings " + ", ".join(str(r["rating"]) for r in rows))
        if sb:
            sb.upsert(rows)

    # The Short plan covers every day in range (new or already filled).
    all_rows = sb.day_rows(days[0], days[-1]) if sb else new_rows
    plan = []
    for day in days:
        rows = [r for r in all_rows if r["day"] == day.isoformat()]
        if len(rows) == 10:
            plan.append(short_entry(choose_short(rows)))
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w") as fh:
        json.dump(plan, fh, indent=1)
    if args.dry_run:
        with open(args.out.replace(".json", "_rows.json"), "w") as fh:
            json.dump(new_rows, fh)
    print(f"Wrote {len(plan)} Short plans to {args.out}")


if __name__ == "__main__":
    main()
