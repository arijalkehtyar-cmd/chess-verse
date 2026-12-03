import os
import secrets
from pathlib import Path

import click
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_socketio import SocketIO
from flask_wtf.csrf import CSRFProtect
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import generate_password_hash

from .models import User, db

login = LoginManager()
login.login_view = "web.signin"
socketio = SocketIO(async_mode="threading")
limiter = Limiter(get_remote_address, default_limits=["240 per minute"])


@login.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def create_app(config=None, instance_path=None):
    load_dotenv()
    app = Flask(__name__, instance_path=instance_path, instance_relative_config=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    production = os.getenv("ARENA_ENV") == "production"
    secret = os.getenv("SECRET_KEY")
    if production and (not secret or len(secret) < 32):
        raise RuntimeError("Set a SECRET_KEY with at least 32 characters.")
    if not secret and not config:
        key_path = Path(app.instance_path, "session.key")
        try:
            fd = os.open(key_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "w") as key_file:
                key_file.write(secrets.token_hex(32))
        except FileExistsError:
            pass
        secret = key_path.read_text()
    app.config.from_mapping(
        SECRET_KEY=secret, SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///arena.sqlite"),
        SESSION_COOKIE_SECURE=production, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=128 * 1024, STOCKFISH_PATH=os.getenv("STOCKFISH_PATH"),
        RATELIMIT_STORAGE_URI=os.getenv("RATELIMIT_STORAGE_URI", "memory://"),
    )
    if config:
        app.config.update(config)
    if os.getenv("TRUST_PROXY") == "1":
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
    db.init_app(app)
    login.init_app(app)
    Migrate(app, db)
    CSRFProtect(app)
    limiter.init_app(app)
    from .web import web
    from .api import api
    from . import realtime

    socketio.init_app(app)

    app.register_blueprint(web)
    app.register_blueprint(api)
    realtime.configure(app)

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; connect-src 'self'; img-src 'self' data:; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'"
        )
        if not request.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.context_processor
    def language():
        return {"lang": session.get("lang", "ar")}

    @app.errorhandler(HTTPException)
    def http_error(error):
        if request.path.startswith("/api/"):
            return jsonify(error=error.name.lower().replace(" ", "_")), error.code
        return render_template("error.html", code=error.code), error.code

    @app.cli.command("create-admin")
    @click.argument("name")
    @click.password_option()
    def create_admin(name, password):
        from .web import valid_name

        name = name.lower()
        if not valid_name(name) or not 12 <= len(password) <= 128:
            raise click.ClickException("Use a valid username and a password of 12–128 characters.")
        if User.query.filter_by(name=name).first():
            raise click.ClickException("Username already exists.")
        db.session.add(User(name=name, password=generate_password_hash(password), role="admin"))
        db.session.commit()

    return app
