import re

from flask import Blueprint, abort, redirect, render_template, request, send_from_directory, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from . import limiter
from .models import Game, User, db

web = Blueprint("web", __name__)


def valid_name(name):
    return bool(re.fullmatch(r"[a-z0-9_]{3,24}", name))


@web.get("/")
def index():
    return render_template("index.html")


@web.post("/language")
def language():
    session["lang"] = "en" if request.form.get("lang") == "en" else "ar"
    target = request.form.get("path", "/")
    if not re.fullmatch(r"/[a-zA-Z0-9/_-]*", target) or target.startswith("//"):
        target = "/"
    return redirect(target)


@web.route("/register", methods=["GET", "POST"])
@web.route("/login", methods=["GET", "POST"])
@limiter.limit("12/minute", methods=["POST"])
def signin():
    register = request.path == "/register"
    error = None
    room = request.args.get("room", "")
    room = room if re.fullmatch(r"[a-zA-Z0-9_-]{16}", room) else None
    if request.method == "POST":
        name = request.form.get("name", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(name=name).first() if valid_name(name) else None
        if register and not user and valid_name(name) and 12 <= len(password) <= 128:
            user = User(name=name, password=generate_password_hash(password))
            db.session.add(user)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                error = True
        elif register or not user or len(password) > 128 or not check_password_hash(user.password, password):
            error = True
        if not error:
            session.pop("csrf_token", None)
            login_user(user)
            return redirect(url_for("web.play", mode="online", room=room) if room else url_for("web.dashboard"))
    return render_template("login.html", register=register, error=error, room=room), 400 if error else 200


@web.post("/logout")
@login_required
def logout():
    logout_user()
    session.pop("csrf_token", None)
    return redirect(url_for("web.index"))


@web.get("/play/<mode>")
def play(mode):
    if mode not in {"local", "computer", "online"}:
        abort(404)
    if mode == "online" and not current_user.is_authenticated:
        return redirect(url_for("web.signin", room=request.args.get("room")))
    return render_template("play.html", mode=mode)


@web.get("/dashboard")
@login_required
def dashboard():
    games = Game.query.filter(or_(Game.white == current_user.id, Game.black == current_user.id))
    wins = games.filter(or_(and_(Game.white == current_user.id, Game.result == "1-0"),
                            and_(Game.black == current_user.id, Game.result == "0-1"))).count()
    losses = games.filter(or_(and_(Game.white == current_user.id, Game.result == "0-1"),
                              and_(Game.black == current_user.id, Game.result == "1-0"))).count()
    draws = games.filter_by(result="1/2-1/2").count()
    total = wins + losses + draws
    return render_template("dashboard.html", games=games.order_by(Game.id).limit(50).all(),
                           wins=wins, losses=losses, draws=draws,
                           rate=round(100 * wins / total) if total else 0)


@web.get("/leaderboard")
def leaderboard():
    users = User.query.order_by(User.rating.desc(), User.name).limit(100).all()
    return render_template("leaderboard.html", users=users)


@web.get("/admin")
@login_required
def admin():
    if current_user.role != "admin":
        abort(403)
    return render_template("admin.html", users=User.query.count(), games=Game.query.count(),
                           finished=Game.query.filter(Game.result.is_not(None)).count())


@web.get("/health")
def health():
    db.session.execute(db.text("SELECT 1"))
    return {"status": "ok"}


@web.get("/service-worker.js")
def worker():
    from flask import current_app
    return send_from_directory(current_app.static_folder, "service-worker.js")
