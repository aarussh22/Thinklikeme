"""Record a short laptop-size tour of the website for the Shorts' promo part.

  python tools/record_tour.py --site https://thinklikemechess.github.io --out assets/promo/site_tour.mp4

Opens the homepage, scrolls down to the Puzzle of the Day and solves it,
then shows the Daily Challenge and Puzzle Rush pages. Run by
.github/workflows/tour.yml (needs Playwright + Chromium + ffmpeg).
"""
import argparse
import asyncio
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

W, H = 1120, 700   # laptop screen (16:10), shown on the laptop in the Shorts


def fnv(s):
    h = 2166136261
    for c in s:
        h ^= ord(c)
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def todays_potd(site):
    """The same Puzzle of the Day that js/potd.js shows today."""
    with urllib.request.urlopen(f"{site}/puzzles/rush.json", timeout=30) as r:
        levels = [lv for lv in json.load(r)["levels"] if lv["p"]]
    day = datetime.now(ZoneInfo("America/Toronto")).date()
    target = [1500, 900, 1000, 1100, 1250, 1350, 1450][(day.weekday() + 1) % 7]
    lv = min(levels, key=lambda lvl: abs(lvl["rating"] - target))
    fen, line, _ = lv["p"][fnv(day.isoformat()) % len(lv["p"])]
    return line.split()


async def smooth_scroll(page, to_y, ms=1600, steps=40):
    start = await page.evaluate("window.scrollY")
    for i in range(1, steps + 1):
        k = i / steps
        k = k * k * (3 - 2 * k)  # ease in-out
        await page.evaluate(f"window.scrollTo(0, {start + (to_y - start) * k})")
        await page.wait_for_timeout(ms // steps)


async def record(site, out):
    from playwright.async_api import async_playwright
    moves = todays_potd(site)
    tmp = tempfile.mkdtemp()
    async with async_playwright() as p:
        br = await p.chromium.launch()
        ctx = await br.new_context(viewport={"width": W, "height": H}, device_scale_factor=1,
                                   record_video_dir=tmp, record_video_size={"width": W, "height": H})
        pg = await ctx.new_page()
        await pg.goto(f"{site}/", wait_until="networkidle")
        await pg.wait_for_timeout(1800)
        y = await pg.evaluate("document.getElementById('todays-puzzle').getBoundingClientRect().top + window.scrollY - 60")
        await smooth_scroll(pg, y / 2, 1200)
        await pg.wait_for_timeout(500)
        await smooth_scroll(pg, y, 1200)
        await pg.wait_for_timeout(1200)
        for i in range(1, len(moves), 2):  # solve it: tap piece, tap square
            u = moves[i]
            await pg.click(f'#potd-board .sq[data-sq="{u[:2]}"]')
            await pg.wait_for_timeout(350)
            await pg.click(f'#potd-board .sq[data-sq="{u[2:4]}"]')
            if len(u) == 5:
                await pg.click(f'#potd-promo button[data-p="{u[4]}"]')
            await pg.wait_for_timeout(900)
        await pg.wait_for_timeout(1000)
        await pg.goto(f"{site}/challenge.html", wait_until="networkidle")
        await pg.wait_for_timeout(2200)
        await pg.goto(f"{site}/rush.html", wait_until="networkidle")
        await pg.wait_for_timeout(2000)
        video = await pg.video.path()
        await ctx.close()
        await br.close()
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    # Trim the blank first moment and make a small H.264 file.
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "0.6", "-i", video, "-an", "-r", "30",
                    "-vf", f"scale={W}:{H}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
                    "-pix_fmt", "yuv420p", out], check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"Wrote {out}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default="https://thinklikemechess.github.io")
    ap.add_argument("--out", default="assets/promo/site_tour.mp4")
    a = ap.parse_args()
    asyncio.run(record(a.site.rstrip("/"), a.out))


if __name__ == "__main__":
    main()
