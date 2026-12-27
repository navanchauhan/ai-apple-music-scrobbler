# Dependencies

Runtime: Python 3.12.16 standard library (lowest runtime actually tested); Python package cryptography (AESGCM, serialization and EC signing), already installed here; SQLite via Python's sqlite3. No network install is invoked. All non-code public assets are listed in public-assets.json and carried in this program tree.

Tests: Python standard unittest and the above runtime requirements; Node.js 24.24.0 (tested) for test_kit.js (only built-in assert, fs and vm modules). No network, browser, live Apple/Last.fm/WorkOS accounts, original code or neighboring specification required. test_http.py copies the program into a standalone directory before launching it and makes loopback requests only.
