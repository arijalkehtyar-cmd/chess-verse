import io
import secrets
import threading
import time

import chess
import chess.pgn
from flask import Blueprint, Response, abort, current_app, jsonify, request, session
from flask_login import current_user
from sqlalchemy import or_

from . import limiter
from .engine import choose_move, evaluate
from .gameplay import board_for, expire, export_pgn, finish, play, serialize
from .models import Game, User, db
from .realtime import game_lock, publish, start_clock_task

api = Blueprint("api", __name__, url_prefix="/api/v1")
engine_slots = threading.BoundedSemaphore(2)


def data():
    value = request.get_json(silent=True)
    if not isinstance(value, dict):
        abort(400)
    return value


def error(code, status=400):
    return jsonify(error=code), status


def user_id():
    return current_user.id if current_user.is_authenticated else None


def owner():
    if not user_id() and "guest" not in session:
        session["guest"] = secrets.token_hex(24)
        session.permanent = True
    return f"user:{user_id()}" if user_id() else session["guest"]


def get_game(code):
    game = db.session.get(Game, code)
    if game and game.mode == "online" and user_id() in {game.white, game.black} and user_id():
        return game
    if game and game.mode != "online" and game.owner == owner():
        return game
    abort(404)


def new_game(mode, seconds, increment, **options):
    game = Game(
        id=secrets.token_urlsafe(12), owner=owner(), mode=mode,
        start_fen=chess.STARTING_FEN, seconds=seconds, increment=increment,
        white_clock=seconds or None, black_clock=seconds or None, **options
    )
    db.session.add(game)
    return game


@api.post("/games")
def create_game():
    body = data()
    mode = body.get("mode")
    seconds, increment = body.get("seconds", 0), body.get("increment", 0)
    level, engine = body.get("level", 3), body.get("engine", "educational")
    human = body.get("human", "w")
    if (mode not in ("online", "local", "computer") or type(seconds) is not int
            or not 0 <= seconds <= 7200 or type(increment) is not int or not 0 <= increment <= 120
            or type(level) is not int or not 1 <= level <= 5 or engine not in ("educational", "stockfish")
            or human not in ("w", "b", "random")):
        return error("invalid_input")
    if mode == "online" and not user_id():
        return error("forbidden", 403)
    rated = mode == "online" and body.get("rated") is True
    queued = mode == "online" and body.get("queue") is True
    with game_lock:
        if queued:
            waiting = Game.query.filter_by(mode="online", black=None, queued=True, seconds=seconds,
                                           increment=increment, rated=rated, result=None)
            own = waiting.filter_by(white=user_id()).first()
            if own:
                return serialize(own)
            rival = waiting.filter(Game.white != user_id()).order_by(Game.id).first()
            if rival:
                return join(rival)
        game = new_game(mode, seconds, increment, white=user_id() if mode == "online" else None,
                        human=secrets.choice("wb") if human == "random" else human,
                        engine=engine, level=level, rated=rated, queued=queued,
                        turn_start=time.time() if seconds and mode != "online" else None)
        db.session.commit()
        start_clock_task()
        return serialize(game), 201


def join(game):
    game.black = user_id()
    game.queued = False
    game.version += 1
    game.turn_start = time.time() if game.seconds else None
    db.session.commit()
    start_clock_task()
    return publish(game)


@api.post("/games/<code>/join")
def join_room(code):
    if not user_id():
        return error("forbidden", 403)
    with game_lock:
        game = db.session.get(Game, code)
        if not game or game.mode != "online":
            abort(404)
        if user_id() in (game.white, game.black):
            return serialize(game)
        if game.black or game.result:
            return error("room_unavailable", 409)
        return join(game)


@api.get("/games/<code>")
def state(code):
    with game_lock:
        game = get_game(code)
        if expire(game, time.time()):
            db.session.commit()
            publish(game)
        start_clock_task()
        ply = request.args.get("ply", type=int)
        if ply is not None and not 0 <= ply <= len(game.moves):
            return error("invalid_input")
        return serialize(game, ply)


@api.post("/games/<code>/move")
def make_move(code):
    body = data()
    with game_lock:
        game = get_game(code)
        now = time.time()
        if expire(game, now):
            db.session.commit()
            publish(game)
        if game.result or (game.mode == "online" and not game.black) or game.version != body.get("version"):
            return error("stale_game", 409)
        board = board_for(game)
        if game.mode == "online" and user_id() != (game.white if board.turn else game.black):
            return error("wrong_turn", 403)
        if game.mode == "computer" and board.turn != (game.human == "w"):
            return error("wrong_turn", 403)
        uci = body.get("uci")
        if not isinstance(uci, str) or len(uci) not in (4, 5):
            return error("illegal_move")
        try:
            move = board.parse_uci(uci)
        except ValueError:
            return error("illegal_move")
        if not move:
            return error("illegal_move")
        play(game, board, move, now)
        db.session.commit()
        return publish(game)


@api.post("/games/<code>/engine")
@limiter.limit("30/minute")
def engine_move(code):
    hint = data().get("hint") is True
    with game_lock:
        game = get_game(code)
        board = board_for(game)
        if game.mode != "computer" or game.result or (board.turn == (game.human == "w")) != hint:
            return error("forbidden", 403)
        version, engine, level = game.version, game.engine, game.level
        db.session.rollback()
    if not engine_slots.acquire(blocking=False):
        return error("engine_busy", 503)
    try:
        move = choose_move(board, engine, level, current_app.config["STOCKFISH_PATH"])
    finally:
        engine_slots.release()
    with game_lock:
        game = get_game(code)
        now = time.time()
        if expire(game, now):
            db.session.commit()
            return publish(game)
        if game.version != version or game.result or not move:
            return error("stale_game", 409)
        if hint:
            return {"hint": move.uci()}
        play(game, board, move, now)
        db.session.commit()
        return publish(game)


@api.post("/games/<code>/action")
def action(code):
    command = data().get("action")
    with game_lock:
        game = get_game(code)
        if expire(game, time.time()):
            db.session.commit()
            publish(game)
        board = board_for(game)
        if command == "cancel" and game.mode == "online" and not game.black and not game.result:
            finish(game, "*", "canceled")
        elif command == "rematch" and game.mode == "online" and game.black and game.result:
            if game.successor:
                return serialize(game)
            if game.rematch_by and game.rematch_by != user_id():
                successor = new_game("online", game.seconds, game.increment, white=game.black,
                                     black=game.white, rated=game.rated,
                                     turn_start=time.time() if game.seconds else None)
                game.successor = successor.id
            else:
                game.rematch_by = user_id()
        elif game.result or (game.mode == "online" and not game.black):
            return error("stale_game", 409)
        elif command == "resign" and game.mode == "online":
            finish(game, "0-1" if user_id() == game.white else "1-0", "resignation")
        elif command == "offer_draw" and game.mode == "online":
            if game.draw_by and game.draw_by != user_id():
                return error("invalid_action")
            game.draw_by = user_id()
        elif command in ("accept_draw", "decline_draw") and game.draw_by and game.draw_by != user_id():
            game.draw_by = None
            if command == "accept_draw":
                finish(game, "1/2-1/2", "agreement")
        elif command == "claim" and board.can_claim_draw() and (
            game.mode != "online" or user_id() == (game.white if board.turn else game.black)
        ) and (game.mode != "computer" or board.turn == (game.human == "w")):
            finish(game, "1/2-1/2", "claimed_draw")
        elif command == "undo" and game.mode == "computer" and game.moves and not game.seconds:
            count = 2 if board.turn == (game.human == "w") and len(game.moves) > 1 else 1
            if len(game.moves) == 1 and game.human == "b":
                return error("invalid_action")
            game.moves = game.moves[:-count]
        else:
            return error("invalid_action")
        game.version += 1
        db.session.commit()
        return publish(game)


@api.get("/games/<code>/pgn")
def pgn(code):
    return Response(export_pgn(get_game(code)), mimetype="application/x-chess-pgn",
                    headers={"Content-Disposition": 'attachment; filename="chess-arena.pgn"'})


@api.get("/games/<code>/analysis")
@limiter.limit("15/minute")
def analysis(code):
    game = get_game(code)
    if not game.result or game.result == "*":
        return error("invalid_action", 409)
    board = chess.Board(game.start_fen)
    positions = []
    for uci in game.moves:
        move = chess.Move.from_uci(uci)
        san = board.san(move)
        board.push(move)
        score = evaluate(board) * (1 if board.turn else -1)
        positions.append({"san": san, "white_advantage": round(score / 100, 2)})
    return {"positions": positions}


@api.post("/games/import")
def import_pgn():
    raw = data().get("pgn")
    if not isinstance(raw, str) or not raw.strip() or len(raw) > 30000:
        return error("invalid_input")
    try:
        source = chess.pgn.read_game(io.StringIO(raw))
        if not source or source.errors or type(source.board()) is not chess.Board or not source.board().is_valid():
            return error("invalid_pgn")
        moves = [move.uci() for move in source.mainline_moves()]
    except (ValueError, RecursionError):
        return error("invalid_pgn")
    game = new_game("local", 0, 0)
    game.start_fen, game.moves = source.board().fen(), moves
    result = source.headers.get("Result")
    outcome = board_for(game).outcome()
    game.result = outcome.result() if outcome else result if result in ("1-0", "0-1", "1/2-1/2") else None
    game.reason = "imported" if game.result else None
    db.session.commit()
    return serialize(game), 201


@api.get("/account")
def account():
    if not current_user.is_authenticated:
        return error("forbidden", 403)
    return {"id": current_user.id, "name": current_user.name, "rating": current_user.rating,
            "peak": current_user.peak, "role": current_user.role}


@api.get("/leaderboard")
def leaderboard():
    page = max(1, request.args.get("page", 1, type=int))
    if page > 10000:
        return error("invalid_input")
    users = User.query.order_by(User.rating.desc(), User.id).offset(25 * (page - 1)).limit(25)
    return {"page": page, "players": [{"name": u.name, "rating": u.rating, "peak": u.peak} for u in users]}


@api.get("/games")
def history():
    if not user_id():
        return error("forbidden", 403)
    page = max(1, request.args.get("page", 1, type=int))
    if page > 10000:
        return error("invalid_input")
    games = Game.query.filter(or_(Game.white == user_id(), Game.black == user_id()))
    games = games.order_by(Game.id).offset(25 * (page - 1)).limit(25)
    return {"page": page, "games": [{"id": g.id, "result": g.result, "rated": g.rated} for g in games]}
