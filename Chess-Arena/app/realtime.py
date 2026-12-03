"""Single-worker scheduling and authenticated subscriptions."""
import threading
import time

from flask import current_app, request
from flask_login import current_user
from flask_socketio import join_room
from flask_wtf.csrf import validate_csrf
from wtforms.validators import ValidationError

from . import socketio
from .gameplay import expire, serialize
from .models import Game, db

game_lock = threading.RLock()


def publish(game):
    payload = serialize(game)
    socketio.emit("board_updated", payload, to=game.id)
    if game.mode == "online":
        for player in (game.white, game.black):
            if player:
                socketio.emit("game_updated", payload, to=f"user-{player}")
    return payload


def configure(app):
    app.extensions["clock_task_started"] = False


def start_clock_task():
    app = current_app._get_current_object()
    if app.testing:
        return
    with game_lock:
        if app.extensions["clock_task_started"]:
            return
        app.extensions["clock_task_started"] = True
        socketio.start_background_task(watch_clocks, app)


def watch_clocks(app):
    while True:
        socketio.sleep(0.5)
        try:
            with app.app_context(), game_lock:
                changed = [
                    game for game in Game.query.filter(Game.turn_start.is_not(None)).all()
                    if expire(game, time.time())
                ]
                if changed:
                    db.session.commit()
                    for game in changed:
                        publish(game)
        except Exception:
            app.logger.exception("Clock update failed")


@socketio.on("connect")
def connected(auth=None):
    if not current_user.is_authenticated or not isinstance(auth, dict):
        return False
    try:
        validate_csrf(auth.get("csrf"))
    except ValidationError:
        return False
    join_room(f"user-{current_user.id}")
    start_clock_task()


@socketio.on("reconnect_game")
def reconnect(data):
    if not current_user.is_authenticated or not isinstance(data, dict):
        return {"error": "forbidden"}
    code = data.get("id")
    if not isinstance(code, str):
        return {"error": "invalid_input"}
    with game_lock:
        game = db.session.get(Game, code)
        if not game or current_user.id not in (game.white, game.black):
            return {"error": "not_found"}
        join_room(game.id, sid=request.sid)
        if expire(game, time.time()):
            db.session.commit()
            return publish(game)
        return serialize(game)
