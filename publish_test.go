package main

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestNowPlayingOptIn(t *testing.T) {
	s := setup(t)
	a := account{Apple: s.seal("u/apple", "token"), Last: s.seal("u/last", "secret"), Username: "listener"}
	a.observe([]track{song("base")}, now())
	if err := s.save("u", a); err != nil {
		t.Fatal(err)
	}
	c := httptest.NewRecorder()
	s.cookie(c, "session", session{ID: "u"}, 60)
	handler := s.routes()
	toggle := func(op string) {
		r := httptest.NewRequest("POST", "/action", strings.NewReader("op="+op))
		r.AddCookie(c.Result().Cookies()[0])
		r.Header.Set("Origin", s.origin)
		r.Header.Set("Content-Type", "application/x-www-form-urlencoded")
		w := httptest.NewRecorder()
		handler.ServeHTTP(w, r)
		if w.Header().Get("Location") != "/?view=connections" {
			t.Fatal(w.Code)
		}
		var err error
		a, err = s.load("u")
		if err != nil {
			t.Fatal(err)
		}
	}
	names := []string{"base"}
	calls := 0
	s.client.Transport = transport(func(r *http.Request) (*http.Response, error) {
		if r.URL.Host == "api.music.apple.com" {
			var items []string
			for _, v := range names {
				items = append(items, fmt.Sprintf(`{"id":%q,"attributes":{"name":%q,"artistName":"Artist","albumName":"Album","durationInMillis":200000}}`, v, v))
			}
			return reply(`{"data":[` + strings.Join(items, ",") + "]}")
		}
		calls++
		if r.FormValue("method") != "track.updateNowPlaying" || r.FormValue("track") != names[0] || r.FormValue("sk") != "secret" || r.FormValue("album") != "Album" || r.FormValue("duration") != "200" || r.FormValue("artist") != "Artist" {
			t.Fatal("wrong status request")
		}
		if calls == 2 {
			return reply(`{"error":29}`)
		}
		return reply(`{"nowplaying":{"ignoredMessage":{"code":"0"}}}`)
	})
	check := func(want int, added ...string) {
		t.Helper()
		names = append(added, names...)
		if err := s.sync(t.Context(), "u", &a); err != nil {
			t.Fatal(err)
		}
		if calls != want || a.Total != 0 || len(a.Pending) != 0 || a.Issue != "" {
			t.Fatalf("calls=%d want=%d, issue=%s", calls, want, a.Issue)
		}
	}
	check(0, "private")
	toggle("enable-playing")
	check(0)
	check(1, "live")
	w := httptest.NewRecorder()
	req := httptest.NewRequest("GET", "/api/playing", nil)
	req.AddCookie(c.Result().Cookies()[0])
	handler.ServeHTTP(w, req)
	if !strings.Contains(w.Body.String(), "disc spinning") || !strings.Contains(w.Body.String(), "live") {
		t.Fatal(w.Body.String())
	}
	check(1)
	a.Window[0].Time = now() - 10
	check(1, "batched", "other")
	a.LastPoll = now() - 31
	check(1, "stale")
	check(2, "failure")
	check(2)
	toggle("disable-playing")
	check(2, "off")
}
