package main

import (
	"net/http"
	"path/filepath"
	"testing"
	"time"
)

func TestSkipWindows(t *testing.T) {
	for _, tc := range []struct {
		gap  int64
		want string
	}{{30, "Likely skip"}, {60, "Uncertain transition"}, {100, "Polling gap"}} {
		var a account
		a.observe([]track{song("base")}, 1000)
		a.observe([]track{song("short"), song("base")}, 1030)
		a.observe([]track{song("next"), song("short"), song("base")}, 1030+tc.gap)
		p := a.Window[1]
		if p.Decision != tc.want || p.First != 1030 || p.Before != 1000 || p.Replaced != 1030+tc.gap || len(a.Pending) > 0 {
			t.Fatal(p)
		}
		got := a.reconcile(a.Window, nil, 1200)
		if got[1].Status != "Missing" || got[0].Status != waiting {
			t.Fatal(got)
		}
	}
}

func TestThresholdAndDurableObservation(t *testing.T) {
	s := setup(t)
	for _, seconds := range []int64{31, 181, 540} {
		p := song("song")
		p.Seconds = seconds
		var a account
		a.observe([]track{song("a")}, 1000)
		a.observe([]track{p, song("a")}, 1030)
		if e := s.save("test", a); e != nil {
			t.Fatal(e)
		}
		a, e := s.load("test")
		if e != nil {
			t.Fatal(e)
		}
		limit := min(240, (seconds+1)/2)
		for dt := int64(1); dt < limit; dt += 10 {
			a.observe([]track{p, song("a")}, 1030+dt)
			if len(a.Pending) > 0 {
				t.Fatal("early submission")
			}
		}
		a.observe([]track{p, song("a")}, 1030+limit)
		a.observe([]track{p, song("a")}, 1060+limit)
		if len(a.Pending) != 1 || a.Pending[0].First != 1030 || a.Pending[0].Time != 1030 {
			t.Fatal(a.Pending)
		}
	}
}

func TestFirstDetectionAcrossRestart(t *testing.T) {
	path := filepath.Join(t.TempDir(), "observations.sqlite")
	s, err := openService(path)
	if err != nil {
		t.Fatal(err)
	}
	old := song("old")
	old.Decision = "Experiment"
	old.First = 1000
	a := account{Apple: "apple", Last: "last", Head: []string{"old"}, Window: []track{old}, Checked: 1010, LastPoll: 1000}
	a.observe([]track{song("new"), song("old")}, 1010)
	if err = s.save("listener", a); err != nil {
		t.Fatal(err)
	}
	if err = s.db.Close(); err != nil {
		t.Fatal(err)
	}
	s, err = openService(path)
	if err != nil {
		t.Fatal(err)
	}
	defer s.db.Close()
	var due int64
	if err = s.db.QueryRow("SELECT due FROM listeners").Scan(&due); err != nil || due != 1020 {
		t.Fatal(due, err)
	}
	a, err = s.load("listener")
	if err != nil {
		t.Fatal(err)
	}
	for at := int64(1020); at <= 1100; at += 10 {
		a.observe([]track{song("new"), song("old")}, at)
	}
	if !a.Window[1].Dismissed || len(a.Pending) != 1 || a.Pending[0].Time != 1010 || a.Pending[0].Title != "new" {
		t.Fatal(a.Window)
	}
}

func TestAppleBudget(t *testing.T) {
	s := setup(t)
	calls := 0
	s.client.Transport = transport(func(r *http.Request) (*http.Response, error) {
		calls++
		resp, _ := reply("{}")
		resp.StatusCode = 429
		resp.Header.Set("Retry-After", "75")
		return resp, nil
	})
	start := time.Now()
	for range 2 {
		if _, err := s.apple(t.Context(), "token", nil, false); err != throttled {
			t.Fatal(err)
		}
	}
	b := &s.budget
	if calls != 1 || b.limited != 1 || b.requests != 1 || b.blocked.Before(start.Add(75*time.Second)) {
		t.Fatal("cooldown failed")
	}
	b.blocked = time.Time{}
	b.record(time.Now(), &http.Response{StatusCode: 429}, nil)
	if b.blocked.Before(start.Add(time.Minute)) || b.strikes != 2 {
		t.Fatal("backoff failed")
	}
	b.blocked = time.Now().Add(-2 * time.Minute)
	b.record(time.Now(), &http.Response{StatusCode: 200}, nil)
	if b.strikes != 1 {
		t.Fatal("did not recover slowly")
	}
	if b.configure("0") == nil || b.configure("10") != nil || b.spacing != 100*time.Millisecond {
		t.Fatal("rate config")
	}
}
