#!/usr/bin/env python3
"""Build the original program, unchanged, as a reference for the judge.

    python3 reference.py OUT      writes OUT/run and OUT/needle

The source comes from the pinned commit, never from the working tree. On macOS, Go cannot be told to trust
an extra certificate through the environment, so the build adds one file that does only that.
"""

import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

COMMIT = "96ff7e354f501ce2193c995de174189c2f3cfc1a"
ROOT = Path(__file__).resolve().parent.parent
TRUST = """//go:debug x509usefallbackroots=1
package main

import (
	"crypto/x509"
	"os"
)

func init() {
	if pem, err := os.ReadFile(os.Getenv("SSL_CERT_FILE")); err == nil {
		pool := x509.NewCertPool()
		pool.AppendCertsFromPEM(pem)
		x509.SetFallbackRoots(pool)
	}
}
"""


def source(folder):
    data = subprocess.run(["git", "-C", ROOT, "archive", COMMIT], check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        archive.extractall(folder, filter="data")


def build(folder, out, changes=()):
    """Compile the source in folder. changes: (file, old text, new text), applied outside the source."""
    folder, out = Path(folder).resolve(), Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as extra:
        replace, edited = {}, {}
        if sys.platform == "darwin":
            Path(extra, "trust.go").write_text(TRUST)
            replace[str(folder / "judge_trust.go")] = str(Path(extra, "trust.go"))
        for i, (name, old, new) in enumerate(changes):
            text = edited.get(name) or (folder / name).read_text()
            if text.count(old) != 1:
                raise SystemExit(f"{name}: expected {old!r} exactly once, found {text.count(old)}")
            edited[name] = text.replace(old, new)
            path = Path(extra, f"{i}-{Path(name).name}")
            path.write_text(edited[name])
            replace[str(folder / name)] = str(path)
        overlay = Path(extra, "overlay.json")
        overlay.write_text(json.dumps({"Replace": replace}))
        subprocess.run(["go", "build", "-trimpath", "-overlay", overlay, "-o", out / "needle", "."], cwd=folder, check=True,
                       env={**os.environ, "CGO_ENABLED": "0", "GOFLAGS": "-buildvcs=false"})
    start = out / "run"
    start.write_text('#!/bin/sh\nexec "$(dirname "$0")/needle"\n')
    start.chmod(0o755)
    return start


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    with tempfile.TemporaryDirectory() as folder:
        source(folder)
        print(build(folder, sys.argv[1]))
