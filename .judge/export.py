#!/usr/bin/env python3
"""Pack the spec for whoever rebuilds Needle, and the judge for whoever checks the result, as two files.

    python3 export.py OUT     writes needle-spec.tar.gz, needle-judge.tar.gz and export.json into OUT

The same commit always gives the same bytes. The spec package is refused if it contains anything it should not.
"""

import gzip
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
from pathlib import Path

from reference import COMMIT, ROOT

TYPES = {".md", ".json", ".png", ".woff2", ".txt"}
QUOTED = r'`[^`]*`|"(?:\\.|[^"\\\n])*"'
SECRETS = [r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r"\b(sk_live|sk_test|ghp_|gho_|github_pat_|AKIA)[A-Za-z0-9_]{8,}",
           r"\beyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.", r"[A-Za-z0-9._%+-]+@(gmail|icloud|outlook|yahoo)\.", r"/Users/[a-z]+"]


PRESERVED = ("compatibility", "migrations", "non_goals", "open_decisions")


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], check=True, capture_output=True).stdout


def collect(patterns):
    """Files matching the plan's paths, which are exact or end in /**."""
    listed = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").decode().split("\0")
    chosen = [n for n in sorted(listed) if any(n == p or p.endswith("/**") and n.startswith(p[:-2]) for p in patterns)]
    return {name: (ROOT / name).read_bytes() for name in chosen if (ROOT / name).is_file()}


def mode(data):
    return 0o755 if data.startswith(b"#!") else 0o644


def contract(plan, spec, given):
    """The same reconstruction.json that `charter export` puts in the package: the promises without their checks."""
    document = {
        "charter": "charter/package/v0", "id": plan["id"], "intent": spec["intent"],
        "behaviors": [{"id": b["id"], "observable": b["observable"]} for b in spec["behaviors"]],
        "program": "program/run",
        "files": {n: f"100{mode(d):o} sha256:{hashlib.sha256(d).hexdigest()}" for n, d in given.items()},
        **{name: plan[name] for name in ("interface", "visual_evidence", *PRESERVED)}}
    return (json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def pack(files):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), mode(data)
            archive.addfile(info, io.BytesIO(data))
    out = io.BytesIO()
    with gzip.GzipFile(fileobj=out, mode="wb", mtime=0, filename="") as archive:
        archive.write(raw.getvalue())
    return out.getvalue()


def words(text):
    return re.findall(r"[A-Za-z0-9_]+|[^\sA-Za-z0-9_]", text)


def scan(files, spec_only):
    problems = []
    for name, data in files.items():
        text = "" if Path(name).suffix in (".png", ".woff2") else data.decode()
        # The judge names the patterns it looks for, so it would find itself.
        problems += [f"{name}: matches {p}" for p in SECRETS if name != ".judge/export.py" and re.search(p, text)]
        if spec_only and Path(name).suffix not in TYPES:
            problems.append(f"{name}: not a document, picture or font")
        if spec_only and re.search(r"^```\s*(go|js|javascript|ts|typescript|python|css|html|sql)\b", text, re.M):
            problems.append(f"{name}: contains program text")
    if spec_only:
        # No run of 12 tokens of the original's code may appear in the spec. Text in quotes is left out of the
        # comparison: addresses, messages and field names are the contract itself.
        original = {}
        for path in git("ls-tree", "-r", "--name-only", COMMIT).decode().split():
            if path.endswith((".go", ".js", ".css")):
                code = re.sub(QUOTED, " ", git("show", f"{COMMIT}:{path}").decode())
                tokens = words(code)
                original.update({tuple(tokens[i:i + 12]): path for i in range(len(tokens) - 11)})
        for name, data in files.items():
            if Path(name).suffix not in (".md", ".json"):
                continue
            tokens = words(data.decode())
            for i in range(len(tokens) - 11):
                run = tuple(tokens[i:i + 12])
                if run in original:
                    problems.append(f"{name}: shares {' '.join(run)!r} with {original[run]}")
                    break
        blob = {hashlib.sha256(git("show", f"{COMMIT}:{p}")).hexdigest(): p
                for p in git("ls-tree", "-r", "--name-only", COMMIT).decode().split()}
        problems += [f"{n}: is the original's {blob[h]}" for n, d in files.items()
                     if (h := hashlib.sha256(d).hexdigest()) in blob and "/fonts/" not in blob[h]]
    return problems


def main():
    out = Path(sys.argv[1]) if len(sys.argv) == 2 else sys.exit(__doc__)
    out.mkdir(parents=True, exist_ok=True)
    summary, failed = {"original": COMMIT}, False
    plan, spec = (json.loads((ROOT / ".spec" / n).read_text()) for n in ("reconstruction.json", "spec.json"))
    given, withheld = collect(plan["given"]), collect(plan["withheld"])
    package = dict(sorted({**given, "reconstruction.json": contract(plan, spec, given)}.items()))
    for name, files in (("needle-spec", package), ("needle-judge", dict(sorted({**given, **withheld}.items())))):
        for problem in scan(files, name == "needle-spec"):
            failed = True
            print(f"{name}: {problem}")
        data = pack(files)
        (out / f"{name}.tar.gz").write_bytes(data)
        summary[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "files": len(files)}
        print(f"{name}.tar.gz  sha256:{summary[name]['sha256']}  {len(files)} files, {len(data)} bytes")
    (out / "export.json").write_text(json.dumps(summary, indent=1) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
