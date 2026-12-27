"""Runs the program under test from the outside: its command, its port, its data folder."""

import base64
import http.client
import json
import os
import random
import re
import secrets
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from zoneinfo import ZoneInfo

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from providers import Providers, b64, unb64

HERE = Path(__file__).resolve().parent
DAY = 86400
FORTNIGHT = 14 * DAY
ZONE = "Asia/Kolkata"  # No daylight saving, and never the machine's own zone by accident of UTC.


class Failure(AssertionError):
    pass


def expect(condition, message):
    if not condition:
        raise Failure(message)


def now():
    return int(time.time())


# Made-up listening data. The seed changes every name, number and duration.

class Fixtures:
    FIRST = ("Amber Brass Cedar Copper Cobalt Distant Ember Fern Gentle Hollow Indigo Juniper Kindled "
             "Lantern Marble Nickel Opal Paper Quiet Russet Silver Tidal Umber Velvet Willow").split()
    SECOND = ("Archive Bicycle Compass Doorway Engine Ferry Gazette Harbour Inkwell Jetty Kettle Ladder "
              "Meridian Notebook Orchard Parade Quarry Railway Sundial Teacup Umbrella Viaduct").split()

    def __init__(self, seed):
        self.random = random.Random(seed)
        self.used = set()

    def name(self):
        while True:
            text = f"{self.random.choice(self.FIRST)} {self.random.choice(self.SECOND)} {self.random.randint(2, 99)}"
            if text not in self.used:
                self.used.add(text)
                return text

    def song(self, seconds=None, **extra):
        return {"ID": str(self.random.randrange(10**9, 10**10)), "Title": self.name(),
                "Artist": "The " + self.name(), "Album": self.name() + " LP",
                "Seconds": seconds or self.random.randrange(180, 239, 2), "Art": "", **extra}

    def songs(self, count, **extra):
        return [self.song(**extra) for _ in range(count)]


def play(song, **state):
    """A stored play, with every field the storage contract names."""
    row = {"Before": 0, "First": 0, "Replaced": 0, "Batch": 0, "Decision": "", "Dismissed": False,
           "Key": secrets.token_hex(10), "Status": "", "Time": 0, "Done": False}
    row.update({k: v for k, v in song.items() if k != "RawArt"})
    row.update(state)
    return row


# A small HTML reader, so that checks look for meaning rather than exact markup.

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}


class Node:
    def __init__(self, tag, attrs=(), parent=None):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []

    def walk(self):
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.walk()

    def all(self, tag=None, **attrs):
        return [n for n in self.walk() if (tag is None or n.tag == tag)
                and all(n.attrs.get(k.replace("_", "-")) == v for k, v in attrs.items())]

    @property
    def text(self):
        parts = []

        def visit(node):
            for child in node.children:
                if isinstance(child, str):
                    parts.append(child)
                elif child.tag not in ("script", "style", "noscript", "title"):
                    inline = child.tag in ("a", "em", "strong", "i", "b", "small", "time")
                    parts.append("" if inline else " ")
                    visit(child)
                    parts.append("" if inline else " ")

        visit(self)
        return re.sub(r"\s+", " ", "".join(parts)).strip()


class Page(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.source, self.root = source, Node("#root")
        self.at = self.root
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in ("tr", "td", "th", "li", "p") and self.at.tag == tag:
            self.at = self.at.parent
        node = Node(tag, [(k, v if v is not None else "") for k, v in attrs], self.at)
        self.at.children.append(node)
        if tag not in VOID:
            self.at = node

    def handle_startendtag(self, tag, attrs):
        self.at.children.append(Node(tag, [(k, v or "") for k, v in attrs], self.at))

    def handle_endtag(self, tag):
        node = self.at
        while node and node.tag != tag:
            node = node.parent
        if node and node.parent:
            self.at = node.parent

    def handle_data(self, data):
        self.at.children.append(data)

    @property
    def text(self):
        return self.root.text

    def heading(self):
        found = self.root.all("h1")
        expect(len(found) == 1, f"{len(found)} main headings, expected 1")
        return found[0].text

    def button(self, name):
        return next((b for b in self.root.all("button") if b.text == name), None)

    def link(self, name):
        return next((a for a in self.root.all("a") if a.text == name), None)

    def table(self, label):
        return next((t for t in self.root.all("table") if t.attrs.get("aria-label") == label), None)

    def rows(self, label):
        table = self.table(label)
        return [r for r in table.all("tr") if r.all("td")] if table else []

    def row(self, label, title):
        found = [r for r in self.rows(label) if title in r.text]
        expect(len(found) == 1, f"{len(found)} rows for {title!r} in {label!r}, expected 1")
        return found[0]

    def shows(self, text):
        expect(text in self.text, f"page does not show {text!r}; it shows: {self.text[:600]!r}")

    def lacks(self, text):
        expect(text not in self.source, f"page contains {text!r}")


class Reply:
    def __init__(self, status, headers, body):
        self.status, self.headers, self.body = status, headers, body
        self.location = headers.get("Location")

    @property
    def page(self):
        return Page(self.body.decode())

    def cookies(self):
        return {c.split("=", 1)[0]: c for c in self.headers.get_all("Set-Cookie") or []}


class Client:
    """A plain HTTP client with its own cookies. It never follows redirects."""

    def __init__(self, port, origin):
        self.port, self.origin, self.jar = port, origin, {}

    def send(self, method, path, body=None, headers=None, keep=True):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        head = {"Host": urlsplit(self.origin).netloc}
        if self.jar:
            head["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.jar.items())
        head.update(headers or {})
        connection.request(method, path, body, head)
        response = connection.getresponse()
        reply = Reply(response.status, response.headers, response.read())
        connection.close()
        for name, line in reply.cookies().items() if keep else ():
            value = line.split(";", 1)[0].split("=", 1)[1]
            if re.search(r"max-age=(0|-\d+)", line, re.I) or not value:
                self.jar.pop(name, None)
            else:
                self.jar[name] = value
        return reply

    def get(self, path, **kw):
        return self.send("GET", path, **kw)

    def post(self, path="/action", origin=True, **fields):
        head = {"Content-Type": "application/x-www-form-urlencoded"}
        if origin:
            head["Origin"] = self.origin if origin is True else origin
        fields = {k.replace("__", "-"): v for k, v in fields.items()}
        return self.send("POST", path, urlencode(fields, doseq=True), head)

    def page(self, path):
        reply = self.get(path)
        expect(reply.status == 200, f"GET {path} gave {reply.status}")
        return reply.page


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


SANDBOX = """(version 1)(allow default)
(deny network*)
(allow network-bind (local ip "localhost:*"))
(allow network-inbound (local ip "localhost:*"))
(allow network-outbound (remote ip "localhost:*"))
(allow network-outbound (literal "/private/var/run/syslog"))
(deny file-read* (subpath "%s"))"""


class World:
    """One running program, its data folder and the services it can see."""

    def __init__(self, options, name):
        self.options, self.name = options, name
        self.folder = Path(tempfile.mkdtemp(prefix="needle-judge-"))
        self.fix = Fixtures(f"{options.seed}/{name}")
        self.secret = secrets.token_bytes(32)
        key = ec.generate_private_key(ec.SECP256R1())
        self.pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                     serialization.NoEncryption()).decode()
        self.config = {"apple_public": key.public_key(), "apple_key_id": "KEY" + secrets.token_hex(3),
                       "apple_team_id": "TEAM" + secrets.token_hex(3), "last_key": secrets.token_hex(16),
                       "last_secret": secrets.token_hex(16), "workos_id": "client_" + secrets.token_hex(6),
                       "workos_key": "wk_" + secrets.token_hex(12)}
        self.providers = Providers(options.server_pem, self.config)
        self.port = free_port()
        self.origin = f"http://localhost:{self.port}"
        self.data = self.folder / "data"
        self.cwd = self.folder / "cwd"
        self.cwd.mkdir()
        self.log = open(self.folder / "log", "w+b")
        self.process = None
        self.env = {
            "APP_URL": self.origin, "LISTEN_ADDR": f"127.0.0.1:{self.port}", "DATA_DIR": str(self.data),
            "TZ": ZONE, "SECRET": base64.b64encode(self.secret).decode(),
            "WORKOS_CLIENT_ID": self.config["workos_id"], "WORKOS_API_KEY": self.config["workos_key"],
            "APPLE_TEAM_ID": self.config["apple_team_id"], "APPLE_KEY_ID": self.config["apple_key_id"],
            "APPLE_PRIVATE_KEY": self.pem.replace("\n", "\\n"), "LASTFM_KEY": self.config["last_key"],
            "LASTFM_SECRET": self.config["last_secret"], "APPLE_REQUESTS_PER_SECOND": "50",
        }

    def __enter__(self):
        return self

    def __exit__(self, kind, error, trace):
        self.stop()
        self.providers.close()
        self.log.close()
        if kind is None or not self.options.keep:
            shutil.rmtree(self.folder, ignore_errors=True)

    def base_env(self):
        proxy = f"http://127.0.0.1:{self.providers.port}"
        ca = str(self.options.ca_pem)
        home = self.folder / "home"
        home.mkdir(exist_ok=True)
        return {
            "PATH": os.environ["PATH"], "HOME": str(home), "TMPDIR": str(self.folder), "LANG": "C.UTF-8",
            "HTTPS_PROXY": proxy, "https_proxy": proxy, "HTTP_PROXY": proxy, "http_proxy": proxy,
            "NO_PROXY": "localhost,127.0.0.1", "no_proxy": "localhost,127.0.0.1",
            # Different runtimes read different names for the same two settings.
            "SSL_CERT_FILE": ca, "REQUESTS_CA_BUNDLE": ca, "NODE_EXTRA_CA_CERTS": ca, "NODE_USE_ENV_PROXY": "1",
        }

    def command(self):
        command = [str(self.options.app)]
        if self.options.sandbox:
            command = ["sandbox-exec", "-p", SANDBOX % HERE, *command]
        return command

    def launch(self, **env):
        settings = {k: v for k, v in {**self.env, **env}.items() if v is not None}
        self.process = subprocess.Popen(self.command(), cwd=self.cwd, env={**self.base_env(), **settings},
                                        stdin=subprocess.DEVNULL, stdout=self.log, stderr=subprocess.STDOUT,
                                        start_new_session=True)
        return self.process

    def start(self, **env):
        process = self.launch(**env)
        deadline = time.time() + 20
        while time.time() < deadline:
            if process.poll() is not None:
                raise Failure(f"program exited with {process.returncode}: {self.output()[-800:]}")
            try:
                socket.create_connection(("127.0.0.1", self.port), 0.5).close()
                return self
            except OSError:
                time.sleep(0.03)
        raise Failure("program did not listen within 20 seconds")

    def stop(self):
        if self.process and self.process.poll() is None:
            os.killpg(self.process.pid, signal.SIGTERM)
            try:
                self.process.wait(12)
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid, signal.SIGKILL)
                self.process.wait()
                return None
        return self.process.returncode if self.process else None

    def output(self):
        self.log.flush()
        return (self.folder / "log").read_text(errors="replace")

    def client(self):
        return Client(self.port, self.origin)

    # Storage, exactly as .spec/storage.md describes it.

    def seal(self, scope, text):
        nonce = secrets.token_bytes(12)
        return b64(nonce + AESGCM(self.secret).encrypt(nonce, text.encode(), scope.encode()))

    def unseal(self, scope, value):
        raw = unb64(value)
        return AESGCM(self.secret).decrypt(raw[:12], raw[12:], scope.encode()).decode()

    def connect_db(self):
        self.data.mkdir(mode=0o700, exist_ok=True)
        return sqlite3.connect(self.data / "needle.sqlite", timeout=10)

    def seed(self, uid="user_one", due=None, linked=True, library=(), **state):
        """Store a listener as an earlier version of the program would have left it."""
        t = now()
        account = {"LocalScan": False, "PublishNowPlaying": False, "Apple": "", "Last": "", "Username": "",
                   "Checked": t - 60, "Activity": t - 60, "Total": 0, "Paused": False, "Issue": "", "Head": None,
                   "Window": None, "Recent": None, "Pending": None, "Ledger": None, "LastPoll": 0}
        token, name = "apple-token-" + uid, "listener_" + uid
        if linked:
            account.update(Apple=self.seal(uid + "/apple", token), Last=self.seal(uid + "/last", "sk-" + uid),
                           Username=name)
        self.providers.library[token] = list(library)
        self.providers.sessions["web-" + uid] = (name, "sk-" + uid)
        self.providers.people["code-" + uid] = (uid, "session_" + uid)
        if state.get("Pending"):
            account["Checked"] = t - 200  # queued plays are retried after two minutes
        account.update(state)
        if account["Head"] is None and account["Window"]:
            account["Head"] = [p["ID"] for p in account["Window"][:30]]
        db = self.connect_db()
        db.executescript("""PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS listeners(id TEXT PRIMARY KEY, due INTEGER NOT NULL, payload BLOB NOT NULL);
            CREATE INDEX IF NOT EXISTS next_check ON listeners(due);""")
        db.execute("INSERT OR REPLACE INTO listeners VALUES(?,?,?)",
                   (uid, t + 9999 if due is None else due, json.dumps(account).encode()))
        db.commit()
        db.close()
        return account

    def stored(self, uid="user_one"):
        db = self.connect_db()
        try:
            row = db.execute("SELECT payload, due FROM listeners WHERE id=?", (uid,)).fetchone()
        except sqlite3.OperationalError:
            return None
        finally:
            db.close()
        if row is None:
            return None
        # The storage contract lets a program leave out what is empty, zero or false.
        account = {"Head": None, "Window": [], "Recent": [], "Pending": [], "Ledger": [], "Issue": "", "Total": 0,
                   "Checked": 0, "Apple": "", "Last": ""}
        account.update({k: v for k, v in json.loads(row[0]).items() if v is not None or k == "Head"})
        for p in account["Window"] + account["Pending"]:
            for name, empty in {"Time": 0, "First": 0, "Decision": "", "Status": "", "Done": False}.items():
                p.setdefault(name, empty)
        account["due"] = row[1]
        return account

    def login(self, uid="user_one"):
        self.providers.people.setdefault("code-" + uid, (uid, "session_" + uid))
        client = self.client()
        reply = client.get("/api/login")
        expect(reply.status == 303, f"sign-in gave {reply.status}")
        state = parse_qs(urlsplit(reply.location).query)["state"][0]
        reply = client.get("/api/callback?" + urlencode({"code": "code-" + uid, "state": state}))
        expect(reply.location == "/", f"sign-in returned to {reply.location}")
        return client

    def wait(self, condition, seconds=8, what="expected change"):
        deadline = time.time() + seconds
        while True:
            if value := condition():
                return value
            if time.time() > deadline:
                raise Failure(f"no {what} within {seconds}s; provider calls: {self.providers.calls}; "
                              f"log: {self.output()[-300:]}")
            time.sleep(0.05)

    def clean(self):
        expect(not self.providers.problems, f"provider contract broken: {self.providers.problems[:3]}")

    def local(self, stamp, today=True):
        """How a time reads on a page, in the server's zone."""
        import datetime
        d = datetime.datetime.fromtimestamp(stamp, ZoneInfo(ZONE))
        clock = f"{d.hour % 12 or 12}:{d.minute:02} {'AM' if d.hour < 12 else 'PM'}"
        if today and d.date() == datetime.datetime.now(ZoneInfo(ZONE)).date():
            return clock
        return f"{d.strftime('%b')} {d.day}, {clock}"


def running_on_mac():
    return sys.platform == "darwin"
