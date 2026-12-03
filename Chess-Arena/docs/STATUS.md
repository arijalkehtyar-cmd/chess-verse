# Implementation status

This is a runnable source delivery under the master prompt's partial-delivery
provision. The complete acceptance checklist is still open.

| Phase | Ready in this archive | Remaining |
|---|---|---|
| 1 · Foundation | Flask factory, SQLite migrations, Arabic/English UI, four board palettes, original SVG artwork | Complete translation catalogs and localized game notifications, day mode, alternative piece sets, richer animations and audio |
| 2 · Chess core | Local play, authoritative legal moves, promotion, draw claims, automatic results, server clocks, PGN and move review | Dedicated FEN input, autoplay replay, full movement/capture effects and accessibility review |
| 3 · Computer | Educational negamax/alpha-beta, five search profiles, Stockfish UCI selection with fallback, hints, untimed undo, position-by-position static evaluation after a finished game | Pause/resume for timed games, time-aware undo, Stockfish evaluation and mistake classification |
| 4 · Users | Registration, sign-in/sign-out, unique username, password hashing, guest play, history and basic personal statistics | Editable profiles, password change, avatars, friends, blocks, reports, notifications, moderator role and account preferences |
| 5 · Online | Account-based matchmaking, private room codes and invitation URLs, persisted matches, clock synchronization, draw offers, resignation, rematch and reconnection | Presence lists, targeted challenges, friends invitations, chat, rate controls by account and persistent session revocation for open sockets |
| 6 · Competition | Rated/casual matches, one Elo rating and peak, standings, wins/losses/draws and read-only admin counts | Rating history/chart, category ratings, achievements and interactive moderation/admin workflows |
| 7 · Desktop/PWA | Shared UI launcher, executable build inputs, Inno Setup script, PWA manifest and offline fallback | Windows execution verification, splash screen, integrated server switch and network recovery, desktop download page and PWA install testing |
| 8 · Delivery | ZIP source, automated tests, API spec, guides, migrations, three engineering diagrams and deployment configuration | Additional educational/admin pages and diagrams, production PostgreSQL/Nginx/Docker/systemd integration, public deployment and broader security/performance review |

## Architectural decisions

- PostgreSQL and SQLite share migrations. The move history is one ordered JSON
  field per match. A match record also holds its clock and room state.
- HTTP handles mutations with CSRF protection. Socket.IO pushes snapshots and
  supports reconnect. No match state is inferred from a browser clock.
- The deployment model is a single app process with a shared in-process lock.
  Standard clocks continue during disconnect and while the server is down.
  Time starts when a room is joined or a local timed match is created.
- Timeout draws use python-chess's material heuristic for the non-flagging side.
  It does not evaluate every possible cooperative checkmating sequence.
- Untimed local/computer games resume from the last saved position on the same
  browser origin and session. A timed game stays running during inactivity.
  Desktop uses a saved loopback port to preserve that origin on later starts.
- The matchmaking queue persists in the database. A waiting room remains open
  until somebody joins or the host cancels it. Only the exact time control and
  rated/casual setting are considered when matching.
- Guest ownership relies on a browser cookie. Signing in changes the owner
  context. The design has no guest-to-account migration.
- Stockfish and Windows executables are external build/runtime inputs. The
  application never invokes the engine or hints against a live online opponent.

## Continue development

Implement social and moderation models in a new migration, then add REST and UI
flows on top of existing account authorization. Add rating-history rows inside
the same transaction as result finalization. Follow with Windows build and
installer verification, then a PostgreSQL/HTTPS staging deployment and a two-device
test against that deployed endpoint. Preserve the existing browser integration tests.
