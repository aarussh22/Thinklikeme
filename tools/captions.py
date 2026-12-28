"""Titles, descriptions and captions for each day's Short (YouTube + Instagram)."""
import hashlib
import os

# The website address used in videos and descriptions. Change it in ONE place:
# GitHub → Settings → Secrets and variables → Actions → Variables → SITE_URL
SITE_URL = (os.environ.get("SITE_URL") or "https://thinklikemechess.github.io").rstrip("/")
SITE_SHORT = SITE_URL.split("://", 1)[-1]
CHALLENGE_URL = f"{SITE_URL}/challenge.html"
LESSONS_URL = f"{SITE_URL}/pawn.html"

# Lichess theme -> words a viewer understands
THEME_WORDS = {
    "smotheredMate": "a smothered mate", "backRankMate": "a back-rank mate", "anastasiaMate": "Anastasia's mate",
    "arabianMate": "an Arabian mate", "bodenMate": "Boden's mate", "hookMate": "a hook mate",
    "doubleBishopMate": "a two-bishop mate", "dovetailMate": "a dovetail mate",
    "fork": "a fork", "pin": "a pin", "skewer": "a skewer", "discoveredAttack": "a discovered attack",
    "doubleCheck": "a double check", "deflection": "a deflection", "attraction": "a king lure",
    "sacrifice": "a sacrifice", "clearance": "a clearance move", "interference": "an interference move",
    "zugzwang": "zugzwang", "quietMove": "a quiet move", "promotion": "a pawn promotion",
    "underPromotion": "an underpromotion", "trappedPiece": "a trapped piece", "hangingPiece": "a free piece",
    "xRayAttack": "an x-ray attack", "capturingDefender": "removing the defender", "intermezzo": "an in-between move",
}

HOOKS_MATE = [
    "{big}. Can you find it before the timer hits zero?",
    "{big}. Pause now and comment your first move!",
    "Your opponent just blundered. {big}!",
    "{big}. Most people miss the first move. Do you?",
    "{big}. Say your answer out loud, then watch!",
]
HOOKS_WIN = [
    "One move wins the game. Can you find it?",
    "Pause and find the winning move!",
    "Your opponent just blundered. Punish it!",
    "Strong players see this in 5 seconds. Can you?",
    "Find the win before the timer runs out!",
]


def _pick(options, key):
    n = int(hashlib.sha1(key.encode()).hexdigest(), 16)
    return options[n % len(options)]


def headline(p):
    """('White to play', 'Mate in 3') style headline used in the video and titles."""
    import chess
    side = "White" if chess.Board(p["fen"]).turn == chess.BLACK else "Black"   # setup move is the opponent's
    themes = (p.get("themes") or "").split()
    for n in range(1, 6):
        if f"mateIn{n}" in themes:
            return side, f"Mate in {n}"
    return side, "Find the win"


def idea(p):
    themes = (p.get("themes") or "").split()
    for t in themes:
        if t in THEME_WORDS:
            return THEME_WORDS[t]
    return None


def captions(p):
    side, big = headline(p)
    mate = big.startswith("Mate")
    hook = _pick(HOOKS_MATE if mate else HOOKS_WIN, p["day"]).format(big=big)
    trick = idea(p)
    key_idea = f"Hint: look for {trick}." if trick else "Hint: start with checks, captures and threats."

    r = int(p.get("rating") or 0)
    spice = "Mild 🌶️" if r < 1300 else ("Spicy 🌶️🌶️" if r < 1700 else "Extra spicy 🌶️🌶️🌶️")
    title = f"{big}! {side} to play ♟️ #shorts #chess"
    if len(title) > 95:
        title = f"{big}! ♟️ #shorts #chess"

    yt_desc = "\n".join([
        hook,
        "",
        f"{side} to play. Level: {spice}. Pause the video before the solution!",
        f"{key_idea} Did you get it? Tell me in the comments.",
        "",
        "Play 10 puzzles like this every day on the Think Like Me Daily Challenge.",
        f"The fastest perfect score wins 50% off coaching: {CHALLENGE_URL}",
        "",
        f"Want to get better at chess? Online lessons for all ages, free trial class (Canada, USA, India): {LESSONS_URL}",
        "",
        "New puzzle every day at 8 PM Eastern. Subscribe so you don't miss one!",
        "",
        "Puzzle from the Lichess open database.",
        "",
        "#chess #chesspuzzle #chessshorts #chesstactics #learnchess #chesstok",
    ])

    ig_caption = "\n".join([
        hook,
        "",
        f"{side} to play · {spice}",
        f"{key_idea}",
        "Comment your answer before you watch the end! 👇",
        "",
        "Play 10 puzzles every day. Fastest perfect score wins 50% off coaching. Link in bio!",
        "",
        "#chess #chesspuzzle #chesstactics #chessreels #learnchess #chessplayer #chesslover #puzzle #brainteaser",
    ])

    pinned = f"Today's 10-puzzle challenge (fastest perfect score wins 50% off coaching): {CHALLENGE_URL}"
    return {"title": title, "youtube": yt_desc, "instagram": ig_caption, "pinned": pinned, "headline": (side, big)}


def post_text(p, seconds):
    c = captions(p)
    return (
        f"POST ON: {p['day']} at 8:00 PM Eastern (after the challenge closes)\n"
        f"LENGTH: {seconds:.0f} seconds\n\n"
        f"===== YOUTUBE SHORTS =====\n\nTITLE:\n{c['title']}\n\nDESCRIPTION:\n{c['youtube']}\n\n"
        f"PINNED COMMENT:\n{c['pinned']}\n\n"
        f"===== INSTAGRAM REELS =====\n\nCAPTION:\n{c['instagram']}\n"
    )
