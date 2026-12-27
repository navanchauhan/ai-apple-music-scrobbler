#!/usr/bin/env python3
"""Redraw .spec/snapshots from a running program. Only ever used with the original."""

import argparse
import tempfile
from pathlib import Path

import browser
from harness import World, running_on_mac
from providers import make_certificates

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--app", type=Path, required=True)
options = parser.parse_args()
options.app, options.seed, options.keep, options.sandbox = options.app.resolve(), "public", False, running_on_mac()
with tempfile.TemporaryDirectory() as folder:
    options.ca_pem, options.server_pem = make_certificates(Path(folder))
    target = browser.SPEC / "snapshots"
    target.mkdir(exist_ok=True)
    with World(options, "snapshots") as world:
        for name, size, data in browser.pictures(world):
            (target / f"{name}-{size}.png").write_bytes(data)
            print(name, size, len(data))
