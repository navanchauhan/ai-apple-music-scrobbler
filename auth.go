package main

import (
	"bytes"
	"crypto/rand"
	"encoding/json"
	"io"
	"net/http"
	"net/url"
	"strings"
)

type session struct {
	ID, SID, State string
	Expires        int64
}

func (s *service) cookie(w http.ResponseWriter, name string, c session, seconds int) {
	c.Expires = now() + int64(seconds)
	http.SetCookie(w, &http.Cookie{Name: name, Value: s.seal(name, encoded(c)), MaxAge: seconds, Path: "/", HttpOnly: true, Secure: strings.HasPrefix(s.origin, "https://"), SameSite: http.SameSiteLaxMode})
}
func (s *service) read(r *http.Request, name string) session {
	c, err := r.Cookie(name)
	if err != nil {
		return session{}
	}
	plain, err := s.unseal(name, c.Value)
	if err != nil {
		return session{}
	}
	raw, _ := b64.DecodeString(plain)
	var v session
	if json.Unmarshal(raw, &v) != nil || v.Expires <= now() {
		return session{}
	}
	return v
}
func (s *service) exchange(r *http.Request, code string) (session, error) {
	body, _ := json.Marshal(map[string]string{"client_id": env("WORKOS_CLIENT_ID"), "client_secret": env("WORKOS_API_KEY"), "grant_type": "authorization_code", "code": code})
	req, _ := http.NewRequestWithContext(r.Context(), "POST", "https://api.workos.com/user_management/authenticate", bytes.NewReader(body))
	req.Header.Set("Content-Type", "application/json")
	resp, err := s.client.Do(req)
	if err != nil {
		return session{}, err
	}
	defer resp.Body.Close()
	var data struct {
		User  struct{ ID string }
		Token string `json:"access_token"`
	}
	if resp.StatusCode != 200 || json.NewDecoder(io.LimitReader(resp.Body, 1<<20)).Decode(&data) != nil || data.User.ID == "" {
		return session{}, invalid
	}
	// Use the SID from the direct back-channel exchange for WorkOS logout.
	parts := strings.Split(data.Token, ".")
	if len(parts) != 3 {
		return session{}, invalid
	}
	raw, _ := b64.DecodeString(parts[1])
	var claims struct{ SID string }
	if json.Unmarshal(raw, &claims) != nil || claims.SID == "" {
		return session{}, invalid
	}
	return session{ID: data.User.ID, SID: claims.SID}, nil
}
func (s *service) auth(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Cache-Control", "no-store")
	q := r.URL.Query()
	redirect := func(to string) { http.Redirect(w, r, to, http.StatusSeeOther) }
	if !s.ready {
		redirect("/?setup=1")
		return
	}
	switch r.URL.Path {
	case "/api/login":
		state := rand.Text()
		s.cookie(w, "login", session{State: state}, 600)
		redirect("https://api.workos.com/user_management/authorize?" + url.Values{"client_id": {env("WORKOS_CLIENT_ID")}, "redirect_uri": {s.origin + "/api/callback"}, "response_type": {"code"}, "provider": {"authkit"}, "state": {state}}.Encode())
		return
	case "/api/callback":
		c := s.read(r, "login")
		s.cookie(w, "login", session{}, -1)
		if c.State == "" || q.Get("state") != c.State || q.Get("code") == "" {
			break
		}
		user, err := s.exchange(r, q.Get("code"))
		if err != nil {
			break
		}
		s.cookie(w, "session", user, 7*86400)
		redirect("/")
		return
	case "/api/last/callback":
		id := s.read(r, "session").ID
		flow := s.read(r, "last")
		s.cookie(w, "last", session{}, -1)
		if id == "" || flow.ID != id || q.Get("state") != flow.State || q.Get("token") == "" {
			break
		}
		var result struct{ Session struct{ Key, Name string } }
		if s.last(r.Context(), map[string]string{"method": "auth.getSession", "token": q.Get("token")}, &result) != nil || result.Session.Key == "" || result.Session.Name == "" {
			break
		}
		l := s.lock(id)
		l.Lock()
		defer l.Unlock()
		a, err := s.load(id)
		if err != nil {
			break
		}
		if a.Username != "" && !strings.EqualFold(a.Username, result.Session.Name) {
			redirect("/?view=connections&notice=switch")
			return
		}
		a.Username = result.Session.Name
		a.Last = s.seal(id+"/last", result.Session.Key)
		a.Issue = ""
		a.Checked = 0
		if s.save(id, a) != nil {
			break
		}
		if a.linked() && !a.Paused {
			_ = s.sync(r.Context(), id, &a)
		}
		redirect("/")
		return
	default:
		http.NotFound(w, r)
		return
	}
	redirect("/?notice=auth")
}
