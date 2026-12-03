import re
import time

import chess
import pytest

from app import create_app, socketio
from app.engine import choose_move
from app.models import Game, User, db


@pytest.fixture
def app(tmp_path):
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key",
                      "SQLALCHEMY_DATABASE_URI": "sqlite://", "RATELIMIT_ENABLED": False},
                     instance_path=str(tmp_path))
    with app.app_context():
        db.create_all()
    yield app


def token(client):
    return re.search(rb'name="csrf" content="([^"]+)', client.get("/").data)[1].decode()


def post(client, route, payload):
    return client.post("/api/v1/" + route, json=payload, headers={"X-CSRFToken": token(client)})


def player(app, name):
    client = app.test_client()
    response = client.post("/register", data={"name": name, "password": "test-password-123",
                                              "csrf_token": token(client)})
    assert response.status_code == 302
    assert client.get("/api/v1/account").json["name"] == name
    return client


def test_permissions_and_login(app):
    alice = player(app, "alice")
    guest = app.test_client()
    assert guest.get("/api/v1/account").status_code == 403
    assert alice.get("/admin").status_code == 403
    assert alice.post("/api/v1/games", json={"mode": "local"}).status_code == 400
    assert post(guest, "games", {"mode": "online"}).status_code == 403
    assert alice.post("/logout", data={"csrf_token": token(alice)}).status_code == 302
    credentials = {"name": "alice", "password": "invalid", "csrf_token": token(alice)}
    assert alice.post("/login", data=credentials).status_code == 400
    credentials["password"] = "test-password-123"
    assert alice.post("/login", data=credentials).status_code == 302
    with app.app_context():
        user = User.query.filter_by(name="alice").one()
        assert user.password != credentials["password"]
        user.role = "admin"
        db.session.commit()
    assert alice.get("/admin").status_code == 200


def test_online_private_match_reconnect_and_rating(app):
    alice, bill, outsider = [player(app, name) for name in ("alice", "bill", "outsider")]
    a = socketio.test_client(app, flask_test_client=alice, auth={"csrf": token(alice)})
    b = socketio.test_client(app, flask_test_client=bill, auth={"csrf": token(bill)})
    assert a.is_connected() and b.is_connected()
    assert not socketio.test_client(app, auth={"csrf": "bad"}).is_connected()
    game = post(alice, "games", {"mode": "online", "seconds": 300, "increment": 3, "rated": True}).json
    path = "games/" + game["id"]
    assert post(bill, path + "/join", {}).json["ready"]
    assert post(outsider, path + "/move", {"uci": "e2e4", "version": 1}).status_code == 404
    assert post(alice, path + "/move", {"uci": "e2e5", "version": 1}).status_code == 400
    assert post(bill, path + "/move", {"uci": "e2e4", "version": 1}).status_code == 403
    assert post(alice, path + "/engine", {"hint": True}).status_code == 403
    first = post(alice, path + "/move", {"uci": "e2e4", "version": 1}).json
    assert first["clocks"][0] > 300
    assert post(alice, path + "/move", {"uci": "e2e4", "version": 1}).status_code == 409
    b.disconnect()
    b = socketio.test_client(app, flask_test_client=bill, auth={"csrf": token(bill)})
    assert b.emit("reconnect_game", {"id": game["id"]}, callback=True)["fen"] == first["fen"]
    second = post(bill, path + "/move", {"uci": "e7e5", "version": 2}).json
    for client in (a, b):
        updates = [packet["args"][0] for packet in client.get_received() if packet["name"] == "game_updated"]
        assert updates[-1]["fen"] == second["fen"]
    assert post(bill, path + "/action", {"action": "resign"}).json["result"] == "1-0"
    assert post(bill, path + "/action", {"action": "resign"}).status_code == 409
    assert alice.get("/api/v1/account").json["rating"] == 1216
    assert bill.get("/api/v1/account").json["rating"] == 1184
    a.disconnect()
    b.disconnect()


def test_matchmaking_draw_and_rematch(app):
    alice, bill = player(app, "alice"), player(app, "bill")
    params = {"mode": "online", "queue": True, "seconds": 180}
    game = post(alice, "games", params).json
    assert post(alice, "games", params).json["id"] == game["id"]
    assert post(bill, "games", params).json["id"] == game["id"]
    path = f"games/{game['id']}/action"
    assert post(alice, path, {"action": "offer_draw"}).json["draw_by"]
    assert post(alice, path, {"action": "accept_draw"}).status_code == 400
    assert post(bill, path, {"action": "accept_draw"}).json["result"] == "1/2-1/2"
    assert alice.get("/api/v1/account").json["rating"] == 1200
    assert post(alice, path, {"action": "rematch"}).status_code == 200
    successor = post(bill, path, {"action": "rematch"}).json["successor"]
    assert successor and alice.get(f"/api/v1/games/{successor}").json["ready"]


def test_time_forfeit_from_authoritative_state(app):
    client = app.test_client()
    game = post(client, "games", {"mode": "local", "seconds": 60}).json
    with app.app_context():
        row = db.session.get(Game, game["id"])
        row.turn_start = time.time() - 70
        db.session.commit()
    result = client.get("/api/v1/games/" + game["id"]).json
    assert result["result"] == "0-1" and result["clocks"][0] == 0


@pytest.mark.parametrize(("fen", "moves", "last", "reason"), [
    ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", [], "e1g1", None),
    (chess.STARTING_FEN, ["e2e4", "a7a6", "e4e5", "d7d5"], "e5d6", None),
    ("7k/P7/8/8/8/8/8/7K w - - 0 1", [], "a7a8q", None),
    (chess.STARTING_FEN, ["f2f3", "e7e5", "g2g4"], "d8h4", "checkmate"),
    ("7k/5K2/4Q3/8/8/8/8/8 w - - 0 1", [], "e6g6", "stalemate"),
    ("7k/8/8/8/8/8/4b3/4K3 w - - 0 1", [], "e1e2", "insufficient_material"),
])
def test_chess_rules_through_api(app, fen, moves, last, reason):
    client = app.test_client()
    game = post(client, "games", {"mode": "local"}).json
    with app.app_context():
        row = db.session.get(Game, game["id"])
        row.start_fen, row.moves = fen, moves
        db.session.commit()
    result = post(client, f"games/{game['id']}/move", {"uci": last, "version": 0})
    assert result.status_code == 200
    assert result.json["reason"] == reason


@pytest.mark.parametrize(("cycles", "terminal"), [(2, False), (4, True)])
def test_claimable_and_automatic_repetition(app, cycles, terminal):
    client = app.test_client()
    game = post(client, "games", {"mode": "local"}).json
    path = f"games/{game['id']}"
    for move in ["g1f3", "g8f6", "f3g1", "f6g8"] * cycles:
        game = post(client, path + "/move", {"uci": move, "version": game["version"]}).json
    if terminal:
        assert game["reason"] == "fivefold_repetition"
    else:
        assert game["result"] is None and game["claim"]
        assert post(client, path + "/action", {"action": "claim"}).json["result"] == "1/2-1/2"


def test_engine_hint_undo_and_missing_stockfish(app):
    board = chess.Board()
    assert choose_move(board, "stockfish", 1, "/missing/stockfish") in board.legal_moves
    assert not board.move_stack
    client = app.test_client()
    game = post(client, "games", {"mode": "computer", "level": 1}).json
    path = f"games/{game['id']}"
    assert post(client, path + "/engine", {"hint": True}).json["hint"] in game["legal"]
    assert post(client, path + "/move", {"uci": "e2e4", "version": 0}).status_code == 200
    assert len(post(client, path + "/engine", {}).json["moves"]) == 2
    assert post(client, path + "/action", {"action": "undo"}).json["moves"] == []


def test_pgn_import_replay_and_privacy(app):
    alice, guest = app.test_client(), app.test_client()
    game = post(alice, "games/import", {"pgn": "1. e4 e5 2. Nf3 *"}).json
    route = f"/api/v1/games/{game['id']}"
    assert guest.get(route).status_code == 404
    assert alice.get(route + "?ply=1").json["turn"] == "b"
    assert b"1. e4 e5 2. Nf3" in alice.get(route + "/pgn").data


@pytest.mark.parametrize(("halfmove", "reason"), [(99, None), (149, "seventyfive_moves")])
def test_move_count_draws(app, halfmove, reason):
    client = app.test_client()
    game = post(client, "games", {"mode": "local"}).json
    path = f"games/{game['id']}"
    with app.app_context():
        row = db.session.get(Game, game["id"])
        row.start_fen = f"7k/8/8/8/8/8/8/R3K3 w - - {halfmove} 1"
        db.session.commit()
    state = post(client, path + "/move", {"uci": "a1a2", "version": 0}).json
    assert state["reason"] == reason
    if not reason:
        assert state["claim"] and state["result"] is None
        assert post(client, path + "/action", {"action": "claim"}).json["result"] == "1/2-1/2"


def test_analysis_available_after_result(app):
    client = app.test_client()
    active = post(client, "games", {"mode": "local"}).json
    assert client.get(f"/api/v1/games/{active['id']}/analysis").status_code == 409
    finished = post(client, "games/import", {"pgn": "1. f3 e5 2. g4 Qh4# 0-1"}).json
    analysis = client.get(f"/api/v1/games/{finished['id']}/analysis").json
    assert [entry["san"] for entry in analysis["positions"]] == ["f3", "e5", "g4", "Qh4#"]
