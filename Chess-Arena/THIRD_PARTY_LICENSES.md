# License and upstream source

Chess Arena source and original SVG graphics are distributed under GPL-3.0-or-later.
See LICENSE.

- python-chess 1.999 / chess 1.11.2, GPL-3.0-or-later.
  [Corresponding upstream source](https://pypi.org/project/chess/1.11.2/#files).
- Socket.IO client 4.8.1, MIT. The browser bundle is under app/static/vendor.
  See LICENSE.socket.io for the notice and
  [upstream source](https://github.com/socketio/socket.io/tree/4.8.1/packages/socket.io-client).
- Stockfish is optional and installed separately.
  [Stockfish source and GPL license](https://github.com/official-stockfish/Stockfish).
- Flask and the other Python packages are fetched from PyPI using the requirements
  files. Review each installed distribution's license notices before packaging.

For binary distribution outside the classroom build environment, include the
app and matching corresponding source plus the notices for dependencies included
in the compiled artifact. Preserve the final dependency versions and build scripts
so the corresponding build inputs can be identified.
