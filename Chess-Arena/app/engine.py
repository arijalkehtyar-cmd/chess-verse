"""A bounded alpha-beta search. Positive scores favor the side to move."""
import shutil
import time

import chess
import chess.engine

VALUES = {1: 100, 2: 320, 3: 330, 4: 500, 5: 900, 6: 0}


def evaluate(board):
    score = 0
    for square, piece in board.piece_map().items():
        file, rank = chess.square_file(square), chess.square_rank(square)
        advancement = rank if piece.color else 7 - rank
        center = 7 - abs(file - 3.5) - abs(rank - 3.5)
        bonus = center * 4
        if piece.piece_type == chess.PAWN:
            bonus += advancement * 5
        if piece.piece_type == chess.KING:
            bonus = -center * 5 if board.queens else center * 5
        mobility = len(board.attacks(square) & ~board.occupied_co[piece.color])
        value = VALUES[piece.piece_type] + bonus + mobility
        score += value if piece.color else -value
    return score if board.turn else -score


def ordered_moves(board):
    def priority(move):
        victim = board.piece_type_at(move.to_square)
        attacker = board.piece_type_at(move.from_square)
        return 10 * VALUES.get(victim, 0) - VALUES[attacker] + VALUES.get(move.promotion, 0)

    return sorted(board.legal_moves, key=priority, reverse=True)


def negamax(board, depth, alpha, beta, deadline, ply):
    if time.monotonic() >= deadline:
        raise TimeoutError
    if board.is_checkmate():
        return -100000 + ply
    if board.is_game_over():
        return 0
    if depth == 0:
        return evaluate(board)
    for move in ordered_moves(board):
        board.push(move)
        try:
            score = -negamax(board, depth - 1, -beta, -alpha, deadline, ply + 1)
        finally:
            board.pop()
        if score >= beta:
            return score
        alpha = max(alpha, score)
    return alpha


def choose_move(board, engine, level, executable=None):
    if board.is_game_over():
        return None
    if engine == "stockfish":
        path = executable or shutil.which("stockfish")
        if path:
            try:
                with chess.engine.SimpleEngine.popen_uci(path, timeout=1.5) as stockfish:
                    if "Skill Level" in stockfish.options:
                        stockfish.configure({"Skill Level": (level - 1) * 5})
                    return stockfish.play(
                        board, chess.engine.Limit(depth=2 + level * 2, time=0.1 * level)
                    ).move
            except (OSError, chess.engine.EngineError, TimeoutError):
                pass
    candidates = ordered_moves(board)
    best = candidates[0]
    deadline = time.monotonic() + (0.08, 0.18, 0.35, 0.65, 1.0)[level - 1]
    for depth in range(1, level + 1):
        alpha, candidate = -float("inf"), best
        try:
            for move in candidates:
                board.push(move)
                try:
                    score = -negamax(board, depth - 1, -float("inf"), -alpha, deadline, 1)
                finally:
                    board.pop()
                if score > alpha:
                    alpha, candidate = score, move
        except TimeoutError:
            break
        best = candidate
        candidates.remove(best)
        candidates.insert(0, best)
    return best
