package main

import (
	"context"
	"errors"
	"fmt"
	"log"
	"net/http"
	"strconv"
	"sync"
	"time"
)

var throttled = errors.New("Apple Music is rate limiting requests. Needle will retry automatically.")

// One gate for every server-side Apple request, including pagination and manual scans.
type appleBudget struct {
	mu                                   sync.Mutex
	spacing                              time.Duration
	next, blocked                        time.Time
	strikes                              int
	requests, completed, limited, failed int
	latency                              time.Duration
}

func (b *appleBudget) configure(value string) error {
	if value == "" {
		value = "5"
	}
	rate, err := strconv.Atoi(value)
	if err != nil || rate < 1 || rate > 1000 {
		return fmt.Errorf("APPLE_REQUESTS_PER_SECOND must be between 1 and 1000")
	}
	b.spacing = (time.Second + time.Duration(rate) - 1) / time.Duration(rate)
	return nil
}

func (b *appleBudget) wait(ctx context.Context) error {
	for {
		b.mu.Lock()
		t := time.Now()
		if t.Before(b.blocked) {
			b.mu.Unlock()
			return throttled
		}
		wait := b.next.Sub(t)
		if wait <= 0 {
			b.next = t.Add(b.spacing << min(b.strikes, 4))
			b.requests++
			b.mu.Unlock()
			return nil
		}
		b.mu.Unlock()
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-time.After(wait):
		}
	}
}

func (b *appleBudget) record(start time.Time, resp *http.Response, err error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	t := time.Now()
	b.latency += t.Sub(start)
	b.completed++
	if err != nil || resp.StatusCode != 200 {
		b.failed++
	}
	if err != nil {
		return
	}
	if resp.StatusCode == 429 {
		b.limited++
		if !t.Before(b.blocked) {
			b.strikes = min(6, b.strikes+1)
		}
		until := t.Add(30 * time.Second << max(0, b.strikes-1))
		raw := resp.Header.Get("Retry-After")
		if sec, e := strconv.ParseUint(raw, 10, 32); e == nil {
			if retry := t.Add(time.Duration(sec) * time.Second); retry.After(until) {
				until = retry
			}
		} else if date, e := http.ParseTime(raw); e == nil && date.After(until) {
			until = date
		}
		if until.After(b.blocked) {
			b.blocked = until
		}
		log.Printf("Apple Music HTTP 429, backing off until %s", b.blocked.UTC().Format(time.RFC3339))
	} else if resp.StatusCode == 200 && b.strikes > 0 && start.After(b.blocked.Add(time.Minute)) {
		b.strikes--
		b.blocked = t
	}
}

func (b *appleBudget) report() {
	b.mu.Lock()
	defer b.mu.Unlock()
	if b.requests+b.completed == 0 {
		return
	}
	log.Printf("Apple Music last minute: requests=%d failures=%d throttled=%d mean_latency_ms=%d", b.requests, b.failed, b.limited, (b.latency / time.Duration(max(b.completed, 1))).Milliseconds())
	b.requests, b.completed, b.failed, b.limited, b.latency = 0, 0, 0, 0, 0
}
