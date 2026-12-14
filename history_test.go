package main

import (
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"
)

func historyFixture(t *testing.T, mode string) (*service, account) {
	t.Helper()
	t.Setenv("LASTFM_HISTORY_MODE", mode)
	s := setup(t)
	p := song("Test")
	p.Key = "first"
	p.Time = now() - 180
	p.First = p.Time
	p.Decision = "Estimated play"
	return s, account{Apple: s.seal("u/apple", "token"), Last: s.seal("u/last", "sk"), Username: "listener", Window: []track{p}, Pending: []track{p}}
}

const acceptedResponse = `{"scrobbles":{"scrobble":{"ignoredMessage":{"code":"0"}}}}`

func TestFreeKeyFallback(t *testing.T) {
	s, a := historyFixture(t, "auto")
	p := a.Pending[0]
	reads, writes := 0, 0
	s.client.Transport = transport(func(r *http.Request) (*http.Response, error) {
		switch r.FormValue("method") {
		case "user.getRecentTracks":
			reads++
			if reads > 1 {
				return reply(`{"recenttracks":{"@attr":{"totalPages":"0"},"track":[]}}`)
			}
			resp, _ := reply(`{"error":33}`)
			resp.StatusCode = 403
			return resp, nil
		case "track.scrobble":
			writes++
			return reply(acceptedResponse)
		default:
			t.Fatal("unexpected method")
			return nil, invalid
		}
	})
	flush := func() {
		t.Helper()
		if err := s.flush(t.Context(), "u", &a, now()); err != nil {
			t.Fatal(err)
		}
	}
	flush()
	if reads != 1 || writes != 1 || !s.localOnly() || a.Total != 1 {
		t.Fatal(reads, writes, a.Total)
	}
	a, _ = s.load("u")
	same := p
	same.Key = "changed"
	same.Artist = "ARTIST"
	a.Pending = []track{p, same}
	flush()
	if writes != 1 || a.Total != 1 {
		t.Fatal("duplicate sent")
	}
	p.Key = "repeat"
	p.Time += 150
	a.Pending = []track{p, p}
	flush()
	if writes != 2 || reads != 1 || a.Total != 2 {
		t.Fatal("repeat or cache", writes, reads)
	}
	s.recheckHistory.Store(now() - 1)
	if _, err := s.remote(t.Context(), "u", &a, now()-200, now()); err != nil || s.localOnly() || reads != 2 {
		t.Fatal("failed to restore", err)
	}
}

func TestHistoryFailureDoesNotDowngrade(t *testing.T) {
	for _, tc := range []struct {
		mode string
		code int
		body string
	}{
		{"required", 403, `{"error":33}`}, {"auto", 403, `{"error":9}`}, {"auto", 403, `{"error":10}`}, {"auto", 429, `{"error":29}`}, {"auto", 503, `{"error":33}`}, {"auto", 200, `{}`},
	} {
		s, a := historyFixture(t, tc.mode)
		s.client.Transport = transport(func(r *http.Request) (*http.Response, error) {
			if r.FormValue("method") != "user.getRecentTracks" {
				t.Fatal("unexpected write")
			}
			resp, _ := reply(tc.body)
			resp.StatusCode = tc.code
			return resp, nil
		})
		if err := s.flush(t.Context(), "u", &a, now()); err == nil || s.localOnly() || len(a.Pending) != 1 {
			t.Fatal(tc)
		}
	}
}

func TestLocalUnconfirmedDelivery(t *testing.T) {
	s, a := historyFixture(t, "local")
	writes := 0
	s.client.Transport = transport(func(r *http.Request) (*http.Response, error) {
		if r.FormValue("method") != "track.scrobble" {
			t.Fatal("history lookup in local mode")
		}
		writes++
		return nil, io.ErrUnexpectedEOF
	})
	if err := s.flush(t.Context(), "u", &a, now()); err == nil {
		t.Fatal("missing failure")
	}
	a, err := s.load("u")
	if err != nil || !a.Pending[0].Attempted {
		t.Fatal("missing persistent marker")
	}
	if err = s.flush(t.Context(), "u", &a, now()); err != nil || writes != 1 || len(a.Pending) > 0 || !a.Window[0].held(now()) {
		t.Fatal("unsafe retry", err, writes)
	}
	if s.liveTrack(t.Context(), "u", a).Title != "" {
		t.Fatal("unexpected live track")
	}
}

func TestLocalReview(t *testing.T) {
	s, a := historyFixture(t, "local")
	a.Pending = nil
	a.Window[0].Status = "Missing"
	if err := s.save("u", a); err != nil {
		t.Fatal(err)
	}
	cookie := httptest.NewRecorder()
	s.cookie(cookie, "session", session{ID: "u"}, 60)
	writes := 0
	s.client.Transport = transport(func(r *http.Request) (*http.Response, error) {
		if r.FormValue("method") != "track.scrobble" {
			t.Fatal("local read")
		}
		writes++
		return reply(acceptedResponse)
	})
	call := func(method, path string, form url.Values) string {
		r := httptest.NewRequest(method, path, strings.NewReader(form.Encode()))
		r.Header.Set("Content-Type", "application/x-www-form-urlencoded")
		r.Header.Set("Origin", s.origin)
		r.AddCookie(cookie.Result().Cookies()[0])
		w := httptest.NewRecorder()
		s.routes().ServeHTTP(w, r)
		if method == "GET" {
			return w.Body.String()
		}
		return w.Header().Get("Location")
	}
	html := call("GET", "/?view=review&scan=1", nil)
	if !strings.Contains(html, "No local match") || !strings.Contains(html, "local-check") {
		t.Fatal("missing warning")
	}
	form := url.Values{"op": {"import"}, "play": {"first"}}
	if !strings.Contains(call("POST", "/action", form), "local-check") || writes != 0 {
		t.Fatal("unguarded import")
	}
	form.Set("local-check", "yes")
	call("POST", "/action", form)
	call("POST", "/action", form)
	if writes != 1 {
		t.Fatal(writes)
	}
}
