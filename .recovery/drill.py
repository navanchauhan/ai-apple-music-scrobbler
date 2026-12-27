#!/usr/bin/env python3
"""Rehearse losing Needle's source: judge a program that was rebuilt from the spec alone, from pinned inputs, in a new folder.

    drill.py run  [--work DIR] [--program DIR] [--without-original] [--quick] [--source URL]
    drill.py kit  DIR        write what a rebuilder may see, and nothing else
    drill.py pin  COMMIT     fix a new candidate by its full commit id, without running it

Only the standard library is needed here; everything else is installed from lists with fixed digests. No real service is contacted.
Exit codes: 0 every step passed, 1 a step failed, 2 the drill itself could not run.
"""

import argparse
import datetime
import gzip
import hashlib
import io
import json
import os
import platform
import posixpath
import re
import secrets
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = json.loads((HERE / "pins.json").read_text())
LINUX = sys.platform.startswith("linux")
# The reference pictures were drawn on macOS, with its fonts. Elsewhere even the original does not match them.
ELSEWHERE = [] if sys.platform == "darwin" else ["visual.looks_like_the_reference"]
# Runs a program where the judge's folder cannot be read. The probes always call this name, which exists only on macOS.
SHIM = """#!/bin/sh
shift 2
exec unshare --user --map-root-user --mount sh -c 'mount -t tmpfs none "JUDGE" && u=$1 g=$2 && shift 2 && exec unshare --user --map-user="$u" --map-group="$g" "$@"' sh "$(id -u)" "$(id -g)" "$@"
"""


class Failed(Exception):
    pass


def need(condition, message):
    if not condition:
        raise Failed(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pinned(data, pin, name):
    need(digest(data) == pin["sha256"], f"{name}: digest is {digest(data)}, expected {pin['sha256']}")
    return data


def members(data, only=None):
    """The files of an archive. Refuses links, devices, repeated names and paths that lead elsewhere."""
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for m in archive:
            need(m.isreg(), f"{m.name}: not a regular file")
            need(not m.name.startswith("/") and "\\" not in m.name and ".." not in m.name.split("/")
                 and posixpath.normpath(m.name) == m.name, f"{m.name}: unsafe path")
            need(only is None or m.name.startswith(only), f"{m.name}: outside {only}")
            need(m.name.lower() not in {n.lower() for n in files}, f"{m.name}: listed twice")
            files[m.name] = archive.extractfile(m).read()
    return files


def write(files, folder):
    for name, data in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(0o755 if data.startswith(b"#!") else 0o644)


# As in export.py: text in quotes is left out, since addresses, messages and field names are the contract itself.
QUOTED = r'`[^`]*`|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\''


def words(text):
    return re.findall(r"[A-Za-z0-9_]+|[^\sA-Za-z0-9_]", text)


def shared(files, known, allowed, length=30):
    """Runs of tokens that files have in common with known, unless allowed has them too. Ignores binary files."""
    def runs(group):
        found = {}
        for name, data in group.items():
            try:
                tokens = words(re.sub(QUOTED, " ", data.decode()))
            except UnicodeDecodeError:
                continue
            found.update({tuple(tokens[i:i + length]): name for i in range(len(tokens) - length + 1)})
        return found
    source, open_text = runs(known), runs(allowed)
    return sorted({f"{name}: {' '.join(run)}  (also in {source[run]})" for run, name in runs(files).items()
                   if run in source and run not in open_text and len(set(run)) > length // 2})


def delivered(git, commit):
    """program/ exactly as a commit holds it: {path: (mode, data)}. Nothing is run or checked out."""
    found = {}
    for row in git("ls-tree", "-r", "-z", commit, "--", "program").decode().split("\0")[:-1]:
        (mode, kind, blob), name = row.split("\t")[0].split(), row.split("\t")[1]
        need(kind == "blob" and mode in ("100644", "100755"), f"{name}: links and submodules are not allowed")
        need("\\" not in name and posixpath.normpath(name) == name and name.lower() not in {n.lower() for n in found}, f"{name}: unsafe or repeated path")
        found[name] = (mode, git("cat-file", "blob", blob))
    need(found.get("program/run", ("",))[0] == "100755", "program/run is missing or cannot be started")
    if "program/SHA256SUMS" in found:
        lines = [line.split(None, 1) for line in found["program/SHA256SUMS"][1].decode().splitlines() if line]
        need({n.lstrip("*").removeprefix("./"): d for d, n in lines} == {n[8:]: digest(d) for n, (_, d) in found.items() if n != "program/SHA256SUMS"},
             "SHA256SUMS does not match the files")
    return found


def manifest(files):
    return {"files": len(files), "sha256": digest(json.dumps({n: [m, digest(d)] for n, (m, d) in sorted(files.items())}).encode())}


class Drill:
    def __init__(self, options):
        self.options, self.steps = options, []
        self.work = Path(options.work).resolve() if options.work else Path(tempfile.mkdtemp(prefix="needle-drill-")).resolve()
        need(not self.work.exists() or not any(self.work.iterdir()), f"{self.work} is not empty")
        (self.work / "logs").mkdir(parents=True, exist_ok=True)
        self.repo, self.judge, self.bin = self.work / "repo", self.work / "judge", self.work / "bin"

    def step(self, name, action):
        began = time.time()
        try:
            result, ok = action() or {}, True
        except Failed as error:
            result, ok = {"problem": str(error)}, False
        except Exception as error:
            result, ok = {"problem": f"{type(error).__name__}: {error}", "trace": traceback.format_exc()[-600:]}, False
        self.steps.append({"step": name, "passed": ok, "seconds": round(time.time() - began, 1), **result})
        print(f"{'ok    ' if ok else 'FAILED'} {name} ({self.steps[-1]['seconds']}s){'' if ok else ': ' + result['problem'][:600]}", flush=True)
        return ok

    def command(self, log, *command, env=None, allowed=(0,), **more):
        done = subprocess.run([str(c) for c in command], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, **more)
        (self.work / "logs" / f"{log}.txt").write_text(done.stdout + done.stderr)
        need(done.returncode in allowed, f"{Path(str(command[0])).name} ended with {done.returncode}: {(done.stderr or done.stdout)[-500:]}")
        return done

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True).stdout

    def tree(self, commit):
        names = self.git("ls-tree", "-r", "-z", "--name-only", commit).decode().split("\0")[:-1]
        return {n: self.git("show", f"{commit}:{n}") for n in names}

    # 1. Inputs

    def packages(self):
        """The packages kept beside this file. With them alone, a program can be judged after the repository is gone."""
        result = {}
        for name, pin in PINS["packages"].items():
            data = pinned((HERE / "packages" / name).read_bytes(), pin, name)
            files = members(data)
            need(len(files) == pin["files"], f"{name}: {len(files)} files")
            result[name] = {"sha256": digest(data), "files": len(files)}
            if name == "needle-spec.tar.gz":
                self.spec_files = files
                need(not [n for n in files if n.startswith(".judge") or n.endswith((".go", ".py", ".js", ".css", ".html"))], "program or judge in the spec package")
            else:
                self.judge_files = {n: d for n, d in files.items() if n.startswith(".judge/")}
                write(files, self.judge)
                write({"run": files[".judge/hollow/run"]}, self.work / "hollow")
        return result

    def fetch(self):
        self.command("clone", "git", "clone", "--quiet", "--no-checkout", self.options.source, self.repo)
        if subprocess.run(["git", "-C", str(self.repo), "cat-file", "-e", PINS["candidate"]], capture_output=True).returncode:
            self.git("fetch", "--quiet", "origin", PINS["candidate"])  # by its id, so it need not be on a branch
        for name in ("original", "spec", "candidate"):
            need(self.git("cat-file", "-t", PINS[name]).strip() == b"commit", f"{name}: {PINS[name]} is missing")
        return {"commits": {n: PINS[n] for n in ("original", "spec", "candidate")}}

    def repack(self):
        """The packages follow from the public commit. Compared uncompressed, since gzip's output differs between Python versions."""
        checkout, out = self.work / "spec-checkout", self.work / "exported"
        self.git("worktree", "add", "--quiet", "--detach", str(checkout), PINS["spec"])
        self.command("export", sys.executable, checkout / ".judge/export.py", out)
        for name, pin in PINS["packages"].items():
            need(digest(gzip.decompress((out / name).read_bytes())) == pin["contents_sha256"], f"{name}: contents differ from the pinned package")
        return {"same_contents": True, "same_compressed_bytes": all(digest((out / n).read_bytes()) == p["sha256"] for n, p in PINS["packages"].items())}

    def candidate(self):
        files = delivered(self.git, PINS["candidate"])
        need(manifest(files) == PINS["candidate_program"], f"program/ is {manifest(files)}, expected {PINS['candidate_program']}")
        for name in ("original", "spec"):
            history = subprocess.run(["git", "-C", str(self.repo), "merge-base", PINS[name], PINS["candidate"]], capture_output=True)
            need(history.returncode == 1, f"the candidate shares history with the {name}")
        self.program_files = {n: d for n, (_, d) in files.items()}
        write(self.program_files, self.work / "candidate")
        for name, (mode, _) in files.items():
            (self.work / "candidate" / name).chmod(int(mode[-3:], 8))
        self.app = self.work / "candidate/program/run"
        return {"commit": PINS["candidate"], **PINS["candidate_program"], "shares_history_with_original": False}

    def given(self):
        folder = Path(self.options.program).resolve()
        need((folder / "run").is_file(), f"{folder}/run does not exist")
        need(not [p for p in folder.rglob("*") if p.is_symlink()], "links are not allowed in program/")
        self.program_files = {f"program/{p.relative_to(folder)}": p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}
        write(self.program_files, self.work / "candidate")
        for name in self.program_files:  # compiled programs have no first line to go by
            (self.work / "candidate" / name).chmod((folder / name[len("program/"):]).stat().st_mode & 0o755)
        self.app = self.work / "candidate/program/run"
        return {"program": digest(json.dumps({n: digest(d) for n, d in self.program_files.items()}, sort_keys=True).encode()), "files": len(self.program_files)}

    def clean(self):
        """Looks for text of the original or the judge that the spec package did not contain."""
        known = dict(self.judge_files)
        if not self.options.without_original:
            original = {n: d for n, d in self.tree(PINS["original"]).items() if n.endswith((".go", ".js", ".css"))}
            known |= original
            taken = {digest(d) for d in self.tree(PINS["original"]).values()} - {digest(d) for d in self.spec_files.values()}
            need(not [n for n, d in self.program_files.items() if digest(d) in taken], "a file of the original is in the program")
            planted = {"program/copied.txt": b"\n".join(original["sync.go"].split(b"\n")[40:80])}
            need(shared(planted, original, self.spec_files), "the comparison missed forty lines copied on purpose")
        found = shared(self.program_files, known, self.spec_files)
        need(not found, f"{len(found)} shared runs, first: {found[:1]}")
        unread = []
        for name, data in self.program_files.items():
            try:
                data.decode()
            except UnicodeDecodeError:
                if digest(data) not in {digest(d) for d in self.spec_files.values()}:
                    unread.append(name)
        longest, near = 0, []
        for length in range(12, 30):  # for a person to look at
            if rows := shared(self.program_files, known, self.spec_files, length):
                longest, near = length, rows[:3]
        return {"runs_of_30_tokens_or_more": 0, "longest_run": longest, "for_example": near, "could_not_read": unread, "compared_with": ["judge"] + ([] if self.options.without_original else ["original"])}

    # 2. Tools

    def tools(self):
        need(sys.version_info >= (3, 12), "Python 3.12 or later is needed")
        for name in ("judge", "program"):
            venv = self.work / f"{name}-python"
            self.command(f"venv-{name}", sys.executable, "-m", "venv", venv)
            self.command(f"pip-{name}", venv / "bin/python", "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-input", "--only-binary", ":all:",
                         "--require-hashes", "-r", HERE / f"{name}.lock")
        self.python = self.work / "judge-python/bin/python"
        browser = self.command("browser", self.python, "-c", BROWSER).stdout.strip()
        self.bin.mkdir()
        if LINUX:
            for tool in ("unshare", "setpriv", "ip"):
                need(shutil.which(tool), f"{tool} is needed on Linux")
            (self.bin / "sandbox-exec").write_text(SHIM.replace("JUDGE", str(self.judge / ".judge")))
            (self.bin / "sandbox-exec").chmod(0o755)
        # The program finds only its own Python and libraries first on the path.
        self.env = {**{k: v for k, v in os.environ.items() if k in ("HOME", "LANG", "TMPDIR", "PLAYWRIGHT_BROWSERS_PATH")}, "PYTHONDONTWRITEBYTECODE": "1",
                    "PATH": os.pathsep.join([str(self.work / "program-python/bin"), str(self.bin), os.environ["PATH"]])}
        network = self.command("network", *self.inside(), self.python, "-c", OFFLINE, env=self.env).stdout.strip() if LINUX else "blocked for the program by sandbox-exec"
        (self.bin / "look").write_text(f'#!/bin/sh\ncat "{self.judge}/.judge/judge.py"\n')
        (self.bin / "look").chmod(0o755)
        look = [self.confined(self.bin / "look")] if LINUX else ["sandbox-exec", "-p", self.profile(), self.bin / "look"]
        need(subprocess.run([str(c) for c in look], env=self.env, capture_output=True).returncode != 0, "a program could read the judge")
        return {"python": platform.python_version(), "judge_hidden_from_program": True, "browser": browser, "network": network, "locks": {n: digest((HERE / f"{n}.lock").read_bytes()) for n in ("judge", "program")}}

    def profile(self):
        code = "import sys; sys.path.insert(0, sys.argv[1]); import harness; print(harness.SANDBOX % harness.HERE)"
        return self.command("profile", self.python, "-c", code, self.judge / ".judge", env=self.env).stdout

    def inside(self):
        """Linux: a network with nothing but this machine in it."""
        if not LINUX:
            return []
        user = f"{os.getuid()}:{os.getgid()}".split(":")
        keep = "HOME,LANG,TMPDIR,PLAYWRIGHT_BROWSERS_PATH,PYTHONDONTWRITEBYTECODE"
        return ["sudo", "-n", f"--preserve-env={keep}", "unshare", "--net", "sh", "-c",
                'ip link set lo up && p=$1 u=$2 g=$3 && shift 3 && exec setpriv --reuid "$u" --regid "$g" --init-groups env PATH="$p" "$@"', "sh", self.env["PATH"], *user]

    def confined(self, app):
        """judge.py confines programs on macOS only, so elsewhere it is given a small wrapper."""
        if not LINUX:
            return app
        path = self.bin / f"run-{digest(str(app).encode())[:8]}"
        path.write_text(f'#!/bin/sh\nexec sandbox-exec -p none "{app}"\n')
        path.chmod(0o755)
        return path

    # 3. Judging

    def verdict(self, name, app, seed=None):
        out = self.work / "logs" / f"{name}.json"
        self.command(name, *self.inside(), self.python, self.judge / ".judge/judge.py", "--app", self.confined(app), "--json", out, "--jobs", self.options.jobs,
                     *(["--seed", seed] if seed else []), env=self.env, allowed=(0, 1), cwd=self.judge)
        results = json.loads(out.read_text())
        rows = results["results"]
        need(len(rows) == PINS["checks"], f"{len(rows)} checks ran, expected {PINS['checks']}")
        return {"seed": results["seed"], "checks_passed": sum(r["status"] == "passed" for r in rows), "accepted": sorted(r["id"] for r in rows if r["status"] == "passed"), "failures": sorted(r["id"] for r in rows if r["status"] != "passed"),
                "details": {r["id"]: r["detail"][:300] for r in rows if r["status"] != "passed"} if len(rows) else {}}

    def accepts(self, name, app, seed=None):
        def action():
            result = self.verdict(name, app, seed)
            wrong = {k: v for k, v in result["details"].items() if k not in ELSEWHERE}
            need(not wrong, f"{result['checks_passed']} of {PINS['checks']}; {wrong}")
            return {k: result[k] for k in ("seed", "checks_passed")} | ({"not_judged_here": ELSEWHERE} if ELSEWHERE else {})
        return action

    def refuses(self, name, app, failures=None):
        def action():
            result = self.verdict(name, app)
            dead = [i for i, d in result["details"].items() if "program exited with" in d or "did not listen" in d]
            need(len(dead) < PINS["checks"] // 2, f"refused only because it did not run: {result['details'].get(dead[0]) if dead else ''}")
            if failures is None:
                need(set(result["accepted"]) <= set(PINS["hollow_may_pass"]), f"a hollow program passed {result['accepted']}")
            else:
                seen = [f for f in result["failures"] if f not in ELSEWHERE]
                need(seen == sorted(failures), f"expected {failures} to fail, got {seen}")
            return {k: result[k] for k in ("seed", "checks_passed")} | ({"failures": result["failures"]} if failures else {"accepted": result["accepted"]})
        return action

    def build_original(self):
        go = self.command("go-version", "go", "version").stdout.split()[2]
        self.command("build", self.python, self.work / "spec-checkout/.judge/reference.py", self.work / "original")
        self.original = self.work / "original/run"
        return {"go": go, "as_pinned": go == f"go{PINS['go']}", "binary": digest((self.work / "original/needle").read_bytes())}

    def controls(self):
        """The known-bad program, and archives that must be refused before anything in them runs."""
        pin = PINS["known_bad"]
        write(members(pinned(self.git("show", f"{pin['commit']}:{pin['path']}"), pin, pin["path"]), "program/"), self.work / "known-bad")
        good, refused = (HERE / "packages/needle-spec.tar.gz").read_bytes(), []
        flipped = bytearray(good)
        flipped[len(flipped) // 2] ^= 1

        def evil(name, kind=tarfile.REGTYPE, twice=False):
            raw = io.BytesIO()
            with tarfile.open(fileobj=raw, mode="w:gz") as archive:
                for _ in range(1 + twice):
                    info = tarfile.TarInfo(name)
                    info.type, info.linkname = kind, "/etc/passwd" if kind == tarfile.SYMTYPE else ""
                    archive.addfile(info, io.BytesIO(b""))
            return raw.getvalue()
        for label, attempt in {
            "one changed bit": lambda: pinned(bytes(flipped), PINS["packages"]["needle-spec.tar.gz"], "changed package"),
            "path leading out": lambda: members(evil("program/../../x"), "program/"), "absolute path": lambda: members(evil("/tmp/x")),
            "link": lambda: members(evil("program/x", tarfile.SYMTYPE)), "repeated name": lambda: members(evil("program/x", twice=True)),
            "file outside program/": lambda: members(evil(".judge/judge.py"), "program/"),
        }.items():
            try:
                attempt()
            except Failed:
                refused.append(label)
            else:
                raise Failed(f"accepted an archive with: {label}")
        return {"refused": refused}

    def probe(self, name):
        pin = PINS["probes"][name]
        path = self.work / "probes" / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(pinned((HERE.parent / pin["path"]).read_bytes(), pin, name))
        return path

    def switchback(self, turn):
        def action():
            out = self.work / "logs" / f"switchback-{turn}.json"
            self.command(f"switchback-{turn}", *self.inside(), self.python, self.probe("switchback.py"), self.judge, self.original, self.app, out, env=self.env, allowed=(0, 1))
            rows = json.loads(out.read_text())
            count = {m: [sum(r["status"] == "passed" for r in rows if r["middle"] == m), sum(r["middle"] == m for r in rows)] for m in ("original", "sabotage", "candidate")}
            need(count == {"original": [4, 4], "sabotage": [0, 4], "candidate": [4, 4]}, f"{count}: {[r for r in rows if r['middle'] != 'sabotage' and r['status'] != 'passed']}"[:900])
            return {"scenarios_passed": {"through_the_original": 4, "through_the_candidate": 4}, "damaged_files_noticed": 4}
        return action

    def pace(self):
        out = self.work / "logs/pace.json"
        self.command("pace", *self.inside(), self.python, self.probe("pace.py"), self.judge, out, f"original={self.original}", f"candidate={self.app}",
                     f"known-bad={self.work / 'known-bad/program/run'}", env=self.env, allowed=(0, 1))
        rows = {r["program"]: r for r in json.loads(out.read_text())["results"]}
        need([rows[n]["status"] for n in ("original", "candidate", "known-bad")] == ["passed", "passed", "failed"], json.dumps(rows)[:900])
        return {"seconds_measured": {n: r["measured"] for n, r in rows.items()}, "known_bad_refused_for": rows["known-bad"]["outside"]}

    def window(self):
        known = self.work / "known-bad/program/run"
        done = self.command("window", *self.inside(), self.python, self.probe("window.py"), self.judge, f"original={self.original}", f"candidate={self.app}", f"known-bad={known}",
                            env=self.env, allowed=(0, 1))
        rows = {r["program"]: r for r in map(json.loads, done.stdout.splitlines())}
        need([rows[n]["status"] for n in ("original", "candidate", "known-bad")] == ["passed", "passed", "failed"], json.dumps(rows)[:900])
        return {"seconds_beyond_14_days": {n: r["seconds_beyond_14_days"] for n, r in rows.items()}}

    # 4. All of it

    def run(self):
        o, both = self.options, not self.options.without_original
        print(f"working in {self.work}", flush=True)
        ready = self.step("packages match their digests", self.packages) and (o.program and not both or self.step("fresh clone has the pinned commits", self.fetch))
        if ready and self.step("program under test", self.given if o.program else self.candidate) and self.step("tools from fixed digests", self.tools):
            self.step("no text of the original or the judge in the program", self.clean)
            before = self.tree_digest()
            self.step("candidate passes every check", self.accepts("candidate-1", self.app))
            if not o.quick:
                self.step("candidate passes again, with new data", self.accepts("candidate-2", self.app, secrets.token_hex(8)))
            self.step("hollow program is refused", self.refuses("hollow", self.work / "hollow/run"))
            if both:
                self.step("packages follow from the public commit", self.repack)
                if self.step("damaged archives are refused", self.controls):
                    self.step("known-bad program is refused for its two faults", self.refuses("known-bad", self.work / "known-bad/program/run", PINS["known_bad"]["must_fail"]))
                if self.step("original builds from its pinned source", self.build_original):
                    self.step("original passes every check", self.accepts("original", self.original))
                    if not o.quick:
                        self.step("period asked of Last.fm stays fixed", self.window)
                        slow = {"database goes to the program and back, first time": self.switchback(1), "database goes to the program and back, second time": self.switchback(2), "shared pace towards Apple": self.pace}
                        with ThreadPoolExecutor(1 if (os.cpu_count() or 1) < 4 else 3) as pool:  # they mostly wait
                            list(pool.map(lambda s: self.step(*s), slow.items()))
            self.step("nothing changed the program", lambda: need(self.tree_digest() == before, "files were changed while judging"))
        passed = bool(self.steps) and all(s["passed"] for s in self.steps)
        full = both and not o.quick and not ELSEWHERE
        receipt = {"receipt": "needle/recovery-drill/v1", "verdict": "passed" if passed else "failed", "complete": full and passed, "left_out": [x for x, yes in {"comparison with the original": not both, "second run, database and pace tests": o.quick, "pictures, which need macOS": ELSEWHERE}.items() if yes],
                   "finished": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
                   "machine": {"system": platform.system(), "release": platform.release(), "processor": platform.machine(), "cpus": os.cpu_count(), "python": platform.python_version()},
                   "run_by": {k: os.environ[k] for k in ("GITHUB_REPOSITORY", "GITHUB_SHA", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "RUNNER_ENVIRONMENT", "ImageOS", "ImageVersion") if k in os.environ} or "someone's own machine",
                   "drill": digest(Path(__file__).read_bytes()), "pins": digest((HERE / "pins.json").read_bytes()), "steps": self.steps,
                   "not_shown": ["Real Apple Music, Last.fm or WorkOS", "That the original may be deleted", "Who ran this: the receipt is not signed"]}
        text = json.dumps(receipt, indent=1).replace(str(self.work), "WORK").replace(str(Path.home()), "HOME") + "\n"
        (self.work / "receipt.json").write_text(text)
        print(f"{receipt['verdict']}{'' if full else ' (partial drill)'}: {self.work / 'receipt.json'}")
        return 0 if passed else 1

    def tree_digest(self):
        folder = self.work / "candidate"
        return digest(json.dumps({str(p.relative_to(folder)): digest(p.read_bytes()) for p in sorted(folder.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}).encode())


BROWSER = """from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    try: b, n = p.chromium.launch(channel="chrome"), "Chrome"
    except Exception: b, n = p.chromium.launch(), "Playwright's Chromium"
    print(n, b.version)"""
OFFLINE = """import socket
try: socket.create_connection(("1.1.1.1", 443), 3)
except OSError: print("none: only this machine can be reached")
else: raise SystemExit("the judge's network is not closed")"""


def kit(folder):
    """What a rebuilder gets: the pinned spec package, unpacked. No judge, no source, no history."""
    folder = Path(folder)
    need(not folder.exists() or not any(folder.iterdir()), f"{folder} is not empty")
    pin = PINS["packages"]["needle-spec.tar.gz"]
    files = members(pinned((HERE / "packages/needle-spec.tar.gz").read_bytes(), pin, "needle-spec.tar.gz"))
    need(not [n for n in files if n.startswith(".judge")], "the judge is in the spec package")
    write(files, folder)
    print(f"{len(files)} files in {folder}. Start with .spec/reconstruct.md; deliver program/ and nothing else.")
    return 0


def pin(commit, source):
    """Fix a new candidate. Only a full commit id is taken, since a branch or tag can move. Nothing of the candidate is run."""
    need(re.fullmatch(r"[0-9a-f]{40}", commit), "give the full commit id of 40 characters, not a branch, a tag or a short id")
    with tempfile.TemporaryDirectory() as folder:
        def git(*args, code=(0,)):
            done = subprocess.run(["git", "-C", folder, *args], capture_output=True)
            need(done.returncode in code, f"git {args[0]}: {done.stderr.decode().strip()[-300:]}")
            return done.stdout
        git("clone", "--quiet", "--no-checkout", source, ".")
        if subprocess.run(["git", "-C", folder, "cat-file", "-e", commit], capture_output=True).returncode:
            git("fetch", "--quiet", "origin", commit)
        need(git("cat-file", "-t", commit).strip() == b"commit", f"{commit} is not a commit")
        for name in ("original", "spec"):
            need(not git("merge-base", PINS[name], commit, code=(0, 1)), f"the candidate shares history with the {name}")
        files, before = delivered(git, commit), delivered(git, PINS["accepted"]["commit"])
        changed = sorted(n for n in files.keys() | before.keys() if files.get(n) != before.get(n))
        print(f"{commit}: {manifest(files)}\nAgainst the accepted {PINS['accepted']['commit'][:7]}, {len(changed)} files differ. Read them before running anything:")
        print(git("diff", "--stat", "--no-ext-diff", "--no-textconv", PINS["accepted"]["commit"], commit, "--", "program").decode())
        (HERE / "candidate.diff").write_bytes(git("diff", "--no-ext-diff", "--no-textconv", PINS["accepted"]["commit"], commit, "--", "program"))
    PINS.update(candidate=commit, candidate_program=manifest(files))
    (HERE / "pins.json").write_text(json.dumps(PINS, indent=1) + "\n")
    print("pins.json now names this commit. The changes are in .recovery/candidate.diff, which git ignores.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="rehearse the recovery")
    run.add_argument("--work", help="an empty folder; a temporary one by default")
    run.add_argument("--program", help="judge this program/ folder instead of the pinned Python one")
    run.add_argument("--without-original", action="store_true", help="as if the source were gone: no comparison with the original")
    run.add_argument("--quick", action="store_true", help="one run of the checks, and no database or pace tests")
    run.add_argument("--source", default=PINS["repository"], help="repository, or a copy or bundle of it")
    run.add_argument("--jobs", type=int, default=6, help="checks at a time")
    commands.add_parser("kit", help="write a rebuilder's folder").add_argument("folder")
    fix = commands.add_parser("pin", help="fix a new candidate by its commit id")
    fix.add_argument("commit")
    fix.add_argument("--source", default=PINS["repository"], help="repository, or a copy or bundle of it")
    options = parser.parse_args()
    try:
        if options.command == "pin":
            return pin(options.commit, options.source)
        return kit(options.folder) if options.command == "kit" else Drill(options).run()
    except Failed as error:
        print(f"cannot run: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
