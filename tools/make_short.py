"""Render YouTube Shorts (1080x1920 MP4) for the puzzles in shorts/plan.json.

  python tools/make_short.py --plan shorts/plan.json --out shorts/out

For each day it writes:
  2026-12-14_short.mp4   the video
  2026-12-14_post.txt    title, description and hashtags to paste into YouTube
Needs: python-chess, cairosvg, pillow, and ffmpeg on the PATH.
"""
import argparse
import array
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import wave
from io import BytesIO

import cairosvg
import chess
import chess.svg
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(__file__))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = os.path.join(ROOT, "assets", "fonts", "Montserrat.ttf")
from captions import SITE_SHORT as SITE, headline, post_text  # noqa: E402
import voice  # noqa: E402

LOGO = os.path.join(ROOT, "assets", "promo", "logo.png")
TOUR = os.path.join(ROOT, "assets", "promo", "site_tour.mp4")
SPOKEN_SITE = "think like me chess dot github dot io"
LINES = {
    "intro": "This is today's puzzle for the Daily Puzzle Challenge.",
    "promo": f"Before the solution: if you're new, visit our website, {SPOKEN_SITE}, "
             "where you can play daily challenges and win prizes.",
    "outro": "Follow to improve your chess with us!",
}

W, H, FPS = 1080, 1920, 30
BOARD = 920
BX, BY = (W - BOARD) // 2, 420
SQ = BOARD // 8
PH_W, PH_H = 640, 1138   # phone screen in the promo (9:16)

CREAM = (255, 234, 201)
WHITE = (255, 255, 255)
GREY = (190, 190, 190)
GREEN = (120, 210, 125)
RED = (235, 100, 95)
COLORS = {
    "square light": "#f0d9b5", "square dark": "#b58863",
    "square light lastmove": "#cdd26a", "square dark lastmove": "#aaa23a",
    "arrow green": "#15781Bd0",
}


# ---------- drawing helpers ----------

def font(size, weight="Bold"):
    f = ImageFont.truetype(FONT, size)
    try:
        f.set_variation_by_name(weight)
    except Exception:
        pass
    return f


def background():
    img = Image.new("RGB", (W, H), (8, 8, 8))
    top = Image.new("RGB", (W, H), (34, 30, 26))
    mask = Image.linear_gradient("L").rotate(180).resize((W, H))
    return Image.composite(top, img, mask)


def center_text(draw, y, text, fnt, fill, spacing=0):
    if spacing:
        widths = [draw.textlength(c, font=fnt) for c in text]
        total = sum(widths) + spacing * (len(text) - 1)
        x = (W - total) / 2
        for c, w in zip(text, widths):
            draw.text((x, y), c, font=fnt, fill=fill)
            x += w + spacing
        return
    w = draw.textlength(text, font=fnt)
    draw.text(((W - w) / 2, y), text, font=fnt, fill=fill)


_board_cache = {}


def board_png(board, flipped, lastmove=None, arrows=(), hide=None):
    """Board image; `hide` removes a piece from a square (for sliding)."""
    key = (board.fen(), flipped, lastmove, tuple(arrows), hide)
    if key in _board_cache:
        return _board_cache[key]
    b = board.copy()
    if hide is not None:
        b.remove_piece_at(hide)
    svg = chess.svg.board(
        b, orientation=chess.BLACK if flipped else chess.WHITE, lastmove=lastmove,
        arrows=list(arrows),
        size=BOARD, coordinates=False, colors=COLORS)
    img = Image.open(BytesIO(cairosvg.svg2png(bytestring=svg.encode(), output_width=BOARD, output_height=BOARD))).convert("RGBA")
    _board_cache[key] = img
    return img


_piece_cache = {}


def piece_png(piece):
    key = piece.symbol()
    if key not in _piece_cache:
        svg = chess.svg.piece(piece, size=SQ)
        _piece_cache[key] = Image.open(BytesIO(cairosvg.svg2png(bytestring=svg.encode(), output_width=SQ, output_height=SQ))).convert("RGBA")
    return _piece_cache[key]


def sq_xy(square, flipped):
    f, r = chess.square_file(square), chess.square_rank(square)
    if flipped:
        f, r = 7 - f, 7 - r
    return f * SQ, (7 - r) * SQ


def rounded_shadowed(board_img):
    """Board with rounded corners on a soft shadow layer."""
    mask = Image.new("L", board_img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, BOARD - 1, BOARD - 1], radius=18, fill=255)
    out = Image.new("RGBA", board_img.size, (0, 0, 0, 0))
    out.paste(board_img, (0, 0), mask)
    return out


# ---------- sound ----------

RATE = 44100


def make_audio(events, seconds, path):
    """events: list of (time_s, kind) with kind in click/tick/chime/whoosh."""
    n = int(seconds * RATE) + RATE
    buf = [0.0] * n
    rnd = random.Random(7)

    def add(t0, samples):
        i0 = int(t0 * RATE)
        for i, v in enumerate(samples):
            if 0 <= i0 + i < n:
                buf[i0 + i] += v

    def click():
        L = int(0.05 * RATE)
        return [(rnd.random() * 2 - 1) * math.exp(-i / (0.006 * RATE)) * 0.55
                + math.sin(2 * math.pi * 180 * i / RATE) * math.exp(-i / (0.012 * RATE)) * 0.45 for i in range(L)]

    def tone(freq, dur, vol, decay):
        L = int(dur * RATE)
        return [math.sin(2 * math.pi * freq * i / RATE) * vol * math.exp(-i / (decay * RATE)) for i in range(L)]

    sounds = {
        "click": click(),
        "tick": tone(1200, 0.08, 0.25, 0.02),
        "chime": [a + b for a, b in zip(tone(784, 0.9, 0.35, 0.3), tone(1175, 0.9, 0.25, 0.25))],
        "whoosh": [(rnd.random() * 2 - 1) * 0.12 * math.sin(math.pi * i / int(0.35 * RATE)) for i in range(int(0.35 * RATE))],
    }
    for t, kind in events:
        if kind.endswith(".wav"):
            add(t, [v * 0.95 for v in voice.read_wav(kind, RATE)])
        else:
            add(t, sounds[kind])
    peak = max(1e-9, max(abs(v) for v in buf))
    scale = min(1.0, 0.9 / peak) * 32767
    pcm = array.array("h", (int(v * scale) for v in buf))
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


# ---------- video ----------

def headline_for(p, player_white):
    side, big = headline(p)
    return f"{side} to play", big


class Short:
    def __init__(self, p, tmp):
        self.p = p
        self.tmp = tmp
        self.frame = 0
        self.events = []
        self.board = chess.Board(p["fen"])
        self.player_white = self.board.turn == chess.BLACK   # setup move is the opponent's
        self.flipped = not self.player_white
        self.top, self.big = headline_for(p, self.player_white)
        self.bg = background()
        self.f_brand = font(40, "ExtraBold")
        self.f_top = font(56, "SemiBold")
        self.f_big = font(124, "Black")
        self.f_sub = font(44, "Medium")
        self.f_cap = font(96, "ExtraBold")
        self.f_count = font(230, "Black")
        self.f_small = font(40, "SemiBold")
        self._last_path = None
        self._last_key = None
        self.logo = Image.open(LOGO).convert("RGBA") if os.path.exists(LOGO) else None

    @property
    def t(self):
        return self.frame / FPS

    def compose(self, board_img, caption=None, cap_color=WHITE, count=None, overlay=None, slide=None):
        img = self.bg.copy()
        d = ImageDraw.Draw(img)
        center_text(d, 110, "THINK LIKE ME", self.f_brand, CREAM, spacing=10)
        center_text(d, 185, f"{self.top} · rating {self.p['rating']}", self.f_top, GREY)
        center_text(d, 245, self.big, self.f_big, WHITE)

        b = board_img.copy()
        if slide:
            pimg, (x, y) = slide
            b.alpha_composite(pimg, (int(x), int(y)))
        shadow = Image.new("RGBA", (BOARD + 80, BOARD + 80), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rounded_rectangle([40, 50, BOARD + 40, BOARD + 50], radius=24, fill=(0, 0, 0, 170))
        shadow = shadow.filter(ImageFilter.GaussianBlur(22))
        img.paste(shadow, (BX - 40, BY - 40), shadow)
        rb = rounded_shadowed(b)
        img.paste(rb, (BX, BY), rb)

        d = ImageDraw.Draw(img)
        y0 = BY + BOARD + 40
        if count is not None:
            center_text(d, y0 - 20, str(count), self.f_count, CREAM)
            center_text(d, y0 + 235, "Pause the video and think!", self.f_sub, GREY)
        elif caption:
            center_text(d, y0 + 20, caption, self.f_cap, cap_color)

        if overlay:
            img = overlay(img)
        return img

    def emit(self, img, seconds=None, frames=None, key=None):
        n = frames if frames is not None else max(1, round(seconds * FPS))
        for i in range(n):
            path = os.path.join(self.tmp, f"{self.frame:05d}.png")
            if i > 0 or (key is not None and key == self._last_key):
                os.link(self._last_path, path)
            else:
                img.convert("RGB").save(path, compress_level=1)
            self._last_path = path
            self._last_key = key
            self.frame += 1

    def hold(self, seconds, **kw):
        self.emit(self.compose(self.cur_board(), **kw), seconds)

    def cur_board(self, arrows=(), hide=None):
        last = self.board.peek() if self.board.move_stack else None
        lm = last if hide is None else None
        return board_png(self.board, self.flipped, lastmove=lm, arrows=arrows, hide=hide)

    def slide(self, move, caption=None, cap_color=WHITE, seconds=0.33):
        piece = self.board.piece_at(move.from_square)
        base = board_png(self.board, self.flipped, lastmove=None, hide=move.from_square)
        (x0, y0), (x1, y1) = sq_xy(move.from_square, self.flipped), sq_xy(move.to_square, self.flipped)
        n = max(2, round(seconds * FPS))
        self.events.append((self.t, "click"))
        for i in range(1, n + 1):
            k = i / n
            k = 1 - (1 - k) ** 3   # ease-out
            self.emit(self.compose(base, caption=caption, cap_color=cap_color,
                                   slide=(piece_png(piece), (x0 + (x1 - x0) * k, y0 + (y1 - y0) * k))), frames=1)
        self.board.push(move)

    def render(self, out_mp4):
        p = self.p
        moves = [chess.Move.from_uci(u) for u in p["moves"]]
        san = p["san"]

        # 0. Intro: logo + "today's puzzle"
        self.intro()
        # 1. Position before the opponent's move
        self.hold(0.8)
        # 2. Opponent's move
        opp = "Black" if self.player_white else "White"
        cap = f"{opp} played {san[0]}"
        self.slide(moves[0], caption=cap, cap_color=GREY)
        self.hold(1.0, caption=cap, cap_color=GREY)
        # 3. Countdown
        for c in (5, 4, 3, 2, 1):
            self.events.append((self.t, "tick"))
            self.hold(1.0, count=c)
        # 3b. New here? Website tour
        self.promo()
        # 4. Solution
        self.events.append((self.t, "whoosh"))
        self.hold(0.7, caption="Solution", cap_color=CREAM)
        for i, mv in enumerate(moves[1:], start=1):
            player = i % 2 == 1
            label = f"{(i + 1) // 2}. {san[i]}" if player else san[i]
            if player:
                arrow = [(mv.from_square, mv.to_square)]
                self.emit(self.compose(self.cur_board(arrows=arrow), caption=label, cap_color=CREAM), 0.6)
                self.slide(mv, caption=label, cap_color=CREAM)
                last = i == len(moves) - 1
                if not last:
                    self.hold(0.8, caption=label, cap_color=CREAM)
            else:
                self.slide(mv, caption=label, cap_color=GREY)
                self.hold(0.6, caption=label, cap_color=GREY)
        # 5. Result
        mate = self.board.is_checkmate()
        self.events.append((self.t, "chime"))
        self.hold(1.8, caption="CHECKMATE!" if mate else "Winning!", cap_color=GREEN)
        # 6. Outro: follow
        self.outro()

        wav = os.path.join(self.tmp, "audio.wav")
        make_audio(self.events, self.t, wav)
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", os.path.join(self.tmp, "%05d.png"),
            "-i", wav, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", out_mp4], check=True)
        return self.t

    # ---------- intro / promo / outro ----------

    def say(self, key):
        """Queue a voice line now; returns its length in seconds (0 if no voice)."""
        path = os.path.join(self.tmp, f"voice_{key}.wav")
        secs = voice.speak(LINES[key], path)
        if secs:
            self.events.append((self.t + 0.15, path))
            return secs + 0.15
        return 0

    def logo_layer(self, k, spin, size=430):
        """Logo popping in (k: 0..1) with a ring spinning around it."""
        S = size + 120
        layer = Image.new("RGBA", (S * 2, S * 2), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        pop = 1 + 0.12 * math.sin(math.pi * min(1, k)) if k < 1 else 1
        scale = (1 - (1 - min(1, k)) ** 3) * pop
        ring_a = int(255 * min(1, k * 1.5))
        a0 = spin * 360
        box = [24, 24, S * 2 - 24, S * 2 - 24]
        d.arc(box, a0, a0 + 250, fill=CREAM + (ring_a,), width=14)
        d.arc(box, a0 + 280, a0 + 330, fill=CREAM + (ring_a,), width=14)
        layer = layer.resize((S, S), Image.LANCZOS)
        if self.logo is not None and scale > 0.02:
            n = max(2, int(size * scale))
            lg = self.logo.resize((n, n), Image.LANCZOS)
            layer.alpha_composite(lg, ((S - n) // 2, (S - n) // 2))
        return layer

    def logo_scene(self, seconds, lines, y_logo=330, start_k=0.0):
        n = max(1, round(seconds * FPS))
        for i in range(n):
            t = i / FPS
            img = self.bg.copy().convert("RGBA")
            lay = self.logo_layer(start_k + t / 0.6, t / 3.0)
            img.alpha_composite(lay, ((W - lay.width) // 2, y_logo))
            d = ImageDraw.Draw(img)
            y = y_logo + lay.height + 70
            for j, (txt, fnt, col) in enumerate(lines):
                fade = max(0.0, min(1.0, (t - 0.25 - 0.18 * j) / 0.35))
                if fade <= 0:
                    y += fnt.size + 34
                    continue
                c = tuple(int(v * fade) for v in col)
                center_text(d, y + int(30 * (1 - fade)), txt, fnt, c)
                y += fnt.size + 34
            self.emit(img, frames=1)

    def intro(self):
        self.events.append((self.t, "whoosh"))
        secs = self.say("intro")
        self.logo_scene(max(2.6, secs + 0.3), [
            ("TODAY'S PUZZLE", font(110, "Black"), WHITE),
            ("Daily Puzzle Challenge", font(64, "Bold"), CREAM),
            (f"{self.big} · rating {self.p['rating']}", font(48, "SemiBold"), GREY),
        ])

    def tour_frames(self, n):
        """n frames of the website tour (sped up to fit), or [] if missing."""
        if not os.path.exists(TOUR):
            return []
        out = os.path.join(self.tmp, "tour")
        os.makedirs(out, exist_ok=True)
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                    "csv=p=0", TOUR], capture_output=True, text=True).stdout.strip() or 0)
        if dur <= 0:
            return []
        fps = n / dur
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", TOUR, "-vf",
                        f"fps={fps:.5f},scale={PH_W}:{PH_H}", "-frames:v", str(n),
                        os.path.join(out, "%04d.jpg")], check=True)
        return sorted(os.path.join(out, f) for f in os.listdir(out))

    def promo(self):
        self.events.append((self.t, "whoosh"))
        secs = self.say("promo")
        seconds = max(6.0, secs + 0.4)
        n = round(seconds * FPS)
        frames = self.tour_frames(n)
        base = self.bg.copy().convert("RGBA")
        d = ImageDraw.Draw(base)
        center_text(d, 95, "New here?", font(96, "Black"), WHITE)
        center_text(d, 215, "Play the Daily Challenge & win prizes", font(46, "SemiBold"), CREAM)
        # phone frame
        px, py = (W - PH_W) // 2, 310
        sh = Image.new("RGBA", (PH_W + 120, PH_H + 120), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([60, 70, PH_W + 60, PH_H + 70], radius=60, fill=(0, 0, 0, 190))
        sh = sh.filter(ImageFilter.GaussianBlur(26))
        base.alpha_composite(sh, (px - 60, py - 60))
        ImageDraw.Draw(base).rounded_rectangle([px - 18, py - 18, px + PH_W + 18, py + PH_H + 18], radius=58,
                                               fill=(18, 18, 18), outline=(70, 70, 70), width=3)
        mask = Image.new("L", (PH_W, PH_H), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, PH_W - 1, PH_H - 1], radius=42, fill=255)
        # url pill
        d = ImageDraw.Draw(base)
        f_url = font(50, "ExtraBold")
        tw = d.textlength(SITE, font=f_url)
        y_pill = py + PH_H + 60
        d.rounded_rectangle([(W - tw) / 2 - 40, y_pill, (W + tw) / 2 + 40, y_pill + 96], radius=48, fill=CREAM)
        center_text(d, y_pill + 18, SITE, f_url, (20, 20, 20))
        center_text(d, y_pill + 130, "link in bio", font(44, "SemiBold"), GREY)
        if not frames:   # no recording yet: show the board blurred behind a card
            still = self.compose(self.cur_board()).convert("RGBA").resize((PH_W, PH_H)).filter(ImageFilter.GaussianBlur(6))
        for i in range(n):
            img = base.copy()
            if frames:
                shot = Image.open(frames[min(i, len(frames) - 1)]).convert("RGBA")
            else:
                shot = still
            img.paste(shot, (px, py), mask)
            self.emit(img, frames=1)

    def outro(self):
        secs = self.say("outro")
        self.events.append((self.t, "chime"))
        self.logo_scene(max(3.0, secs + 0.8), [
            ("Follow", font(120, "Black"), WHITE),
            ("to improve your chess", font(64, "Bold"), CREAM),
            ("with us", font(64, "Bold"), CREAM),
            ("New puzzle every day · " + SITE, font(38, "SemiBold"), GREY),
        ], y_logo=300)

    def end_card(self, img):
        dark = Image.new("RGBA", (W, H), (0, 0, 0, 205))
        img = img.convert("RGBA")
        img.alpha_composite(dark)
        d = ImageDraw.Draw(img)
        center_text(d, 560, "Think you're fast?", font(84, "Black"), WHITE)
        center_text(d, 690, "10 puzzles like this", font(64, "Bold"), CREAM)
        center_text(d, 770, "every day", font(64, "Bold"), CREAM)
        center_text(d, 900, "Fastest perfect score wins", font(50, "SemiBold"), GREY)
        center_text(d, 965, "50% off coaching membership", font(50, "SemiBold"), GREY)
        center_text(d, 1110, "Daily Challenge", font(60, "ExtraBold"), WHITE)
        center_text(d, 1185, "link in bio", font(52, "SemiBold"), CREAM)
        center_text(d, 1290, SITE, font(40, "Medium"), GREY)
        return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default="shorts/plan.json")
    ap.add_argument("--out", default="shorts/out")
    ap.add_argument("--only", help="render a single day YYYY-MM-DD")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    plan = json.load(open(args.plan))
    for p in plan:
        if args.only and p["day"] != args.only:
            continue
        tmp = tempfile.mkdtemp()
        try:
            mp4 = os.path.join(args.out, f"{p['day']}_short.mp4")
            secs = Short(p, tmp).render(mp4)
            with open(os.path.join(args.out, f"{p['day']}_post.txt"), "w") as fh:
                fh.write(post_text(p, secs))
            print(f"  {mp4}  ({secs:.1f}s)")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
