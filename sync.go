package main

import (
	"context"
	"crypto/rand"
	"errors"
	"slices"
	"sort"
	"strings"
	"unicode"
)

const fortnight = 14 * 86400
const retry = "Sync failed. Needle will retry automatically."

type track struct {
	NeedsRemoteCheck bool `json:",omitempty"`
	observation
	Attempted                                  bool `json:",omitempty"`
	ID, Key, Artist, Album, Title, Art, Status string
	Seconds, Time                              int64
	Done                                       bool
}

func (p track) eligible() bool { return p.Artist != "" && p.Title != "" && p.Seconds > 30 }
func interval(age int64) int64 {
	switch {
	case age < 600:
		return 10
	case age < 3600:
		return 120
	case age < 10800:
		return 600
	case age < 86400:
		return 1800
	default:
		return 3600
	}
}
func identity(artist, title string) string {
	return strings.Map(func(c rune) rune {
		if unicode.IsPunct(c) || unicode.IsSpace(c) {
			return -1
		}
		return unicode.ToLower(c)
	}, artist+"\x00"+title)
}
func ids(rows []track) []string {
	result := make([]string, len(rows))
	for i, p := range rows {
		result[i] = p.ID
	}
	return result
}
func overlap(head []string, tracks []track) int {
	if head == nil {
		return 0
	}
	if len(head) == 0 {
		return len(tracks)
	}
outer:
	for i := range tracks {
		for j := 0; j < min(len(head), len(tracks)-i); j++ {
			if tracks[i+j].ID != head[j] {
				continue outer
			}
		}
		return i
	}
	return -1
}

// Assign an ID per occurrence, carrying it forward as Apple's newest-first window shifts.
func (a *account) align(rows []track) {
	if len(rows) == 0 {
		return
	}
	old := a.Window
	at := overlap(ids(old), rows)
	for i := range rows {
		if at >= 0 && i >= at && i-at < len(old) {
			prior := old[i-at]
			rows[i].Key = prior.Key
			rows[i].Time = prior.Time
			rows[i].Done = prior.Done
			rows[i].observation = prior.observation
			rows[i].Status = prior.Status
		} else {
			rows[i].Key = rand.Text()
		}
	}
	a.Window = slices.Clone(rows)
	if at >= 0 && len(rows)-at < len(old) {
		a.Window = append(a.Window, old[len(rows)-at:]...)
	}
	a.Window = a.Window[:min(len(a.Window), historyLimit)]
}
func (a *account) observe(rows []track, t int64) {
	if a.Activity == 0 {
		a.Activity = t
	}
	if len(rows) == 0 {
		if a.Head == nil {
			a.Head = []string{}
		}
		return
	}
	n := overlap(a.Head, rows)
	a.align(rows)
	a.Head = ids(rows[:min(len(rows), 30)])
	if n < 0 {
		a.LastPoll = t
		a.Activity = t
		a.Issue = "Apple history no longer overlaps the last check. Review history to recover missing plays."
		return
	}
	if n > 0 {
		a.Activity = t
		// Apple can report a song almost immediately after playback starts.
		// Only older tracks in a burst need duration-based reconstruction.
		if a.Window[0].Time == 0 {
			a.Window[0].Time = t
		}
	}
	// Review may already have assigned times inside this batch. Keep those
	// anchors fixed and estimate only the runs of untimed tracks between them.
	for i, end := 0, t; i < n; {
		if a.Window[i].Time != 0 {
			end = a.Window[i].Time
			i++
			continue
		}
		first := i
		for i < n && a.Window[i].Time == 0 {
			i++
		}
		var previous track
		if i < len(a.Window) {
			previous = a.Window[i]
		}
		if !estimateStarts(a.Window[first:i], previous, end) {
			a.Issue = "Play times are too close together. Review history to add these tracks."
		}
	}
	a.classify(n, t)
}

// Apple returns newest first. When the full durations don't fit between
// observations, share the available time proportionally with the preceding
// track. Reserve one second per start so even a burst stays in order.
func estimateStarts(rows []track, previous track, end int64) bool {
	duration := func(p track) int64 {
		if p.Seconds > 0 {
			return p.Seconds
		}
		return 180
	}
	total := duration(previous)
	for _, p := range rows {
		total += duration(p)
	}
	span := end - previous.Time
	count := int64(len(rows) + 1)
	compress := previous.Time > 0 && span < total
	if compress && span < count {
		return false
	}
	cursor := end
	for i, p := range rows {
		length := duration(p)
		if compress {
			length = 1 + (span-count)*(length-1)/(total-count)
		}
		cursor -= length
		rows[i].Time = cursor
	}
	return true
}

func abs(n int64) int64 {
	if n < 0 {
		return -n
	}
	return n
}

// Reconcile one-to-one. An approximate timestamp can veto an automatic
// submission, but is never treated as an exact match.
func compare(rows []track, past []entry, t int64) []track {
	out := slices.Clone(rows)
	type edge struct {
		i, j     int
		distance int64
	}
	var edges []edge
	byName := map[string][]int{}
	counts := map[string]int{}
	for j, p := range past {
		k := identity(p.Artist, p.Title)
		byName[k] = append(byName[k], j)
	}
	for i := range out {
		p := &out[i]
		k := identity(p.Artist, p.Title)
		counts[k]++
		switch {
		case p.Done:
			p.Status = "Already counted"
		case p.Decision == waiting:
			p.Status = waiting
		case !p.eligible():
			p.Status = "Ineligible"
		case p.Time == 0 && p.Status == "Possible match":
			continue
		case p.Time == 0:
			p.Status = "Time needed"
		case p.Time <= t-fortnight || p.Time > t:
			p.Status = "Outside window"
		default:
			p.Status = "Missing"
		}
		if p.Time == 0 {
			continue
		}
		for _, j := range byName[k] {
			d := abs(p.Time - past[j].Time)
			if d <= max(300, p.Seconds) {
				edges = append(edges, edge{i, j, d})
			}
		}
	}
	sort.SliceStable(edges, func(i, j int) bool { return edges[i].distance < edges[j].distance })
	used, matched := make([]bool, len(past)), make([]bool, len(rows))
	for _, e := range edges {
		if used[e.j] || matched[e.i] {
			continue
		}
		used[e.j] = true
		matched[e.i] = true
		p := &out[e.i]
		if p.Status == "Missing" {
			if e.distance <= 30 {
				p.Status = "Already counted"
			} else {
				p.Status = "Possible match"
			}
		}
	}
	// Only infer historical times between unique anchors whose elapsed time
	// agrees with the combined durations. No assumption of continuous playback elsewhere.
	anchor := -1
	for i := range out {
		p := &out[i]
		k := identity(p.Artist, p.Title)
		if indices := byName[k]; p.Status == "Time needed" && len(indices) > 0 {
			p.Status = "Possible match"
			if len(indices) == 1 && counts[k] == 1 {
				p.Time = past[indices[0]].Time
				p.Status = "Likely match"
			}
		}
		if (p.Status != "Already counted" && p.Status != "Likely match") || p.Time == 0 {
			continue
		}
		if anchor >= 0 {
			cursor := out[anchor].Time
			for j := anchor + 1; j <= i; j++ {
				cursor -= out[j].Seconds
			}
			if abs(cursor-p.Time) <= 30 {
				cursor = out[anchor].Time
				for j := anchor + 1; j < i; j++ {
					cursor -= out[j].Seconds
					if out[j].Status == "Time needed" && cursor > t-fortnight {
						out[j].Time = cursor
						out[j].Status = "Missing"
					}
				}
			}
		}
		anchor = i
	}
	return out
}
func (a *account) mark(p track) {
	for i := range a.Window {
		if a.Window[i].Key == p.Key {
			a.Window[i].Done = true
			a.Window[i].Time = p.Time
		}
	}
	a.Ledger = append(a.Ledger, entry{p.Key, p.Title, p.Artist, p.Time})
}
func (a *account) reconcile(rows []track, past []entry, t int64) []track {
	seen := map[string]bool{}
	type stamp struct {
		name string
		time int64
	}
	recorded := map[stamp]bool{}
	known := map[string]bool{}
	for _, e := range a.Ledger {
		seen[e.Key] = true
		name := identity(e.Artist, e.Title)
		known[name] = true
		recorded[stamp{name, e.Time}] = true
	}
	rows = slices.Clone(rows)
	for i, p := range rows {
		name := identity(p.Artist, p.Title)
		if seen[p.Key] || recorded[stamp{name, p.Time}] {
			rows[i].Done = true
		} else if p.Time == 0 && known[name] {
			rows[i].Status = "Possible match"
		}
	}
	// An earlier play already attributed to Needle must not consume a
	// second occurrence of that same song on the next poll.
	past = slices.DeleteFunc(slices.Clone(past), func(e entry) bool {
		return recorded[stamp{identity(e.Artist, e.Title), e.Time}]
	})
	return compare(rows, past, t)
}
func (s *service) flush(ctx context.Context, id string, a *account, t int64) error {
	if len(a.Pending) == 0 {
		return s.save(id, *a)
	}
	past, err := s.remote(ctx, id, a, max(t-fortnight, a.Pending[0].Time-1800), t)
	local := errors.Is(err, localHistory)
	if err != nil && !local {
		return err
	}
	checked := a.reconcile(a.Pending, past, t)
	a.Pending = nil
	queued := map[string]bool{}
	for _, p := range checked {
		switch p.Status {
		case "Missing":
			if p.Key != "" && queued[p.Key] {
				continue
			}
			queued[p.Key] = true
			if local && p.Attempted {
				// The last write may have succeeded even if its response was lost.
				// Keep this occurrence available for manual verification.
				for i := range a.Window {
					if a.Window[i].Key == p.Key {
						a.Window[i].Decision = "Delivery uncertain"
						a.Window[i].Time = p.Time
						a.Window[i].Dismissed = false
					}
				}
				a.Issue = "A previous submission could not be verified. Check Last.fm before adding it from Review history."
				continue
			}
			if local && p.NeedsRemoteCheck {
				a.Issue = "History access changed. Check Last.fm and select missing plays again."
				continue
			}
			a.Pending = append(a.Pending, p)
		case "Already counted":
			if !p.Done {
				a.mark(p)
			}
		case "Possible match":
			a.Issue = "Possible duplicate held for review."
		}
	}
	for len(a.Pending) > 0 {
		batch := a.Pending[:min(50, len(a.Pending))]
		for i := range batch {
			batch[i].Attempted = true
		}
		if err = s.save(id, *a); err != nil {
			return err
		}
		ok, err := s.submit(ctx, id, a, batch)
		if err != nil {
			if errors.Is(err, lastExpired) || errors.Is(err, lastRejected) {
				for i := range batch {
					batch[i].Attempted = false
				}
			}
			return err
		}
		for i, p := range batch {
			p.Attempted = false
			p.NeedsRemoteCheck = false
			if !ok[i] {
				a.Issue = "Last.fm ignored some tracks."
				continue
			}
			a.mark(p)
			a.Total++
			a.Recent = append(a.Recent, p)
		}
		sort.SliceStable(a.Recent, func(i, j int) bool { return a.Recent[i].Time > a.Recent[j].Time })
		a.Recent = a.Recent[:min(30, len(a.Recent))]
		a.Pending = a.Pending[len(batch):]
	}
	return s.save(id, *a)
}
func (s *service) failure(id string, a *account, err error) error {
	a.Issue = retry
	if errors.Is(err, appleExpired) || errors.Is(err, lastExpired) || errors.Is(err, throttled) {
		a.Issue = err.Error()
	}
	return s.save(id, *a)
}
func (s *service) sync(ctx context.Context, id string, a *account) error {
	t := now()
	var live track
	a.Checked = t
	a.Issue = ""
	a.Ledger = slices.DeleteFunc(a.Ledger, func(e entry) bool { return e.Time <= t-fortnight })
	if len(a.Pending) == 0 {
		token, err := s.unseal(id+"/apple", a.Apple)
		if err != nil {
			return err
		}
		rows, err := s.apple(ctx, token, a.Head, false)
		if err != nil {
			return s.failure(id, a, err)
		}
		t = now()
		a.Checked = t
		fresh := a.PublishNowPlaying && !a.Paused && len(a.Head) > 0 && a.LastPoll > 0 &&
			t >= a.LastPoll && t-a.LastPoll <= 30 && overlap(a.Head, rows) == 1
		a.observe(rows, t)
		if fresh && a.Window[0].Decision == waiting {
			live = a.Window[0]
		}
	}
	if err := s.flush(ctx, id, a, t); err != nil {
		return s.failure(id, a, err)
	}
	// Save the new head first. A transient status should never enter the
	// durable scrobble queue or be replayed after a restart.
	if live.Key != "" && now()-live.First <= 10 {
		s.publishPlaying(ctx, id, a.Last, live)
	}
	return nil
}
func (s *service) review(ctx context.Context, id string, a *account, scan bool) ([]track, error) {
	rows := a.Window
	if scan {
		token, err := s.unseal(id+"/apple", a.Apple)
		if err != nil {
			return nil, err
		}
		rows, err = s.apple(ctx, token, nil, true)
		if err != nil {
			return nil, err
		}
		if len(rows) > 0 {
			a.observe(rows, now())
		}
		rows = a.Window
	}
	t := now()
	past, err := s.remote(ctx, id, a, t-fortnight, t)
	if err != nil && !errors.Is(err, localHistory) {
		return nil, err
	}
	return a.reconcile(rows, past, t), nil
}
