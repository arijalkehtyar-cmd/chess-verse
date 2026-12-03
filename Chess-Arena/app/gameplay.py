import time

import chess
import chess.pgn

from .models import User, db


def board_for(game, ply=None):
    board = chess.Board(game.start_fen)
    for move in game.moves[:ply]:
        board.push_uci(move)
    return board


def clock_values(game, board, now):
    white, black = game.white_clock, game.black_clock
    if game.turn_start is not None and not game.result:
        elapsed = max(0, now - game.turn_start)
        if board.turn:
            white = max(0, white - elapsed)
        else:
            black = max(0, black - elapsed)
    return white, black


def finish(game, result, reason):
    if game.result:
        return
    game.white_clock, game.black_clock = clock_values(game, board_for(game), time.time())
    game.result, game.reason, game.turn_start = result, reason, None
    game.version += 1
    if game.rated and game.white and game.black:
        white = db.session.get(User, game.white, populate_existing=True)
        black = db.session.get(User, game.black, populate_existing=True)
        actual = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[result]
        expected = 1 / (1 + 10 ** ((black.rating - white.rating) / 400))
        delta = round(32 * (actual - expected))
        white.rating += delta
        black.rating -= delta
        for player in (white, black):
            player.peak = max(player.peak, player.rating)


def expire(game, now):
    if game.turn_start is None or game.result:
        return False
    board = board_for(game)
    clocks = clock_values(game, board, now)
    if clocks[0 if board.turn else 1] > 0:
        return False
    result = "1/2-1/2" if board.has_insufficient_material(not board.turn) else (
        "0-1" if board.turn else "1-0"
    )
    finish(game, result, "timeout")
    return True


def play(game, board, move, now):
    white, black = clock_values(game, board, now)
    if game.seconds:
        if board.turn:
            white += game.increment
        else:
            black += game.increment
        game.white_clock, game.black_clock, game.turn_start = white, black, now
    game.moves = [*game.moves, move.uci()]
    game.version += 1
    game.draw_by = None
    board.push(move)
    outcome = board.outcome()
    if outcome:
        finish(game, outcome.result(), outcome.termination.name.lower())


def serialize(game, ply=None):
    board = chess.Board(game.start_fen)
    history, captured = [], []
    for uci in game.moves:
        move = chess.Move.from_uci(uci)
        history.append(board.san(move))
        if board.is_capture(move):
            piece = board.piece_at(move.to_square)
            captured.append(piece.symbol() if piece else ("p" if board.turn else "P"))
        board.push(move)
    clocks = clock_values(game, board, time.time())
    if ply is not None:
        board = board_for(game, ply)
    return {
        "id": game.id, "mode": game.mode, "pieces": board.board_fen(),
        "turn": "w" if board.turn else "b", "moves": history, "captured": captured,
        "legal": [move.uci() for move in board.legal_moves] if not game.result else [],
        "last": game.moves[ply - 1] if ply else game.moves[-1] if ply is None and game.moves else None,
        "check": chess.square_name(board.king(board.turn)) if board.is_check() else None,
        "clocks": clocks, "version": game.version, "ready": game.mode != "online" or bool(game.black),
        "white": game.white, "black": game.black, "human": game.human, "result": game.result,
        "reason": game.reason, "draw_by": game.draw_by, "successor": game.successor,
        "fen": board.fen(), "claim": board.can_claim_draw() if not game.result else False,
    }


def export_pgn(game):
    pgn = chess.pgn.Game.from_board(board_for(game))
    pgn.headers["Event"] = "Chess Arena"
    pgn.headers["Result"] = game.result or "*"
    return str(pgn) + "\n"
