"""Stand-ins for Apple Music, Last.fm and WorkOS, reached through an intercepting proxy.

The program under test is only told to use a proxy and to trust one throwaway certificate.
Every request it makes is recorded, and requests to any other host are refused.
Nothing here ever contacts a real service.
"""

import base64
import datetime
import hashlib
import json
import socket
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils
from cryptography.x509.oid import NameOID

APPLE, LAST, WORKOS = "api.music.apple.com", "ws.audioscrobbler.com", "api.workos.com"
HOSTS = (APPLE, LAST, WORKOS)


def unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_certificates(folder):
    """A certificate authority that exists only for this run, and one server certificate."""
    now = datetime.datetime.now(datetime.timezone.utc)
    span = dict(before=now - datetime.timedelta(days=1), after=now + datetime.timedelta(days=2))

    def build(name, issuer, key, signer, extensions):
        builder = (
            x509.CertificateBuilder().subject_name(name).issuer_name(issuer)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(span["before"]).not_valid_after(span["after"])
        )
        for extension, critical in extensions:
            builder = builder.add_extension(extension, critical)
        return builder.sign(signer, hashes.SHA256())

    ca_key, key = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Throwaway judge CA")])
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "judge")])
    usage = dict.fromkeys(("content_commitment", "key_encipherment", "data_encipherment",
                           "key_agreement", "encipher_only", "decipher_only"), False)
    ca = build(ca_name, ca_name, ca_key, ca_key, [
        (x509.BasicConstraints(ca=True, path_length=None), True),
        (x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True, **usage), True),
        (x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), False),
    ])
    leaf = build(name, ca_name, key, ca_key, [
        (x509.SubjectAlternativeName([x509.DNSName(h) for h in HOSTS]), False),
        (x509.BasicConstraints(ca=False, path_length=None), True),
        (x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), False),
        (x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), False),
    ])
    pem = serialization.Encoding.PEM
    (folder / "ca.pem").write_bytes(ca.public_bytes(pem))
    (folder / "server.pem").write_bytes(leaf.public_bytes(pem) + key.private_bytes(
        pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return folder / "ca.pem", folder / "server.pem"


class Call:
    """One request that reached a provider."""

    def __init__(self, host, method, path, query, headers, form, body):
        self.host, self.method, self.path, self.query = host, method, path, query
        self.headers, self.form, self.body, self.at = headers, form, body, time.time()

    @property
    def name(self):
        return self.form.get("method", self.path) if self.host == LAST else self.host

    def __repr__(self):
        return f"{self.name} {self.query or self.form}"


class Providers:
    """The state of the three services as one program under test sees them."""

    def __init__(self, server_pem, config):
        self.config = config
        self.library = {}  # Apple user token -> tracks, newest first
        self.history = {}  # Last.fm user name -> [{artist, title, time}]
        self.live = {}  # Last.fm user name -> now-playing item or None
        self.sessions = {}  # Last.fm web token -> (user name, session key)
        self.people = {}  # WorkOS code -> (user id, session id)
        self.calls, self.problems, self.faults = [], [], {}
        self.lock = threading.RLock()
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(server_pem)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self.handler())
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    # Faults: name -> list of functions(call) -> (status, headers, body), "drop" or None (normal).
    def fault(self, name, action, times=1):
        with self.lock:
            self.faults.setdefault(name, []).extend([action] * times)

    def to(self, name):
        with self.lock:
            return [c for c in self.calls if c.name == name]

    def handler(providers):
        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            host = None
            timeout = 60

            def log_message(self, *args):
                pass

            def do_CONNECT(self):
                host, _, port = self.path.rpartition(":")
                if host not in HOSTS or port != "443":
                    providers.problems.append(f"tried to reach {self.path}")
                    self.send_error(403)
                    return
                self.send_response_only(200, "Connection established")
                self.end_headers()
                self.wfile.flush()
                try:
                    self.connection = providers.context.wrap_socket(self.connection, server_side=True)
                except (ssl.SSLError, OSError) as error:
                    providers.problems.append(f"TLS to {host} failed: {error}")
                    self.close_connection = True
                    return
                self.rfile = self.connection.makefile("rb", -1)
                self.wfile = self.connection.makefile("wb", 0)
                self.host, self.close_connection = host, False
                while not self.close_connection:
                    self.handle_one_request()
                try:
                    self.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                self.connection.close()

            def do_GET(self):
                if self.host is None:
                    providers.problems.append(f"plain HTTP request to {self.path}")
                    self.send_error(403)
                    return
                body = self.read_body()
                url = urlsplit(self.path)
                form = {}
                if "form-urlencoded" in self.headers.get("Content-Type", ""):
                    form = dict(parse_qsl(body.decode(), keep_blank_values=True))
                call = Call(self.host, self.command, url.path,
                            dict(parse_qsl(url.query, keep_blank_values=True)),
                            self.headers, form, body)
                try:
                    answer = providers.answer(call)
                except Exception as error:
                    providers.problems.append(f"{call!r}: {error!r}")
                    answer = 500, {}, b"{}"
                if answer == "drop":
                    self.close_connection = True
                    return
                status, headers, data = answer
                if not isinstance(data, bytes):
                    data = json.dumps(data).encode()
                self.send_response_only(status)
                for key, value in {"Content-Type": "application/json", **headers}.items():
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_POST = do_PUT = do_DELETE = do_GET

            def read_body(self):
                if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
                    data = b""
                    while size := int(self.rfile.readline().split(b";")[0], 16):
                        data += self.rfile.read(size)
                        self.rfile.readline()
                    self.rfile.readline()
                    return data
                return self.rfile.read(int(self.headers.get("Content-Length") or 0))

        return Handler

    def answer(self, call):
        with self.lock:
            self.calls.append(call)
            queue = self.faults.get(call.name)
            action = queue.pop(0) if queue else None
        if action is not None:
            result = action(call) if callable(action) else action
            if result is not None:
                return result
        with self.lock:
            return {APPLE: self.apple, LAST: self.last, WORKOS: self.workos}[call.host](call)

    # Apple Music

    def check_developer_token(self, token, origin=None):
        """Verify the ES256 token as Apple would. Returns the claims."""
        head, claims, signature = token.split(".")
        raw = unb64(signature)
        assert len(raw) == 64, "signature is not the 64-byte JOSE form"
        der = utils.encode_dss_signature(
            int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
        try:
            self.config["apple_public"].verify(
                der, f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256()))
        except InvalidSignature:
            raise AssertionError("developer token signature does not verify") from None
        head, claims = json.loads(unb64(head)), json.loads(unb64(claims))
        assert head["alg"] == "ES256" and head["kid"] == self.config["apple_key_id"], head
        assert claims["iss"] == self.config["apple_team_id"], claims
        assert claims["iat"] <= time.time() + 1 < claims["exp"] <= claims["iat"] + 3601, claims
        if origin:
            assert claims.get("origin") == [origin], claims
        return claims

    def apple(self, call):
        if call.method != "GET" or call.path != "/v1/me/recent/played/tracks":
            self.problems.append(f"unexpected Apple request {call.method} {call.path}")
            return 404, {}, {}
        scheme, _, token = call.headers.get("Authorization", "").partition(" ")
        try:
            assert scheme == "Bearer", "no bearer token"
            self.check_developer_token(token)
        except Exception as error:
            self.problems.append(f"Apple developer token: {error}")
            return 401, {}, {}
        if call.query.get("types") != "songs" or call.query.get("limit") != "30":
            self.problems.append(f"Apple query {call.query}")
        rows = self.library.get(call.headers.get("Music-User-Token"))
        if rows is None:
            return 403, {}, {"errors": [{"status": "403"}]}
        start = int(call.query.get("offset") or 0)
        result = {"data": [self.apple_song(p) for p in rows[start:start + 30]]}
        if start + 30 < len(rows):
            result["next"] = f"/v1/me/recent/played/tracks?offset={start + 30}"
        return 200, {}, result

    @staticmethod
    def apple_song(p):
        return {"id": p["ID"], "type": "songs", "attributes": {
            "name": p["Title"], "artistName": p["Artist"], "albumName": p["Album"],
            "durationInMillis": p["Seconds"] * 1000 + 499,
            "artwork": {"url": p.get("RawArt", ""), "width": 3000, "height": 3000}}}

    # Last.fm

    def last(self, call):
        form = dict(call.form)
        signature, _ = form.pop("api_sig", None), form.pop("format", None)
        text = "".join(k + form[k] for k in sorted(form)) + self.config["last_secret"]
        if (call.method != "POST" or call.path != "/2.0/" or call.form.get("format") != "json"
                or signature != hashlib.md5(text.encode()).hexdigest()
                or form.get("api_key") != self.config["last_key"]):
            self.problems.append(f"badly formed or signed Last.fm request: {call!r}")
            return 200, {}, {"error": 13, "message": "Invalid method signature supplied"}
        method = form["method"]
        if method == "auth.getSession":
            if form.get("token") not in self.sessions:
                return 403, {}, {"error": 4, "message": "Invalid token"}
            name, key = self.sessions[form["token"]]
            return 200, {}, {"session": {"name": name, "key": key, "subscriber": 0}}
        name = next((n for n, k in self.sessions.values() if k == form.get("sk")), None)
        if name is None:
            return 403, {}, {"error": 9, "message": "Invalid session key"}
        if method == "user.getRecentTracks":
            return self.recent(form)
        if method == "track.scrobble":
            return self.scrobble(name, form)
        if method == "track.updateNowPlaying":
            return 200, {}, {"nowplaying": {"ignoredMessage": {"code": "0", "#text": ""}}}
        self.problems.append(f"unexpected Last.fm method {method}")
        return 400, {}, {"error": 3}

    def recent(self, form):
        name = form["user"]
        rows = sorted(self.history.get(name, []), key=lambda r: -r["time"])
        low, high = int(form.get("from", 0)), int(form.get("to", 1 << 40))
        rows = [r for r in rows if low <= r["time"] <= high]
        limit, page = int(form.get("limit", 50)), int(form.get("page", 1))
        pages = -(-len(rows) // limit)
        items = [{"name": r["title"], "artist": {"#text": r["artist"], "mbid": ""},
                  "album": {"#text": r.get("album", "")}, "image": [],
                  "date": {"uts": str(r["time"]), "#text": "x"}}
                 for r in rows[(page - 1) * limit:page * limit]]
        if live := self.live.get(name):
            items.insert(0, {**live, "@attr": {"nowplaying": "true"}})
        return 200, {}, {"recenttracks": {"track": items, "@attr": {
            "user": name, "page": str(page), "perPage": str(limit),
            "totalPages": str(pages), "total": str(len(rows))}}}

    @staticmethod
    def batch(form):
        rows = []
        while f"track[{len(rows)}]" in form:
            i = len(rows)
            rows.append({key: form.get(f"{key}[{i}]")
                         for key in ("artist", "track", "album", "duration", "timestamp")})
        return rows

    def scrobble(self, name, form):
        rows = self.batch(form)
        if not rows or len(rows) > 50 or any(not r["artist"] or not r["timestamp"] for r in rows):
            self.problems.append(f"bad scrobble batch of {len(rows)}")
            return 400, {}, {"error": 6}
        for r in rows:
            self.history.setdefault(name, []).append(
                {"artist": r["artist"], "title": r["track"], "time": int(r["timestamp"])})
        items = [{"ignoredMessage": {"code": "0", "#text": ""}} for _ in rows]
        return 200, {}, {"scrobbles": {"scrobble": items[0] if len(items) == 1 else items,
                                       "@attr": {"accepted": len(rows), "ignored": 0}}}

    def sent(self, name=None):
        """Every play submitted, in order, optionally for one session key."""
        return [row for c in self.to("track.scrobble") if name in (None, c.form.get("sk"))
                for row in self.batch(c.form)]

    # WorkOS

    def workos(self, call):
        if call.method != "POST" or call.path != "/user_management/authenticate":
            self.problems.append(f"unexpected WorkOS request {call.method} {call.path}")
            return 404, {}, {}
        try:
            data = json.loads(call.body)
        except ValueError:
            data = call.form
        wanted = {"client_id": self.config["workos_id"], "client_secret": self.config["workos_key"],
                  "grant_type": "authorization_code"}
        if any(data.get(k) != v for k, v in wanted.items()):
            self.problems.append("wrong WorkOS exchange")
            return 400, {}, {}
        if data.get("code") not in self.people:
            return 400, {}, {"error": "invalid_grant"}
        user, session = self.people[data["code"]]
        claims = b64(json.dumps({"sid": session, "sub": user}).encode())
        return 200, {}, {"user": {"id": user}, "access_token": f"e30.{claims}.sig"}
