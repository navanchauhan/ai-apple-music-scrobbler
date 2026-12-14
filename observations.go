package main

const historyLimit = 300
const waiting = "Observing"

type observation struct {
	Before, First, Replaced int64
	Batch                   int
	Decision                string
	Dismissed               bool
}

func (p track) held(t int64) bool {
	return (p.First > 0 || p.Decision == "Delivery uncertain") && !p.Done && !p.Dismissed && p.eligible() && p.Decision != waiting && p.Decision != "Estimated play" && (p.Time == 0 || p.Time > t-fortnight)
}

func (p track) threshold() int64 { return min(240, (p.Seconds+1)/2) }

func (a account) frequency(t int64) string {
	seconds := interval(t - a.Activity)
	if seconds < 60 {
		return number(seconds) + " seconds"
	}
	return number(seconds/60) + " minutes"
}

// Poll times bracket changes in Apple's list, not playback on the device.
// The most recent song can remain at the top after playback stops.
func (a *account) classify(n int, t int64) {
	if n < len(a.Window) {
		prior := &a.Window[n]
		if prior.First > 0 && prior.Replaced == 0 && n > 0 {
			prior.Replaced = t
		}
		if prior.Decision == waiting && !prior.Done {
			switch {
			case a.LastPoll == 0 || t-a.LastPoll > 90:
				prior.Decision = "Polling gap"
			case n > 0 && prior.Before > 0 && t-prior.Before < prior.threshold():
				prior.Decision = "Likely skip"
			case n > 0 && a.LastPoll-prior.First < prior.threshold():
				prior.Decision = "Uncertain transition"
			case t-prior.First >= prior.threshold():
				prior.Decision = "Estimated play"
				a.Pending = append(a.Pending, *prior)
			}
		}
	}
	for i := 0; i < n; i++ {
		p := &a.Window[i]
		p.observation = observation{First: t, Before: a.LastPoll, Batch: n}
		if i > 0 {
			p.Replaced = t
		}
		switch {
		case p.Done:
			p.Decision = "Already counted"
		case !p.eligible():
			p.Decision = "Ineligible"
		case n > 1:
			p.Decision = "Batch arrival"
		case p.Time == 0:
			p.Decision = "Time needed"
		default:
			p.Decision = waiting
		}
	}
	a.LastPoll = t
}
