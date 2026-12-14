package main

import (
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/x509"
	"encoding/base64"
	"encoding/pem"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"
	"time"
)

type transport func(*http.Request) (*http.Response, error)

func (f transport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }
func setup(t *testing.T) *service {
	t.Helper()
	t.Setenv("SECRET", base64.StdEncoding.EncodeToString(make([]byte, 32)))
	t.Setenv("APP_URL", "http://localhost:8787")
	key, _ := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	data, _ := x509.MarshalPKCS8PrivateKey(key)
	t.Setenv("APPLE_PRIVATE_KEY", string(pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: data})))
	s, err := openService(":memory:")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { s.db.Close() })
	s.ready = true
	return s
}
func reply(body string) (*http.Response, error) {
	return &http.Response{StatusCode: 200, Body: io.NopCloser(strings.NewReader(body)), Header: http.Header{}}, nil
}
func song(id string) track { return track{Title: id, ID: id, Artist: "artist", Seconds: 180} }
func TestAdaptiveWindow(t *testing.T) {
	for age, want := range map[int64]int64{0: 10, 599: 10, 600: 120, 3600: 600, 10800: 1800, 86400: 3600} {
		if interval(age) != want {
			t.Fatal(age)
		}
	}
	a := account{}
	a.observe([]track{song("a"), song("b")}, 1000)
	if len(a.Pending) > 0 {
		t.Fatal("baseline imported")
	}
	key := a.Window[0].Key
	short := song("short")
	short.Seconds = 30
	a.observe([]track{song("a"), short, song("b"), song("a"), song("b")}, 1500)
	if a.Window[3].Key != key || a.Window[0].Key == key || len(a.Pending) != 0 || a.Window[0].Time != 1500 || a.Window[2].Time != 1290 || a.Window[2].Decision != "Batch arrival" || a.Window[1].Decision != "Ineligible" {
		t.Fatal(a)
	}
	a.Pending = nil
	a.observe([]track{song("unrelated")}, 1800)
	if a.Issue == "" || len(a.Pending) > 0 {
		t.Fatal("gap was guessed")
	}
}
func TestObservedStartsRespectAppleOrder(t *testing.T) {
	var a account
	short, long := song("short"), song("long")
	short.Seconds, long.Seconds = 185, 339
	a.observe([]track{song("baseline")}, 1797215418)
	a.observe([]track{short, song("baseline")}, 1797215789)
	start := a.Window[0].Time
	a.Pending = nil
	a.observe([]track{long, short, song("baseline")}, 1797215909)
	if start != 1797215789 || len(a.Pending) != 0 || a.Window[0].Time != 1797215909 || a.Window[1].Time != start {
		t.Fatal(a.Window)
	}
	a.Pending = nil
	a.observe([]track{song("third"), song("second"), song("first"), long, short, song("baseline")}, 1797215940)
	last := a.Window[3].Time
	if len(a.Pending) != 0 {
		t.Fatal(a.Pending)
	}
	for i := 2; i >= 0; i-- {
		p := a.Window[i]
		if p.Time <= last || p.Time > 1797215940 {
			t.Fatal(a.Pending)
		}
		last = p.Time
	}
}

func TestEstimateBounds(t *testing.T) {
	previous := song("prior")
	previous.Time = 1000
	rows := []track{song("newer"), song("older")}
	if estimateStarts(rows, previous, 1002) || rows[0].Time != 0 {
		t.Fatal("impossible batch")
	}
	if !estimateStarts(rows, previous, 2000) || rows[0].Time != 1820 || rows[1].Time != 1640 {
		t.Fatal("lost listening gap", rows)
	}
}

func TestOneToOneAndAnchors(t *testing.T) {
	rows := []track{song("b"), song("b"), song("b")}
	for i := range rows {
		rows[i].Time = 900 - int64(i)*180
	}
	past := []entry{{Artist: "Artist", Title: "B", Time: 901}, {Artist: "artist", Title: "b", Time: 540}}
	got := compare(rows, past, 1000)
	if got[0].Status != "Already counted" || got[1].Status != "Missing" || got[2].Status != "Already counted" {
		t.Fatal(got)
	}
	past[0].Time = 960
	if compare(rows, past, 1000)[0].Status != "Possible match" {
		t.Fatal("uncertain match")
	}
	past[0].Time = 900
	past[0].Title = "a"
	got = compare([]track{song("a"), song("c"), song("b")}, past, 1000)
	if got[1].Time != 720 || got[1].Status != "Missing" {
		t.Fatal(got)
	}
	past[0].Time = 980
	if compare([]track{song("a"), song("c"), song("b")}, past, 1000)[1].Time != 0 {
		t.Fatal("invented time")
	}
}
func TestLedgerDoesNotSuppressNextRepeat(t *testing.T) {
	a := account{Ledger: []entry{{Key: "first", Artist: "artist", Title: "same", Time: 600}}}
	p := song("same")
	p.Key = "second"
	p.Time = 780
	if a.reconcile([]track{p}, a.Ledger, 900)[0].Status != "Missing" {
		t.Fatal("repeat matched an already attributed event")
	}
	p.Time = 600
	if a.reconcile([]track{p}, nil, 900)[0].Status != "Already counted" {
		t.Fatal("lost ledger entry")
	}
}
func TestWorkOSAndLastFM(t *testing.T) {
	s := setup(t)
	s.client.Transport = transport(func(r *http.Request) (*http.Response, error) {
		if r.URL.Host == "api.workos.com" {
			return reply(fmt.Sprintf(`{"user":{"id":"uid"},"access_token":"a.%s.sig"}`, encoded(map[string]string{"sid": "sid"})))
		}
		return reply(`{"session":{"name":"listener","key":"last-secret"}}`)
	})
	run := func(method, path string, cookies ...*http.Cookie) *httptest.ResponseRecorder {
		w := httptest.NewRecorder()
		r := httptest.NewRequest(method, path, nil)
		r.Header.Set("Origin", s.origin)
		for _, cookie := range cookies {
			r.AddCookie(cookie)
		}
		s.routes().ServeHTTP(w, r)
		return w
	}
	start := run("GET", "/api/login")
	target, _ := url.Parse(start.Header().Get("Location"))
	callback := run("GET", "/api/callback?code=ok&state="+target.Query().Get("state"), start.Result().Cookies()...)
	var user *http.Cookie
	for _, c := range callback.Result().Cookies() {
		if c.Name == "session" {
			user = c
		}
	}
	if user == nil {
		t.Fatal("no session")
	}
	form := httptest.NewRequest("POST", "/action", strings.NewReader("op=last"))
	form.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	form.Header.Set("Origin", s.origin)
	form.AddCookie(user)
	w := httptest.NewRecorder()
	s.routes().ServeHTTP(w, form)
	target, _ = url.Parse(w.Header().Get("Location"))
	cb := target.Query().Get("cb") + "&token=ok"
	if run("GET", cb, user).Header().Get("Location") != "/?notice=auth" {
		t.Fatal("missing state cookie accepted")
	}
	run("GET", cb, user, w.Result().Cookies()[0])
	a, _ := s.load("uid")
	if a.Username != "listener" || a.Last == "last-secret" {
		t.Fatal("account not linked securely")
	}
	connection := run("GET", "/", user)
	if policy := connection.Header().Get("Referrer-Policy"); policy != "strict-origin" {
		t.Fatalf("MusicKit consent popup cannot receive Needle origin with policy %q", policy)
	}
	html := connection.Body.String()
	if strings.Contains(html, "last-secret") || !strings.Contains(html, "/music.js") {
		t.Fatal("connections page")
	}
}
func TestPagedRecoveryAndRetry(t *testing.T) {
	s := setup(t)
	a := account{Apple: s.seal("u/apple", "token"), Last: s.seal("u/last", "sk"), Username: "user", Head: []string{"old"}}
	if _, err := s.unseal("other/apple", a.Apple); err == nil {
		t.Fatal("token scope")
	}
	appleCalls, submits, reads := 0, 0, 0
	var sent string
	s.client.Transport = transport(func(r *http.Request) (*http.Response, error) {
		if r.URL.Host == "api.music.apple.com" {
			appleCalls++
			if r.Header.Get("Music-User-Token") != "token" {
				t.Fatal("wrong token")
			}
			if r.URL.Query().Get("offset") == "1" {
				return reply(`{"data":[{"id":"old"}]}`)
			}
			return reply(`{"data":[{"id":"new","attributes":{"name":"new","artistName":"artist","durationInMillis":180000}}],"next":"/tracks?offset=1"}`)
		}
		r.ParseForm()
		if r.Form.Get("method") == "user.getRecentTracks" {
			reads++
			if sent != "" {
				return reply(fmt.Sprintf(`{"recenttracks":{"@attr":{"totalPages":"1"},"track":[{"name":"new","artist":{"#text":"artist"},"date":{"uts":"%s"}}]}}`, sent))
			}
			return reply(`{"recenttracks":{"@attr":{"totalPages":"0"},"track":[]}}`)
		}
		submits++
		sent = r.Form.Get("timestamp[0]")
		return nil, io.ErrUnexpectedEOF
	})
	if err := s.sync(t.Context(), "u", &a); err != nil {
		t.Fatal(err)
	}
	if len(a.Pending) != 0 || submits != 0 || a.Window[0].Decision != waiting {
		t.Fatal("first sighting sent")
	}
	a.Window[0].First = now() - 95
	a.LastPoll = now() - 30
	if err := s.sync(t.Context(), "u", &a); err != nil {
		t.Fatal(err)
	}
	if a.Issue != retry || len(a.Pending) != 1 {
		t.Fatal(a)
	}
	a, _ = s.load("u")
	if err := s.sync(t.Context(), "u", &a); err != nil {
		t.Fatal(err)
	}
	if len(a.Pending) != 0 || len(a.Ledger) != 1 || appleCalls != 3 || reads != 2 || submits != 1 {
		t.Fatal(a, appleCalls, reads, submits)
	}
}
func TestReviewResubmission(t *testing.T) {
	s := setup(t)
	a := account{Apple: s.seal("u/apple", "token"), Last: s.seal("u/last", "sk"), Username: "user"}
	s.save("u", a)
	submits := 0
	s.client.Transport = transport(func(r *http.Request) (*http.Response, error) {
		if r.URL.Host == "api.music.apple.com" {
			return reply(`{"data":[{"id":"n","attributes":{"name":"Track","artistName":"Art","durationInMillis":180000}}]}`)
		}
		r.ParseForm()
		if r.Form.Get("method") == "user.getRecentTracks" {
			return reply(`{"recenttracks":{"@attr":{"totalPages":"1"},"track":[]}}`)
		}
		submits++
		return reply(`{"scrobbles":{"scrobble":{"ignoredMessage":{"code":"0"}}}}`)
	})
	post := func(v url.Values) string {
		req := httptest.NewRequest("POST", "/action", strings.NewReader(v.Encode()))
		req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
		req.Header.Set("Origin", s.origin)
		cookie := httptest.NewRecorder()
		s.cookie(cookie, "session", session{ID: "u"}, 60)
		req.AddCookie(cookie.Result().Cookies()[0])
		w := httptest.NewRecorder()
		s.routes().ServeHTTP(w, req)
		return w.Header().Get("Location")
	}
	post(url.Values{"op": {"scan"}})
	a, _ = s.load("u")
	if len(a.Window) != 1 || a.Window[0].Status != "Time needed" || submits != 0 {
		t.Fatal(a)
	}
	key := a.Window[0].Key
	form := url.Values{"op": {"import"}, "play": {key}, "time-" + key: {time.Now().Add(-time.Hour).Format("2006-01-02T15:04")}}
	if !strings.Contains(post(form), "added") {
		t.Fatal("import failed")
	}
	post(url.Values{"op": {"scan"}})
	post(form)
	a, _ = s.load("u")
	if a.Total != 1 || submits != 1 || len(a.Ledger) != 1 {
		t.Fatal(a)
	}
	post(url.Values{"op": {"disconnect"}, "confirm": {"yes"}})
	a, _ = s.load("u")
	if a.linked() || len(a.Ledger) != 0 {
		t.Fatal("disconnect")
	}
}
func TestBrowserAndAuth(t *testing.T) {
	s := setup(t)
	for _, path := range []string{"/", "/demo", "/demo?view=review", "/demo?view=review&scan=1", "/demo?view=connections"} {
		w := httptest.NewRecorder()
		s.routes().ServeHTTP(w, httptest.NewRequest("GET", path, nil))
		if w.Header().Get("Referrer-Policy") != "same-origin" {
			t.Fatal("unexpected referrer sharing", path)
		}
		if w.Code != 200 || strings.Contains(w.Body.String(), "<script") || !strings.Contains(w.Body.String(), "</html>") {
			t.Fatal(path, w.Body.String())
		}
		html := w.Body.String()
		if strings.Count(html, "<h1>") != 1 || strings.Count(html, `class="wordmark"`) != 1 {
			t.Errorf("%s missing shared layout or single heading", path)
		}
		for _, element := range []string{"<svg", "<img", "<canvas", `class="running"`, `class="eyebrow"`} {
			if strings.Contains(html, element) {
				t.Errorf("%s includes %s", path, element)
			}
		}
	}
	w := httptest.NewRecorder()
	s.routes().ServeHTTP(w, httptest.NewRequest("POST", "/action", nil))
	if w.Code != 403 {
		t.Fatal(w.Code)
	}
	w = httptest.NewRecorder()
	s.routes().ServeHTTP(w, httptest.NewRequest("GET", "/api/callback?state=bad&code=bad", nil))
	if w.Header().Get("Location") != "/?notice=auth" {
		t.Fatal(w.Code)
	}
}
