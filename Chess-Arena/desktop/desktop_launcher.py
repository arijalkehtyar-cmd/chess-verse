"""Open the Flask UI in WebView2, backed by a loopback-only server."""
import json
import os
import threading
from pathlib import Path
from urllib.parse import urlsplit

import webview
from flask_migrate import upgrade
from werkzeug.serving import make_server

from app import create_app


def main():
    directory = Path(os.environ.get("LOCALAPPDATA", Path.home()), "Chess Arena")
    directory.mkdir(parents=True, exist_ok=True)
    preferences = directory / "desktop.json"
    try:
        settings = json.loads(preferences.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        settings = {}
    app = create_app(instance_path=str(directory))
    app.config["TRUSTED_HOSTS"] = ["127.0.0.1"]
    with app.app_context():
        upgrade(directory=str(Path(__file__).resolve().parents[1] / "migrations"))
    preferred_port = settings.get("port", 51732)
    try:
        server = make_server("127.0.0.1", preferred_port, app, threaded=True)
    except (OSError, SystemExit):
        server = make_server("127.0.0.1", 0, app, threaded=True)
    settings["port"] = server.server_port
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    central = os.getenv("ARENA_SERVER", settings.get("server", ""))
    parsed = urlsplit(central)
    online = parsed.scheme == "https" and bool(parsed.hostname) and parsed.username is None
    local = f"http://127.0.0.1:{server.server_port}"
    window = webview.create_window("Chess Arena", central if online else local,
                                  width=settings.get("width", 1180), height=settings.get("height", 840),
                                  min_size=(420, 540))

    def remember_size():
        settings.update(width=window.width, height=window.height)
        preferences.write_text(json.dumps(settings, indent=2), encoding="utf-8")

    window.events.closing += remember_size
    try:
        webview.start(private_mode=False, storage_path=str(directory / "webview"))
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)


if __name__ == "__main__":
    main()
