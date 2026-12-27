"""Build the Puzzle Rush pool (puzzles/rush.json) from the Lichess puzzle database.

  python tools/build_rush.py --csv lichess_db_puzzle.csv.zst --out puzzles/rush.json

Run monthly by .github/workflows/rush.yml (no secrets needed). Puzzle Rush is
just for fun (no prizes), so its answers can live in the browser. The Daily
Challenge picker skips every puzzle in this file, so its answers stay secret.
"""
import argparse
import csv
import datetime as dt
import json
import os
import random
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(__file__))
from build_week import open_csv  # noqa: E402
from puzzlelib import accept_map, check_line  # noqa: E402

START, STOP, STEP = 500, 2600, 70   # level ratings: 500, 570, ... 2570
WINDOW = 35                          # +/- around each level
PER_LEVEL = 40


def good(row):
    try:
        n = len(row["Moves"].split())
        return (int(row["Popularity"]) >= 85 and int(row["NbPlays"]) >= 300
                and int(row["RatingDeviation"]) <= 90 and 2 <= n <= 6)
    except (KeyError, ValueError):
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", default="puzzles/rush.json")
    ap.add_argument("--seed", default=dt.date.today().strftime("%Y-%m"))
    args = ap.parse_args()

    rng = random.Random(args.seed)
    ratings = list(range(START, STOP, STEP))
    pools = {r: [] for r in ratings}
    seen = {r: 0 for r in ratings}
    with open_csv(args.csv) as fh:
        for row in csv.DictReader(fh):
            try:
                rating = int(row["Rating"])
            except (KeyError, ValueError):
                continue
            lvl = next((r for r in ratings if abs(rating - r) <= WINDOW), None)
            if lvl is None or not good(row):
                continue
            seen[lvl] += 1
            pool = pools[lvl]
            if len(pool) < PER_LEVEL * 2:
                pool.append(row)
            else:
                j = rng.randrange(seen[lvl])
                if j < len(pool):
                    pool[j] = row

    levels, ids, ranked = [], [], []
    for lvl_no, r in enumerate(ratings):
        out, secret = [], []
        for row in pools[r]:
            moves = row["Moves"].split()
            if not check_line(row["FEN"], moves):
                continue
            if len(out) < PER_LEVEL:            # public pool: free practice
                out.append([row["FEN"], " ".join(moves), accept_map(row["FEN"], moves)])
                ids.append(row["PuzzleId"])
            elif len(secret) < PER_LEVEL:       # secret pool: Ranked Rush (answers stay in the database)
                secret.append({"level": len(levels), "rating": r, "puzzle_id": row["PuzzleId"], "fen": row["FEN"],
                               "moves": moves, "accept": accept_map(row["FEN"], moves)})
            else:
                break
        if out:
            levels.append({"rating": r, "p": out})
            ranked += secret
        print(f"  level {r}: {seen[r]} matching, practice {len(out)}, ranked {len(secret)}")

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w") as fh:
        json.dump({"v": 1, "built": dt.date.today().isoformat(), "levels": levels}, fh, separators=(",", ":"))
    with open(os.path.join(os.path.dirname(args.out) or ".", "rush_ids.txt"), "w") as fh:
        fh.write("\n".join(ids))
    print(f"Wrote {sum(len(l['p']) for l in levels)} practice puzzles in {len(levels)} levels to {args.out}")

    url, key = os.environ.get("SUPABASE_URL", "").rstrip("/"), os.environ.get("SUPABASE_SERVICE_KEY", "")
    if url and key and ranked:
        req = urllib.request.Request(
            f"{url}/rest/v1/rpc/replace_rush_pool", method="POST",
            data=json.dumps({"p_rows": ranked}).encode(),
            headers={"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                print(f"Uploaded {resp.read().decode()} Ranked Rush puzzles to Supabase")
        except urllib.error.HTTPError as e:
            raise SystemExit(f"Supabase refused the Ranked pool upload ({e.code}): {e.read().decode()[:500]}")
    else:
        print("Supabase secrets not set: Ranked Rush pool not uploaded (practice still works)")


if __name__ == "__main__":
    main()
