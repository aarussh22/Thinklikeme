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
LINES = {
    "intro": "This is today's puzzle for the Daily Puzzle Challenge.",
    "promo": [("Before we move on to the solution...", 0.55),
              ("if you're new here, check out our website, Think Like Me,", 0.35),
              ("where we have daily challenges, and puzzle rush,", 0.25),
              ("which help you improve your game.", 0)],
    "solution": [("Well, if you haven't got the solution yet...", 0.3), ("here it is.", 0)],
    "outro": "Follow for more!",
}
SLOW = 1.12   # a little slower than normal speech

PIECE_NAMES = {"K": "King", "Q": "Queen", "R": "Rook", "B": "Bishop", "N": "Knight"}


def spoken(san):
    """'Rxf7#' -> 'Rook takes F 7, checkmate!'"""
    if san.startswith("O-O-O"):
        out = "Castles queenside"
    elif san.startswith("O-O"):
        out = "Castles"
    else:
        core = san.rstrip("+#")
        promo = ""
        if "=" in core:
            core, pr = core.split("=")
            promo = f", promotes to {PIECE_NAMES[pr[0]].lower()}"
        piece = PIECE_NAMES.get(core[0], "Pawn" if "x" not in core else "")
        if core[0] in PIECE_NAMES:
            core = core[1:]
        dest = core[-2:]
        takes = "x" in core
        frm = core[:-2].replace("x", "")
        who = piece or f"{frm.upper()} pawn"
        if not piece:
            frm = ""
        out = f"{who}{(' ' + frm.upper()) if frm else ''} {'takes ' if takes else 'to '}{dest[0].upper()} {dest[1]}{promo}"
        if not takes and piece == "Pawn":
            out = f"Pawn to {dest[0].upper()} {dest[1]}{promo}"
    if san.endswith("#"):
        return out + ", checkmate!"
    if san.endswith("+"):
        return out + ", check."
    return out + "."


def level(rating):
    """Puzzle level instead of a rating: (name, chilies, colour)."""
    r = int(rating or 0)
    if r < 1300:
        return "MILD", 1, (120, 200, 110)
    if r < 1700:
        return "SPICY", 2, (245, 150, 60)
    return "EXTRA SPICY", 3, (235, 80, 70)


def chili(d, x, y, s, col):
    """Small chili pepper icon, top-left at (x, y), size s."""
    pts_top, pts_bot = [], []
    for i in range(13):
        u = i / 12
        cx = x + s * (0.25 + 1.25 * u)
        cy = y + s * (0.35 + 0.55 * u * u)
        th = s * 0.3 * (1 - u) ** 0.7 + 1
        pts_top.append((cx, cy - th))
        pts_bot.append((cx, cy + th))
    d.polygon(pts_top + pts_bot[::-1], fill=col)
    d.ellipse([x + s * 0.05, y + s * 0.05, x + s * 0.5, y + s * 0.65], fill=col)
    d.line([(x + s * 0.2, y + s * 0.2), (x - s * 0.05, y - s * 0.12)], fill=(90, 170, 80), width=max(3, int(s / 5)))


def level_pill(d, cx, y, rating, size=40):
    name, n, col = level(rating)
    f = font(size, "ExtraBold")
    tw = d.textlength(name, font=f)
    cs = size * 0.62
    w = tw + n * (cs * 1.9) + size * 1.3
    x0 = cx - w / 2
    d.rounded_rectangle([x0, y, x0 + w, y + size * 1.45], radius=size * 0.72, fill=(32, 32, 32), outline=col, width=3)
    x = x0 + size * 0.6
    for _ in range(n):
        chili(d, x, y + size * 0.38, cs, col)
        x += cs * 1.9
    d.text((x + size * 0.1, y + size * 0.18), name, font=f, fill=col)
    return w

W, H, FPS = 1080, 1920, 30
BOARD = 920
BX, BY = (W - BOARD) // 2, 420
SQ = BOARD // 8
SCR_W, SCR_H = 880, 550   # laptop screen in the promo (16:10)
HINGE = 1200                # laptop hinge y on screen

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
        center_text(d, 70, "THINK LIKE ME", self.f_brand, CREAM, spacing=10)
        center_text(d, 160, self.big, self.f_big, WHITE)
        self.side_line(d, 312)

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
        # 4. Solution, with every move read out
        self.events.append((self.t, "whoosh"))
        secs = self.say("solution")
        self.hold(max(0.9, secs + 0.2), caption="Solution", cap_color=CREAM)
        for i, mv in enumerate(moves[1:], start=1):
            player = i % 2 == 1
            label = f"{(i + 1) // 2}. {san[i]}" if player else san[i]
            last = i == len(moves) - 1
            vlen = self.say(f"move{i}", text=spoken(san[i]))
            start = self.t
            if player:
                arrow = [(mv.from_square, mv.to_square)]
                self.emit(self.compose(self.cur_board(arrows=arrow), caption=label, cap_color=CREAM), 0.55)
                self.slide(mv, caption=label, cap_color=CREAM)
            else:
                self.slide(mv, caption=label, cap_color=GREY)
            rest = max(0.0 if last else 0.6, vlen + 0.15 - (self.t - start))
            if rest > 0:
                self.hold(rest, caption=label, cap_color=CREAM if player else GREY)
        # 5. Result
        mate = self.board.is_checkmate()
        self.events.append((self.t, "chime"))
        self.hold(1.6, caption="CHECKMATE!" if mate else "Winning!", cap_color=GREEN)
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

    def side_line(self, d, y):
        """'White to play' + spice level pill, centred as one line."""
        f = self.f_sub
        tw = d.textlength(self.top, font=f)
        name, n, _ = level(self.p.get("rating"))
        pw = d.textlength(name, font=font(36, "ExtraBold")) + n * 36 * 0.62 * 1.9 + 36 * 1.3
        x0 = (W - (tw + 24 + pw)) / 2
        d.text((x0, y + 2), self.top, font=f, fill=GREY)
        level_pill(d, x0 + tw + 24 + pw / 2, y, self.p.get("rating"), 36)

    def say(self, key, at=None, text=None):
        """Queue a voice line at time `at` (default now); returns its length (0 if no voice)."""
        path = os.path.join(self.tmp, f"voice_{key}.wav")
        secs = voice.speak(text if text is not None else LINES[key], path, SLOW)
        if secs:
            self.events.append(((self.t if at is None else at) + 0.1, path))
            return secs + 0.1
        return 0

    def piece_sprites(self):
        if not hasattr(self, "_sprites"):
            self._sprites = []
            for sym in "KQRBNP":
                svg = chess.svg.piece(chess.Piece.from_symbol(sym), size=96)
                png = cairosvg.svg2png(bytestring=svg.encode(), output_width=96, output_height=96)
                self._sprites.append(Image.open(BytesIO(png)).convert("RGBA"))
        return self._sprites

    def logo_layer(self, k, t, size=600):
        """Square logo popping in (k: 0..1) with chess pieces hopping around its edge."""
        pad = 110
        S = size + pad * 2
        layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        kk = min(1.0, k)
        scale = 1 - (1 - kk) ** 3
        if k < 1.4:   # small overshoot
            scale *= 1 + 0.06 * math.sin(math.pi * min(1.0, kk))
        n = max(2, int(size * scale))
        if self.logo is not None:
            lg = self.logo.resize((n, n), Image.LANCZOS)
            m = Image.new("L", (n, n), 0)
            ImageDraw.Draw(m).rounded_rectangle([0, 0, n - 1, n - 1], radius=max(1, n // 18), fill=255)
            x0 = (S - n) // 2
            layer.paste(lg, (x0, x0), m)
            ImageDraw.Draw(layer).rounded_rectangle([x0 - 4, x0 - 4, x0 + n + 3, x0 + n + 3], radius=n // 18 + 4,
                                                    outline=CREAM + (int(255 * kk),), width=5)
        # pieces travel round the square in hops, one square-edge "step" at a time
        if k > 0.6:
            alpha = min(1.0, (k - 0.6) / 0.5)
            half = size / 2 + 58
            perim = 8 * half
            sprites = self.piece_sprites()
            for i, spr in enumerate(sprites):
                step = t * 1.6 + i / len(sprites) * 8
                pos = (math.floor(step) + (1 - (1 - (step % 1)) ** 2)) / 8 * perim
                hop = math.sin(math.pi * (step % 1)) * 26
                u = pos % perim
                side, off = int(u // (2 * half)), u % (2 * half) - half
                cx, cy = S / 2, S / 2
                if side == 0:
                    x, y = cx + off, cy - half - hop
                elif side == 1:
                    x, y = cx + half + hop, cy + off
                elif side == 2:
                    x, y = cx - off, cy + half + hop
                else:
                    x, y = cx - half - hop, cy - off
                sp = spr if alpha >= 1 else Image.blend(Image.new("RGBA", spr.size, (0, 0, 0, 0)), spr, alpha)
                layer.alpha_composite(sp, (int(x - 48), int(y - 48)))
        return layer

    def logo_scene(self, seconds, lines, y_logo=330, pill=False):
        n = max(1, round(seconds * FPS))
        for i in range(n):
            t = i / FPS
            img = self.bg.copy().convert("RGBA")
            lay = self.logo_layer(t / 0.55, t)
            img.alpha_composite(lay, ((W - lay.width) // 2, y_logo))
            d = ImageDraw.Draw(img)
            y = y_logo + lay.height + 40
            for j, (txt, fnt, col) in enumerate(lines):
                fade = max(0.0, min(1.0, (t - 0.3 - 0.18 * j) / 0.35))
                if fade > 0:
                    c = tuple(int(v * fade) for v in col)
                    center_text(d, y + int(30 * (1 - fade)), txt, fnt, c)
                y += fnt.size + 30
            if pill and t > 0.9:
                level_pill(d, W / 2, y + 10, self.p.get("rating"), 44)
            self.emit(img, frames=1)

    def intro(self):
        self.events.append((self.t, "whoosh"))
        secs = self.say("intro")
        self.logo_scene(max(3.0, secs + 0.4), [
            ("TODAY'S PUZZLE", font(108, "Black"), WHITE),
            ("Daily Puzzle Challenge", font(62, "Bold"), CREAM),
            (self.big, font(52, "SemiBold"), GREY),
        ], pill=True)

    def tour_frames(self, n):
        """n frames of the website tour (sped up / slowed to fit), or [] if missing."""
        if not os.path.exists(TOUR):
            return []
        out = os.path.join(self.tmp, "tour")
        os.makedirs(out, exist_ok=True)
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                    "csv=p=0", TOUR], capture_output=True, text=True).stdout.strip() or 0)
        if dur <= 0:
            return []
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", TOUR, "-vf",
                        f"fps={n / dur:.5f},scale={SCR_W}:{SCR_H}", "-frames:v", str(n),
                        os.path.join(out, "%04d.jpg")], check=True)
        return sorted(os.path.join(out, f) for f in os.listdir(out))

    def laptop_parts(self):
        """Lid (bezel with screen hole) and base images."""
        bez = 22
        lid = Image.new("RGBA", (SCR_W + 2 * bez, SCR_H + 2 * bez + 14), (0, 0, 0, 0))
        d = ImageDraw.Draw(lid)
        d.rounded_rectangle([0, 0, lid.width - 1, lid.height - 1], radius=26, fill=(28, 28, 30), outline=(95, 95, 100), width=3)
        d.ellipse([lid.width / 2 - 5, 8, lid.width / 2 + 5, 18], fill=(60, 60, 65))   # camera
        bw = lid.width + 140
        base = Image.new("RGBA", (bw, 46), (0, 0, 0, 0))
        d = ImageDraw.Draw(base)
        d.polygon([(40, 0), (bw - 40, 0), (bw, 30), (0, 30)], fill=(170, 172, 178))
        d.rounded_rectangle([0, 26, bw - 1, 45], radius=10, fill=(120, 122, 128))
        d.rounded_rectangle([bw / 2 - 90, 0, bw / 2 + 90, 12], radius=6, fill=(140, 142, 148))
        return lid, base, bez

    def laptop_frame(self, bg, shot, open_k, rise_k, labels_k):
        """One frame: laptop risen by rise_k (0 hidden .. 1 in place), lid open_k (0 shut .. 1 open)."""
        img = bg.copy()
        lid, base, bez = self.laptop_parts()
        dy = int((1 - rise_k) * 1000)
        hinge = HINGE + dy
        bx = (W - base.width) // 2
        if open_k > 0.01:
            full = lid.copy()
            if shot is not None:
                full.paste(shot, (bez, bez + 6))
                glare = Image.new("RGBA", (SCR_W, SCR_H), (255, 255, 255, 0))
                ImageDraw.Draw(glare).polygon([(0, 0), (SCR_W * 0.35, 0), (0, SCR_H * 0.55)], fill=(255, 255, 255, 18))
                full.alpha_composite(glare, (bez, bez + 6))
            # lid seen from the front: it grows up from the hinge, slightly narrower at the top
            h = max(2, int(full.height * math.sin(open_k * math.pi / 2)))
            top_w = full.width * (0.86 + 0.14 * open_k)
            dim = int(120 * (1 - open_k))
            quad = full.resize((full.width, h), Image.LANCZOS)
            if dim:
                quad = Image.alpha_composite(quad, Image.new("RGBA", quad.size, (0, 0, 0, dim)))
            shift = (full.width - top_w) / 2
            warped = quad.transform(quad.size, Image.QUAD, (shift, 0, 0, h, full.width, h, full.width - shift, 0),
                                    Image.BICUBIC)
            img.alpha_composite(warped, ((W - full.width) // 2, hinge - h))
        img.alpha_composite(base, (bx, hinge - 4))
        if labels_k > 0:
            d = ImageDraw.Draw(img)
            c = lambda col: tuple(int(v * labels_k) for v in col)
            center_text(d, 150, "New here?", font(104, "Black"), c(WHITE))
            center_text(d, 280, "Daily Challenge · Puzzle Rush · Prizes", font(44, "SemiBold"), c(CREAM))
            f_url = font(52, "ExtraBold")
            tw = d.textlength(SITE, font=f_url)
            y = HINGE + 120
            d.rounded_rectangle([(W - tw) / 2 - 42, y, (W + tw) / 2 + 42, y + 100], radius=50, fill=c(CREAM))
            center_text(d, y + 20, SITE, f_url, (20, 20, 20))
            center_text(d, y + 140, "link in bio", font(44, "SemiBold"), c(GREY))
        return img

    def promo(self):
        """Pause, laptop slides up and opens on the website, then shuts and slides away."""
        board_img = self.compose(self.cur_board()).convert("RGBA")
        dark = Image.alpha_composite(board_img.filter(ImageFilter.GaussianBlur(14)),
                                     Image.new("RGBA", (W, H), (0, 0, 0, 165)))
        # 1) a breath of silence after the countdown
        self.emit(board_img, 0.6)
        # 2) laptop rises (board blurs) and the lid opens
        self.events.append((self.t, "whoosh"))
        n = round(0.6 * FPS)
        for i in range(1, n + 1):
            k = 1 - (1 - i / n) ** 3
            self.emit(self.laptop_frame(Image.blend(board_img, dark, k), None, 0, k, 0), frames=1)
        secs = self.say("promo", at=self.t + 0.2)
        talk = max(7.0, secs + 0.6)
        n_open, n_talk = round(0.55 * FPS), round(talk * FPS)
        frames = self.tour_frames(n_open + n_talk)
        get = lambda i: Image.open(frames[min(i, len(frames) - 1)]).convert("RGBA") if frames else None
        for i in range(1, n_open + 1):
            k = 1 - (1 - i / n_open) ** 2
            self.emit(self.laptop_frame(dark, get(0), k, 1, k), frames=1)
        # 3) the website plays on the laptop while the voice talks
        for i in range(n_talk):
            self.emit(self.laptop_frame(dark, get(n_open + i), 1, 1, 1), frames=1)
        # 4) lid shuts, laptop slides away, board comes back into focus
        last = get(n_open + n_talk - 1)
        self.events.append((self.t + 0.35, "click"))
        n = round(0.45 * FPS)
        for i in range(1, n + 1):
            k = (i / n) ** 2
            self.emit(self.laptop_frame(dark, last, 1 - k, 1, 1 - k), frames=1)
        n = round(0.55 * FPS)
        for i in range(1, n + 1):
            k = (i / n) ** 2
            self.emit(self.laptop_frame(Image.blend(dark, board_img, k), None, 0, 1 - k, 0), frames=1)

    def outro(self):
        secs = self.say("outro", at=self.t + 0.3)
        self.events.append((self.t, "chime"))
        self.logo_scene(max(3.2, secs + 1.2), [
            ("Follow for more!", font(104, "Black"), WHITE),
            ("A new puzzle every day", font(58, "Bold"), CREAM),
            (SITE, font(42, "SemiBold"), GREY),
        ])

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
