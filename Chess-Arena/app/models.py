from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(24), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    rating = db.Column(db.Integer, nullable=False, default=1200)
    peak = db.Column(db.Integer, nullable=False, default=1200)
    role = db.Column(db.String(16), nullable=False, default="player")


class Game(db.Model):
    id = db.Column(db.String(24), primary_key=True)
    owner = db.Column(db.String(64), nullable=False)
    mode = db.Column(db.String(12), nullable=False)
    white = db.Column(db.Integer, db.ForeignKey("user.id"), index=True)
    black = db.Column(db.Integer, db.ForeignKey("user.id"), index=True)
    start_fen = db.Column(db.String(128), nullable=False)
    moves = db.Column(db.JSON, nullable=False, default=list)
    result = db.Column(db.String(8))
    reason = db.Column(db.String(32))
    version = db.Column(db.Integer, nullable=False, default=0)
    seconds = db.Column(db.Integer, nullable=False, default=0)
    increment = db.Column(db.Integer, nullable=False, default=0)
    white_clock = db.Column(db.Float)
    black_clock = db.Column(db.Float)
    turn_start = db.Column(db.Float)
    rated = db.Column(db.Boolean, nullable=False, default=False)
    queued = db.Column(db.Boolean, nullable=False, default=False)
    human = db.Column(db.String(1), nullable=False, default="w")
    engine = db.Column(db.String(12), nullable=False, default="educational")
    level = db.Column(db.Integer, nullable=False, default=3)
    draw_by = db.Column(db.Integer)
    rematch_by = db.Column(db.Integer)
    successor = db.Column(db.String(24))
