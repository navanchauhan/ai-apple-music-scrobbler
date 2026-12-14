package main

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestPlayback(t *testing.T) {
	s := setup(t)
	a := account{Last: s.seal("u/last", "private-key"), Username: "listener", Apple: "linked"}
	a.observe([]track{song("first")}, now())
	save := func() {
		if err := s.save("u", a); err != nil {
			t.Fatal(err)
		}
	}
	save()
	calls := 0
	body := `{"recenttracks":{"track":[{"name":"A <title>","artist":{"#text":"Artist"},"album":{"#text":"Album"},"@attr":{"nowplaying":"true"},"image":[{"#text":"https://lastfm.freetls.fastly.net/cover.jpg"},{"#text":"https://other.invalid/track"}]}]}}`
	s.client.Transport = transport(func(r *http.Request) (*http.Response, error) {
		calls++
		if r.FormValue("method") != "user.getRecentTracks" || r.FormValue("sk") != "private-key" || r.FormValue("user") != "listener" {
			t.Fatal("unexpected provider request")
		}
		return reply(body)
	})
	handler := s.routes()
	get := func(id string, code int) string {
		r := httptest.NewRequest("GET", "/api/playing", nil)
		if id != "" {
			cookie := httptest.NewRecorder()
			s.cookie(cookie, "session", session{ID: id}, 60)
			r.AddCookie(cookie.Result().Cookies()[0])
		}
		w := httptest.NewRecorder()
		handler.ServeHTTP(w, r)
		if w.Code != code || !strings.Contains(w.Header().Get("Cache-Control"), "no-store") {
			t.Fatal(w.Code)
		}
		return w.Body.String()
	}
	get("", 401)
	html := get("u", 200)
	if !strings.Contains(html, "Now Playing") || !strings.Contains(html, "A &lt;title&gt;") || !strings.Contains(html, "cover.jpg") || strings.Contains(html, "private-key") || get("u", 200) != html || calls != 1 {
		t.Fatal(html, calls)
	}
	a.Paused = true
	save()
	get("u", 204)
	a.Paused = false
	save()
	s.playback[listenerSlot("u")].until = 0
	body = `{"recenttracks":{"track":[{"name":"old","artist":{"#text":"artist"}}]}}`
	get("u", 204)
	a.observe([]track{song("second"), song("first")}, now())
	a.Window[0].Art = "https://is1.mzstatic.com/album.jpg"
	save()
	html = get("u", 200)
	if !strings.Contains(html, "disc spinning") || !strings.Contains(html, "Estimated from Apple Music") {
		t.Fatal(html)
	}
	a.Window[0].Before = now() - 90
	save()
	html = get("u", 200)
	if !strings.Contains(html, "Recently played") || strings.Contains(html, "spinning") {
		t.Fatal(html)
	}
	a.Activity = now() - 121
	save()
	get("u", 204)
	body = `{"recenttracks":{"track":[{"name":"second","artist":{"#text":"artist"},"@attr":{"nowplaying":"true"}}]}}`
	s.playback[listenerSlot("u")].until = 0
	if !strings.Contains(get("u", 200), "album.jpg") {
		t.Fatal("missing matching Apple artwork")
	}
}
