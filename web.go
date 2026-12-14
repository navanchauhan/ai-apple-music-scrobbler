package main

import (
	"crypto/rand"
	"html/template"
	"log"
	"net/http"
	"net/url"
	"sort"
	"strconv"
	"strings"
	"time"
)

var funcs = template.FuncMap{
	"stamp": func(t int64) string {
		if t == 0 {
			return "—"
		}
		return time.Unix(t, 0).Format("Jan 2, 3:04 PM")
	},
	"clock": func(t int64) string {
		if t == 0 {
			return "—"
		}
		d := time.Unix(t, 0)
		if d.YearDay() != time.Now().YearDay() || d.Year() != time.Now().Year() {
			return d.Format("Jan 2, 3:04 PM")
		}
		return d.Format("3:04 PM")
	},
	"comma": func(n int64) string {
		v := number(n)
		for i := len(v) - 3; i > 0; i -= 3 {
			v = v[:i] + "," + v[i:]
		}
		return v
	},
	"canAdd": func(p track) bool { return p.Status == "Missing" || p.Status == "Time needed" },
}

type pageData struct {
	LocalOnly bool
	account
	Preview                                                track
	Demo, Night, Setup, Linked, Offline, Scanned           bool
	View, Return, Zone, Filter, Message, Dev, Base, Action string
	Rows, Review                                           []track
	Frequency                                              string
	Held                                                   int
	Page, Pages, Next, Prev                                int
}

var notices = map[string]string{
	"local-check":   "Verify the selected tracks on Last.fm before adding them. This server can only check its own records.",
	"no-held":       "Select a held play to dismiss it. Dismissed plays remain available to add later.",
	"music-token":   "Apple did not return a usable music token. Try connecting again.",
	"music-denied":  "Apple rejected access to listening history. Check your Apple Music subscription and reconnect.",
	"music-history": "Apple authorization returned, but Needle could not read your listening history. Try again shortly.",
	"auth":          "Authorization did not complete. Try again.", "switch": "Disconnect before switching Last.fm accounts.", "busy": "Sync is busy or was just run. Try again shortly.", "demo": "Demo refreshed. No tracks were sent.", "added": "Selected plays were checked. See the journal for accepted scrobbles.", "failed": "The request failed. Check your connections and try again.", "invalid": "Select 1–50 distinct missing plays with valid times in the last 14 days. Compare again if history changed.", "sync": "Check complete."}

func (s *service) page(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Cache-Control", "no-store")
	q := r.URL.Query()
	id := s.read(r, "session").ID
	d := pageData{Demo: r.URL.Path == "/demo", Base: "/", Action: "/action", Setup: q.Has("setup"), Message: notices[q.Get("notice")]}
	d.Zone, _ = time.Now().Zone()
	if cookie, err := r.Cookie("edition"); err == nil {
		d.Night = cookie.Value == "night"
	}
	name := "landing.html"
	if d.Demo || id != "" && s.ready {
		name = "journal.html"
		d.View = q.Get("view")
		d.Return = q.Encode()
		if d.Demo {
			d.Base = "/demo"
			d.Action = "/action?demo=1"
			d.account = s.sample(r)
			d.Preview = track{Title: "So What", Artist: "Miles Davis", Album: "Kind of Blue", Status: "Now Playing"}
		} else {
			a, err := s.load(id)
			if err != nil {
				http.Error(w, "Storage unavailable", 500)
				return
			}
			d.account = a
		}
		d.Linked = d.linked()
		d.LocalOnly = !d.Demo && d.Linked && (s.localOnly() || (d.View == "review" && q.Has("scan") && d.LocalScan))
		d.Offline = strings.HasPrefix(d.Issue, "Reconnect")
		if d.View != "connections" && d.View != "review" {
			d.View = "journal"
		}
		if !d.Linked {
			d.View = "connections"
		}
		if d.View == "connections" && !d.Demo && (d.Apple == "" || d.Issue == appleExpired.Error()) {
			dev, err := s.developer(true)
			if err != nil {
				d.Message = "Check the Apple Music signing key."
			} else {
				d.Dev = dev
				// Apple's cross-origin consent popup uses document.referrer to
				// return the user token. Share only the origin, never the URL.
				w.Header().Set("Referrer-Policy", "strict-origin")
			}
		}
		t := now()
		d.Frequency = d.frequency(t)
		for _, p := range d.Window {
			if p.held(t) {
				d.Held++
			}
		}
		d.Filter = q.Get("filter")
		for _, p := range d.Recent {
			if strings.Contains(strings.ToLower(p.Title+" "+p.Artist+" "+p.Album), strings.ToLower(d.Filter)) {
				d.Rows = append(d.Rows, p)
			}
		}
		d.Pages = max(1, (len(d.Rows)+7)/8)
		page, _ := strconv.Atoi(q.Get("page"))
		d.Page = max(1, min(d.Pages, page))
		d.Next = d.Page + 1
		d.Prev = d.Page - 1
		d.Rows = d.Rows[(d.Page-1)*8 : min(d.Page*8, len(d.Rows))]
		if d.View == "review" && (d.Demo || q.Has("scan")) && !d.Paused && !d.Offline {
			d.Scanned = true
			if d.Demo {
				d.Review = d.Window
			} else {
				// Render the saved comparison without triggering any provider calls on GET.
				for _, p := range d.Window {
					if p.Status != "" {
						d.Review = append(d.Review, p)
					}
				}
			}
		}
	}
	if err := s.pages.ExecuteTemplate(w, name, d); err != nil {
		http.Error(w, "Template error", 500)
	}
}
func (s *service) action(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Cache-Control", "no-store")
	r.Body = http.MaxBytesReader(w, r.Body, 65536)
	if r.ParseForm() != nil {
		http.Error(w, "Invalid form", 400)
		return
	}
	v := r.PostForm
	op := v.Get("op")
	demo := r.URL.Query().Has("demo")
	base := "/"
	if demo {
		base = "/demo"
	}
	goTo := func(path string) { http.Redirect(w, r, path, 303) }
	fail := func() { goTo(base + "?notice=failed") }
	if op == "theme" {
		edition := "night"
		if c, err := r.Cookie("edition"); err == nil && c.Value == "night" {
			edition = "day"
		}
		http.SetCookie(w, &http.Cookie{Name: "edition", Value: edition, Path: "/", MaxAge: 31536000, SameSite: http.SameSiteLaxMode})
		params, _ := url.ParseQuery(v.Get("return"))
		if len(params) > 0 {
			base += "?" + params.Encode()
		}
		goTo(base)
		return
	}
	if demo {
		s.demoAction(w, r)
		return
	}
	user := s.read(r, "session")
	id := user.ID
	if !s.ready || id == "" {
		goTo("/?notice=auth")
		return
	}
	if op == "logout" {
		s.cookie(w, "session", session{}, -1)
		goTo("https://api.workos.com/user_management/sessions/logout?" + url.Values{"session_id": {user.SID}, "return_to": {s.origin + "/"}}.Encode())
		return
	}
	if op == "last" {
		state := rand.Text()
		s.cookie(w, "last", session{ID: id, State: state}, 600)
		goTo("https://www.last.fm/api/auth/?" + url.Values{"api_key": {env("LASTFM_KEY")}, "cb": {s.origin + "/api/last/callback?state=" + state}}.Encode())
		return
	}
	l := s.lock(id)
	if !l.TryLock() {
		goTo("/?notice=busy")
		return
	}
	defer l.Unlock()
	a, err := s.load(id)
	if err != nil {
		fail()
		return
	}
	ctx := r.Context()
	if op == "disconnect" && v.Get("confirm") == "yes" {
		if _, err = s.db.Exec("DELETE FROM listeners WHERE id=?", id); err != nil {
			fail()
			return
		}
		goTo("/")
		return
	}
	if op == "apple" {
		token := v.Get("token")
		if token == "" || len(token) > 8192 || token == "undefined" || token == "null" {
			log.Print("Apple connection failed: missing or invalid MusicKit token")
			goTo("/?view=connections&notice=music-token")
			return
		}
		rows, err := s.apple(ctx, token, nil, false)
		if err != nil {
			if err == appleExpired {
				goTo("/?view=connections&notice=music-denied")
			} else {
				goTo("/?view=connections&notice=music-history")
			}
			return
		}
		if a.Apple == "" {
			a.Head = ids(rows)
			a.align(rows)
		}
		a.Apple = s.seal(id+"/apple", token)
		a.Issue = ""
		a.Checked = 0
		if s.save(id, a) != nil {
			log.Print("Apple connection failed: could not save account")
			fail()
			return
		}
		log.Print("Apple connection saved")
		if a.linked() && !a.Paused {
			_ = s.sync(ctx, id, &a)
		}
		goTo("/")
		return
	}
	if !a.linked() || strings.HasPrefix(a.Issue, "Reconnect") {
		fail()
		return
	}
	switch op {
	case "enable-playing", "disable-playing":
		a.PublishNowPlaying = op == "enable-playing"
		if err := s.save(id, a); err != nil {
			fail()
			return
		}
		goTo("/?view=connections")
		return
	case "pause":
		for i := range a.Window {
			if a.Window[i].Decision == waiting {
				a.Window[i].Decision = "Paused"
			}
		}
		a.LastPoll = 0
		a.Paused = true
		a.Head = nil
		a.Pending = nil
		if s.save(id, a) != nil {
			fail()
			return
		}
	case "resume":
		a.Paused = false
		a.Head = nil
		a.Activity = 0
		if s.sync(ctx, id, &a) != nil {
			fail()
			return
		}
	case "sync":
		if a.Paused || now()-a.Checked < 30 {
			goTo("/?notice=busy")
			return
		}
		if s.sync(ctx, id, &a) != nil {
			fail()
			return
		}
	case "dismiss":
		if a.Paused {
			fail()
			return
		}
		keys := map[string]bool{}
		for _, k := range v["play"] {
			keys[k] = true
		}
		changed := false
		for i, p := range a.Window {
			if keys[p.Key] && p.held(now()) {
				a.Window[i].Dismissed = true
				changed = true
			}
		}
		if !changed {
			goTo("/?view=review&scan=1&notice=no-held")
			return
		}
		if s.save(id, a) != nil {
			fail()
			return
		}
		goTo("/?view=review&scan=1")
		return
	case "scan", "import":
		if a.Paused || len(a.Pending) > 0 {
			goTo("/?notice=busy")
			return
		}
		rows, err := s.review(ctx, id, &a, op == "scan")
		if err != nil {
			if err == appleExpired || err == lastExpired {
				_ = s.failure(id, &a, err)
			}
			fail()
			return
		}
		if op == "scan" {
			a.LocalScan = s.localOnly()
			for i := range a.Window {
				a.Window[i].Status = ""
				if i < len(rows) {
					a.Window[i].Status = rows[i].Status
					a.Window[i].Time = rows[i].Time
				}
			}
			if s.save(id, a) != nil {
				fail()
				return
			}
			goTo("/?view=review&scan=1")
			return
		}
		if (s.localOnly() || a.LocalScan) && v.Get("local-check") != "yes" {
			goTo("/?view=review&scan=1&notice=local-check")
			return
		}
		plays, valid := selection(v, rows, now())
		if !valid {
			goTo("/?view=review&notice=invalid")
			return
		}
		for i := range plays {
			plays[i].NeedsRemoteCheck = v.Get("local-check") != "yes"
		}
		a.Pending = plays
		a.Issue = ""
		if err = s.flush(ctx, id, &a, now()); err != nil {
			_ = s.failure(id, &a, err)
			fail()
			return
		}
		if a.Issue != "" {
			goTo("/?view=review")
			return
		}
		goTo("/?notice=added")
		return
	default:
		fail()
		return
	}
	goTo("/")
}
func selection(v url.Values, rows []track, t int64) ([]track, bool) {
	keys := v["play"]
	if len(keys) < 1 || len(keys) > 50 {
		return nil, false
	}
	var out []track
	seen := map[int64]bool{}
	for _, key := range keys {
		for _, p := range rows {
			if p.Key != key || p.Status != "Missing" && p.Status != "Time needed" {
				continue
			}
			if p.Time == 0 {
				d, err := time.ParseInLocation("2006-01-02T15:04", v.Get("time-"+key), time.Local)
				if err != nil {
					return nil, false
				}
				p.Time = d.Unix()
			}
			if p.Time <= t-fortnight || p.Time > t || seen[p.Time] {
				return nil, false
			}
			seen[p.Time] = true
			out = append(out, p)
			break
		}
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Time < out[j].Time })
	return out, len(out) == len(keys)
}
func (s *service) sample(r *http.Request) account {
	demo := s.read(r, "demo")
	t := now()
	a := account{Username: "listener", Apple: "demo", Last: "demo", Checked: t, Activity: t, Total: 12408, Paused: demo.State == "paused"}
	for i, v := range [][3]string{{"Space Song", "Beach House", "Depression Cherry"}, {"Pink + White", "Frank Ocean", "Blonde"}, {"Nightswimming", "R.E.M.", "Automatic for the People"}, {"Roads", "Portishead", "Dummy"}, {"Weird Fishes/Arpeggi", "Radiohead", "In Rainbows"}, {"Blue in Green", "Miles Davis", "Kind of Blue"}, {"The Great Gig in the Sky", "Pink Floyd", "The Dark Side of the Moon"}, {"Heartbeats", "José González", "Veneer"}, {"Fade Into You", "Mazzy Star", "So Tonight That I Might See"}, {"Teardrop", "Massive Attack", "Mezzanine"}} {
		a.Recent = append(a.Recent, track{Title: v[0], Artist: v[1], Album: v[2], Time: t - int64(260*(i+1)), Status: "Already counted"})
	}
	a.Window = slicesClone(a.Recent[:3])
	for _, p := range []track{{Title: "Holocene", Artist: "Bon Iver", Key: "holocene", Time: t - 3900, Status: "Missing"}, {Title: "Myth", Artist: "Beach House", Key: "myth", Status: "Possible match"}, {Title: "Intro", Artist: "The xx", Key: "intro", Status: "Time needed"}} {
		if p.Key == "holocene" && demo.ID != "" || p.Key == "intro" && demo.SID != "" {
			p.Status = "Already counted"
			if p.Key == "intro" {
				p.Time, _ = strconv.ParseInt(demo.SID, 10, 64)
			}
			a.Recent = append(a.Recent, p)
			a.Total++
		}
		a.Window = append(a.Window, p)
	}
	return a
}
func slicesClone(p []track) []track { return append([]track(nil), p...) }
func (s *service) demoAction(w http.ResponseWriter, r *http.Request) {
	d := s.read(r, "demo")
	to := "/demo"
	switch r.PostForm.Get("op") {
	case "pause":
		d.State = "paused"
	case "resume":
		d.State = ""
	case "scan":
		to += "?view=review&scan=1"
	case "sync":
		to += "?notice=demo"
	case "import":
		plays, valid := selection(r.PostForm, s.sample(r).Window, now())
		if !valid {
			to += "?view=review&notice=invalid"
			break
		}
		for _, p := range plays {
			if p.Key == "holocene" {
				d.ID = "yes"
			} else {
				d.SID = number(p.Time)
			}
		}
		to += "?notice=demo"
	}
	s.cookie(w, "demo", d, 3600)
	http.Redirect(w, r, to, 303)
}
