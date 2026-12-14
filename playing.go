package main

import (
	"context"
	"log"
	"net/http"
	"net/url"
	"strings"
	"sync"
	"time"
)

func (s *service) publishPlaying(ctx context.Context, id, last string, p track) {
	sk, err := s.unseal(id+"/last", last)
	if err != nil {
		return
	}
	fields := map[string]string{"method": "track.updateNowPlaying", "sk": sk, "artist": p.Artist, "track": p.Title, "duration": number(p.Seconds)}
	if p.Album != "" {
		fields["album"] = p.Album
	}
	ctx, cancel := context.WithTimeout(ctx, 3*time.Second)
	defer cancel()
	var out struct{ NowPlaying resultRow }
	if err := s.last(ctx, fields, &out); err != nil || out.NowPlaying.IgnoredMessage.Code.String() != "0" {
		log.Print("Last.fm Now Playing update failed or ignored")
		return
	}
	slot := &s.playback[listenerSlot(id)]
	slot.Lock()
	p.Status = "Now Playing"
	slot.id, slot.last, slot.song, slot.until = id, last, p, now()+20
	slot.Unlock()
}

// Keep foreground reads separate from the worker and coalesce open tabs.
// A collision evicts the previous listener, never shares their playback.
type playbackSlot struct {
	sync.Mutex
	id, last string
	until    int64
	song     track
}

func (s *service) playing(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Cache-Control", "private, no-store")
	id := s.read(r, "session").ID
	if id == "" || !s.ready {
		w.WriteHeader(http.StatusUnauthorized)
		return
	}
	a, err := s.load(id)
	if err != nil {
		w.WriteHeader(http.StatusServiceUnavailable)
		return
	}
	if !a.linked() || a.Paused || strings.HasPrefix(a.Issue, "Reconnect") {
		w.WriteHeader(http.StatusNoContent)
		return
	}
	slot := &s.playback[listenerSlot(id)]
	slot.Lock()
	if slot.id != id || slot.last != a.Last || slot.until <= now() {
		slot.song = s.liveTrack(r.Context(), id, a)
		slot.id, slot.last, slot.until = id, a.Last, now()+25
	}
	p := slot.song
	slot.Unlock()
	// A fresh, single change can estimate playback locally, even when sharing
	// is off. Never infer live playback from batches, old history or imports.
	if p.Title == "" && len(a.Window) > 0 && len(a.Head) > 0 && a.Head[0] == a.Window[0].ID && a.Window[0].Time > 0 {
		current := a.Window[0]
		switch {
		case current.likelyPlaying(now(), a.LastPoll):
			p = current
			p.Status = "Now Playing"
		case now()-a.Activity < 120:
			p = current
			p.Status = "Recently played"
		}
	}
	if p.Title == "" {
		w.WriteHeader(http.StatusNoContent)
		return
	}
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	s.pages.ExecuteTemplate(w, "record", p)
}

func (p track) likelyPlaying(t, lastPoll int64) bool {
	return p.Batch == 1 && p.Before > 0 && p.First >= p.Before && p.First-p.Before <= 30 &&
		t >= p.First && t-p.First < p.Seconds && t-lastPoll <= 30 && p.Replaced == 0 &&
		(p.Decision == waiting || p.Decision == "Estimated play")
}

func (s *service) liveTrack(ctx context.Context, id string, a account) track {
	sk, err := s.unseal(id+"/last", a.Last)
	if err != nil {
		return track{}
	}
	ctx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	type label struct {
		Text string `json:"#text"`
	}
	var data struct {
		RecentTracks struct {
			Track []struct {
				Name          string
				Artist, Album label
				Image         []label
				Attr          struct{ Nowplaying string } `json:"@attr"`
			}
		}
	}
	err = s.last(ctx, map[string]string{"method": "user.getRecentTracks", "user": a.Username, "sk": sk, "limit": "1"}, &data)
	if err != nil {
		return track{}
	}
	for _, item := range data.RecentTracks.Track {
		if item.Attr.Nowplaying != "true" || item.Name == "" || item.Artist.Text == "" {
			continue
		}
		p := track{Title: item.Name, Artist: item.Artist.Text, Album: item.Album.Text, Status: "Now Playing"}
		for _, image := range item.Image {
			u, err := url.Parse(image.Text)
			if err == nil && u.Scheme == "https" && u.User == nil && (u.Host == "lastfm.freetls.fastly.net" || u.Host == "lastfm-img2.akamaized.net" || strings.HasSuffix(u.Host, ".last.fm")) && !strings.Contains(u.Path, "2a96cbd8b46e442fc41c2b86b821562f") {
				p.Art = image.Text
			}
		}
		if p.Art == "" {
			for _, row := range a.Window {
				if row.Art != "" && identity(p.Artist, p.Title) == identity(row.Artist, row.Title) && (p.Album == "" || strings.EqualFold(p.Album, row.Album)) {
					p.Art = row.Art
					break
				}
			}
		}
		return p
	}
	return track{}
}
