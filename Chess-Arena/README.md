# Chess Arena

An Arabic-first, bilingual Flask chess application for the software engineering
course supervised by Eng. Hasan Hajjar. The source release covers local and
computer games, private and matchmade online games, and rated online results.
See [implementation status](docs/STATUS.md) for the remaining master-prompt scope.

## Run locally

Requires Python 3.12. On Windows run `setup.bat`, then `run.bat`. On Linux or macOS:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
flask --app wsgi db upgrade
python run.py
```

Open http://127.0.0.1:5000. Guests can start local and computer games. The app
remembers the last game for each mode in that browser. Guest games also require
the original browser session cookie. Timed games keep running while the browser
is closed. Choose an unlimited computer game to resume later without losing time.
Undo is available in unlimited computer games.

For online play, create two accounts in separate browser profiles, open Online play,
and either match the same time/rated settings in both profiles or create a private
room and open its invitation from the second profile. Remote players need a shared
server. Both game mutations and time outcomes are validated by Flask. Socket.IO
delivers state updates. Reconnect restores persisted state and the clock keeps running
during disconnections.

Install Stockfish separately and set `STOCKFISH_PATH` when it is outside PATH.
The educational engine is included and is used if Stockfish is unavailable.
Install the PWA from a compatible browser on localhost or HTTPS. When the server
cannot be reached it shows a cached offline page. For playable offline use, run
the local Flask server or the desktop launcher.

## Windows desktop

Install WebView2 Runtime. Run `run_desktop.bat` after setup. It opens the local
Flask UI with its own SQLite database under `%LOCALAPPDATA%\Chess Arena`.
For central play, set `ARENA_SERVER` to an HTTPS URL before launching, or set
`"server"` in `desktop.json` in that directory. Clear the setting to return to
local mode. The executable build script is `build_exe.bat`. To compile the
installer, open `desktop/installer.iss` in Inno Setup and build after the EXE.
The Windows workflow builds the executable on demand. See the licensing document
before redistributing compiled builds.

## Project references

- [Arabic quick start](README_AR.md)
- [Deployment on Ubuntu / Docker](docs/DEPLOYMENT_GUIDE_AR.md)
- [Student guide and diagrams](docs/STUDENT_LEARNING_GUIDE_AR.md)
- [API schema](docs/openapi.yaml)
- [Test results](docs/TEST_REPORT.md)

## Tests

Install `requirements-dev.txt` and run `python -m pytest -q`. For Chromium
integration tests install `requirements-browser.txt`, run
`python -m playwright install chromium`, then enable `ARENA_BROWSER_TEST=1`
in the environment and rerun pytest. Set `ARENA_CHROMIUM` to an existing
Chromium executable when required by the test environment.
