"""Shared helpers for Think Like Me puzzle tools (picker + Short maker)."""
import chess

# Rating ladder for the 10 daily puzzles (easy -> hard).
LADDER = [800, 950, 1100, 1250, 1400, 1550, 1700, 1850, 2000, 2150]


def check_line(fen, moves):
    """Return True if every move in the line is legal from fen."""
    board = chess.Board(fen)
    try:
        for uci in moves:
            mv = chess.Move.from_uci(uci)
            if mv not in board.legal_moves:
                return False
            board.push(mv)
    except ValueError:
        return False
    return True


def accept_map(fen, moves):
    """Accepted player moves per ply, keyed by 1-based index into moves.

    moves[0] (index 1) is the opponent's setup move; the player moves at
    indexes 2, 4, 6...  The expected move is always accepted. When the
    expected move gives checkmate, every other mating move is accepted too
    (same rule as Lichess)."""
    board = chess.Board(fen)
    out = {}
    for i, uci in enumerate(moves):
        idx = i + 1
        if idx % 2 == 0:
            ok = {uci}
            expected = chess.Move.from_uci(uci)
            board.push(expected)
            mate = board.is_checkmate()
            board.pop()
            if mate:
                for mv in board.legal_moves:
                    board.push(mv)
                    if board.is_checkmate():
                        ok.add(mv.uci())
                    board.pop()
            out[str(idx)] = sorted(ok)
        board.push(chess.Move.from_uci(uci))
    return out


def san_line(fen, moves):
    """Moves as SAN, e.g. ['Qxb2', 'Nf7+', ...]."""
    board = chess.Board(fen)
    out = []
    for uci in moves:
        mv = chess.Move.from_uci(uci)
        out.append(board.san(mv))
        board.push(mv)
    return out
