# Test report · 2026-12-03

| Check | Result |
|---|---|
| Full pytest run | 20 passed, 0 failed, 0 skipped |
| API, rules, authentication and service tests | 17 passed |
| Playwright with Chromium | 3 passed |
| SQLite migration | Applied to a fresh database |
| PostgreSQL migration | Alembic generated PostgreSQL SQL in offline mode |
| Gunicorn single-worker HTTP smoke test | /health returned 200 and queried SQLite |
| JavaScript syntax | All three first-party scripts passed Node syntax checks |

The live integration test signed in with two isolated Chromium browser contexts,
joined a private room by URL, exchanged moves, verified a WebSocket game update
and reloaded the second game from persisted state. Separate Chromium tests
covered a narrow touch-capable viewport, Arabic/English direction changes,
local play, a computer reply and the PWA fallback when offline.

API tests covered signup/sign-in and roles, guest restrictions and CSRF, invalid
moves and stale versions, the independent Socket.IO clients, rematch and draws,
timeout and Elo, castling, en passant, promotion, checkmate, stalemate, material
draw, repetition and move-count draws, educational AI fallback, PGN, replay and
post-game evaluation.

Runtime used Python 3.12.16 on Linux with Flask 3.1.3, Flask-SocketIO 5.7.2,
SQLAlchemy 2.1.9, chess 1.11.2, pytest 9.2.0, Playwright 1.65.3 and Chromium
158.0.8127.0. Gunicorn emitted a sandbox permission error for its control
listener. Its application worker started, returned the health response and
shut down cleanly.

Windows, WebView2, PyInstaller output, the Inno Setup installer, an installed
Stockfish binary, live PostgreSQL, actual PWA installation, HTTPS/Nginx and
Docker/systemd deployment were outside the verified environments. The PWA
offline fallback and the missing-Stockfish path were exercised. No live public
server was provisioned.
