import os

from app import socketio
from wsgi import app

if __name__ == "__main__":
    if os.getenv("ARENA_ENV") == "production":
        raise SystemExit("Use Gunicorn for production.")
    socketio.run(app, host="127.0.0.1", port=int(os.getenv("ARENA_PORT", "5000")),
                 allow_unsafe_werkzeug=True)
