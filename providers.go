package main

import (
	"context"
	"crypto/ecdsa"
	"crypto/md5"
	"crypto/rand"
	"crypto/sha256"
	"crypto/x509"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"io"
	"log"
	"net/http"
	"net/url"
	"sort"
	"strconv"
	"strings"
	"time"
)

var appleExpired = errors.New("Reconnect Apple Music")
var lastExpired = errors.New("Reconnect Last.fm")
var lastRejected = errors.New("Last.fm rejected the request")
var localHistory = errors.New("Last.fm history unavailable for this API key")
var invalid = errors.New("invalid provider response")

func encoded(v any) string { data, _ := json.Marshal(v); return b64.EncodeToString(data) }
func (s *service) developer(web bool) (string, error) {
	block, _ := pem.Decode([]byte(strings.ReplaceAll(env("APPLE_PRIVATE_KEY"), "\\n", "\n")))
	if block == nil {
		return "", invalid
	}
	key, err := x509.ParsePKCS8PrivateKey(block.Bytes)
	if err != nil {
		return "", err
	}
	k, ok := key.(*ecdsa.PrivateKey)
	if !ok || k.Curve.Params().Name != "P-256" {
		return "", invalid
	}
	claims := map[string]any{"iss": env("APPLE_TEAM_ID"), "iat": now(), "exp": now() + 3600}
	if web {
		claims["origin"] = []string{s.origin}
	}
	jwt := encoded(map[string]string{"alg": "ES256", "kid": env("APPLE_KEY_ID")}) + "." + encoded(claims)
	hash := sha256.Sum256([]byte(jwt))
	r, t, err := ecdsa.Sign(rand.Reader, k, hash[:])
	if err != nil {
		return "", err
	}
	sig := make([]byte, 64)
	r.FillBytes(sig[:32])
	t.FillBytes(sig[32:])
	return jwt + "." + b64.EncodeToString(sig), nil
}
func (s *service) apple(ctx context.Context, token string, head []string, all bool) ([]track, error) {
	dev, err := s.developer(false)
	if err != nil {
		return nil, err
	}
	var tracks []track
	seen := map[string]bool{}
	offset := ""
	for range historyLimit / 30 {
		if seen[offset] {
			break
		}
		seen[offset] = true
		endpoint := "https://api.music.apple.com/v1/me/recent/played/tracks?types=songs&limit=30"
		if offset != "" {
			endpoint += "&offset=" + url.QueryEscape(offset)
		}
		req, _ := http.NewRequestWithContext(ctx, "GET", endpoint, nil)
		req.Header.Set("Authorization", "Bearer "+dev)
		req.Header.Set("Music-User-Token", token)
		if err := s.budget.wait(ctx); err != nil {
			return nil, err
		}
		start := time.Now()
		resp, err := s.client.Do(req)
		s.budget.record(start, resp, err)
		if err != nil {
			log.Print("Apple history request failed: transport error")
			return nil, err
		}
		if resp.StatusCode == 429 {
			resp.Body.Close()
			return nil, throttled
		}
		var result struct {
			Next string
			Data []struct {
				ID         string
				Attributes struct {
					Name, AlbumName, ArtistName string
					DurationInMillis            int64
					Artwork                     struct{ URL string }
				}
			}
		}
		err = json.NewDecoder(io.LimitReader(resp.Body, 4<<20)).Decode(&result)
		resp.Body.Close()
		if resp.StatusCode != 200 || err != nil || result.Data == nil {
			log.Printf("Apple history request failed: HTTP %d, invalid payload=%t", resp.StatusCode, err != nil || result.Data == nil)
		}
		if resp.StatusCode == 401 || resp.StatusCode == 403 {
			return nil, appleExpired
		}
		if resp.StatusCode != 200 || err != nil || result.Data == nil {
			return nil, invalid
		}
		for _, item := range result.Data {
			a := item.Attributes
			if item.ID == "" {
				return nil, invalid
			}
			art := strings.NewReplacer("{w}", "100", "{h}", "100").Replace(a.Artwork.URL)
			u, err := url.Parse(art)
			if err != nil || u.Scheme != "https" || !strings.HasSuffix(u.Hostname(), ".mzstatic.com") {
				art = ""
			}
			tracks = append(tracks, track{ID: item.ID, Title: a.Name, Artist: a.ArtistName, Album: a.AlbumName, Seconds: a.DurationInMillis / 1000, Art: art})
		}
		if len(result.Data) == 0 || result.Next == "" || (!all && (len(head) == 0 || overlap(head, tracks) >= 0)) {
			break
		}
		// Only carry the offset over to the fixed Apple endpoint.
		u, err := url.Parse(result.Next)
		if err != nil {
			break
		}
		offset = u.Query().Get("offset")
		if offset == "" {
			break
		}
	}
	return tracks, nil
}

func (s *service) localOnly() bool {
	return s.historyMode == "local" || s.recheckHistory.Load() > now()
}

func (s *service) last(ctx context.Context, fields map[string]string, out any) error {
	history := fields["method"] == "user.getRecentTracks"
	if history && s.localOnly() {
		return localHistory
	}
	fields["api_key"] = env("LASTFM_KEY")
	var keys []string
	for k := range fields {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	params := url.Values{}
	var sign strings.Builder
	for _, k := range keys {
		sign.WriteString(k)
		sign.WriteString(fields[k])
		params.Set(k, fields[k])
	}
	sign.WriteString(env("LASTFM_SECRET"))
	// Last.fm requires MD5 for its request signature.
	params.Set("api_sig", fmt.Sprintf("%x", md5.Sum([]byte(sign.String()))))
	params.Set("format", "json")
	req, _ := http.NewRequestWithContext(ctx, "POST", "https://ws.audioscrobbler.com/2.0/", strings.NewReader(params.Encode()))
	req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	resp, err := s.client.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	data, err := io.ReadAll(io.LimitReader(resp.Body, 5<<20))
	if err != nil {
		return err
	}
	var status struct{ Error int }
	if json.Unmarshal(data, &status) != nil {
		return invalid
	}
	if status.Error == 9 {
		return lastExpired
	}
	// Code 33 is specific to Pro-only methods. Never downgrade on a generic
	// 403, a rate limit, an invalid session or an incomplete response.
	if history && status.Error == 33 && (resp.StatusCode == http.StatusForbidden || resp.StatusCode == 200) && s.historyMode == "auto" {
		s.recheckHistory.Store(now() + 3600)
		log.Print("Last.fm history requires Pro. Using local matching for an hour.")
		return localHistory
	}
	if status.Error != 0 {
		return lastRejected
	}
	if resp.StatusCode != 200 {
		return invalid
	}
	return json.Unmarshal(data, out)
}
func number(i int64) string { return strconv.FormatInt(i, 10) }
func (s *service) remote(ctx context.Context, id string, a *account, from, to int64) ([]entry, error) {
	sk, err := s.unseal(id+"/last", a.Last)
	if err != nil {
		return nil, err
	}
	var rows []entry
	for page := 1; page <= 20; page++ {
		var data struct {
			RecentTracks struct {
				Attr struct {
					Pages json.Number `json:"totalPages"`
				} `json:"@attr"`
				Track []struct {
					Name   string
					Artist struct {
						Text string `json:"#text"`
					}
					Date struct{ UTS json.Number }
					Attr struct{ Nowplaying string } `json:"@attr"`
				}
			}
		}
		err = s.last(ctx, map[string]string{"method": "user.getRecentTracks", "user": a.Username, "sk": sk, "limit": "200", "from": number(from), "to": number(to), "page": strconv.Itoa(page)}, &data)
		if err != nil {
			return nil, err
		}
		r := data.RecentTracks
		if r.Track == nil {
			return nil, invalid
		}
		for _, item := range r.Track {
			if item.Attr.Nowplaying == "true" {
				continue
			}
			ts, err := item.Date.UTS.Int64()
			if err != nil || item.Name == "" || item.Artist.Text == "" {
				return nil, invalid
			}
			rows = append(rows, entry{Title: item.Name, Artist: item.Artist.Text, Time: ts})
		}
		pages, err := r.Attr.Pages.Int64()
		if err != nil {
			return nil, invalid
		}
		if int64(page) >= pages {
			return rows, nil
		}
	}
	return nil, invalid
}

type resultRow struct{ IgnoredMessage struct{ Code json.Number } }

func (s *service) submit(ctx context.Context, id string, a *account, batch []track) ([]bool, error) {
	sk, err := s.unseal(id+"/last", a.Last)
	if err != nil {
		return nil, err
	}
	fields := map[string]string{"method": "track.scrobble", "sk": sk}
	for i, p := range batch {
		for k, v := range map[string]string{"track": p.Title, "artist": p.Artist, "album": p.Album, "duration": number(p.Seconds), "timestamp": number(p.Time)} {
			if v != "" {
				fields[fmt.Sprintf("%s[%d]", k, i)] = v
			}
		}
	}
	var data struct {
		Scrobbles struct{ Scrobble json.RawMessage }
	}
	if err = s.last(ctx, fields, &data); err != nil {
		return nil, err
	}
	raw := data.Scrobbles.Scrobble
	var rows []resultRow
	if len(raw) > 0 && raw[0] == '{' {
		rows = make([]resultRow, 1)
		err = json.Unmarshal(raw, &rows[0])
	} else {
		err = json.Unmarshal(raw, &rows)
	}
	if err != nil || len(rows) != len(batch) {
		return nil, invalid
	}
	accepted := make([]bool, len(rows))
	for i, r := range rows {
		code, err := r.IgnoredMessage.Code.Int64()
		if err != nil {
			return nil, invalid
		}
		accepted[i] = code == 0
	}
	return accepted, nil
}
