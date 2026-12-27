#!/usr/bin/env python3
"""Show that the judge can say no: break the original in one place at a time and expect a named check to fail.

Exit codes: 0 every broken program was rejected by the check named for it, 1 otherwise.
"""

import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from reference import build, source

HERE = Path(__file__).resolve().parent

# name, the check that must fail, then (file, old, new)
MUTANTS = [
    ("scrobbles after a quarter of the track", "detect.thresholds", ("observations.go", "(p.Seconds+1)/2", "(p.Seconds+1)/4")),
    ("sends skipped tracks", "detect.likely_skip", ("observations.go", 'prior.Decision = "Likely skip"', 'prior.Decision = "Estimated play"; a.Pending = append(a.Pending, *prior)')),
    ("sends whole batches", "detect.batches_wait_for_review", ("observations.go", "case n > 1:", "case n > 100:")),
    ("ignores a long gap between checks", "detect.polling_gap", ("observations.go", "t-a.LastPoll > 90", "t-a.LastPoll > 9000")),
    ("imports the first history it sees", "connect.first_connection", ("web.go", "a.Head = ids(rows)", "a.Head = []string{}")),
    ("guesses after losing its place", "detect.lost_overlap", ("sync.go", "		a.Issue = \"Apple history no longer overlaps the last check. Review history to recover missing plays.\"\n", "")),
    ("one Last.fm play hides two", "match.one_play_matches_once", ("sync.go", "used[e.j] = true", "used[e.j] = false")),
    ("treats a near time as the same play", "match.closeness", ("sync.go", "e.distance <= 30", "e.distance <= 300")),
    ("compares names literally", "match.names_ignore_case_spacing_and_punctuation", ("sync.go", "unicode.IsPunct(c) || unicode.IsSpace(c)", "false")),
    ("invents times between plays", "match.times_are_not_invented", ("sync.go", "abs(cursor-p.Time) <= 30", "abs(cursor-p.Time) <= 3000")),
    ("reads one page of history", "match.long_histories_are_read_in_full", ("providers.go", "int64(page) >= pages", "page >= 1 || int64(page) >= pages")),
    ("forgets its own ledger", "match.the_ledger_and_the_window", ("sync.go", "seen[p.Key] || recorded[stamp{name, p.Time}]", "false")),
    ("sends 100 plays at once", "submit.batches_of_fifty", ("sync.go", "a.Pending[:min(50, len(a.Pending))]", "a.Pending[:min(100, len(a.Pending))]")),
    ("resends when a reply is lost", "submit.lost_reply_without_history", ("sync.go", "if local && p.Attempted {", "if false {")),
    ("counts plays Last.fm ignored", "submit.ignored_plays", ("providers.go", "accepted[i] = code == 0", "accepted[i] = code >= 0")),
    ("retries every few seconds", "submit.lost_reply_is_not_sent_twice", ("main.go", "return a.Checked + 120", "return a.Checked + 10")),
    ("sends when history cannot be read", "failures.other_history_errors_stop_sending", ("providers.go", "status.Error == 33 && (resp.StatusCode == http.StatusForbidden || resp.StatusCode == 200)", "status.Error != 0")),
    ("keeps asking a rate-limited service", "failures.rate_limits", ("budget.go", "if t.Before(b.blocked) {", "if false {")),
    ("ignores the request pace", "failures.request_pace", ("budget.go", "b.next = t.Add(b.spacing << min(b.strikes, 4))", "b.next = t")),
    ("accepts posts from other sites", "auth.cross_site_posts", ("main.go", 'r.Method == "POST" && r.Header.Get("Origin") != s.origin', "false")),
    ("skips the sign-in state", "auth.sign_in_refused", ("auth.go", 'c.State == "" || q.Get("state") != c.State || q.Get("code") == ""', 'c.State == "never" || q.Get("code") == ""')),
    ("links another person's return", "connect.last_connection_refused", ("auth.go", 'flow.ID != id || q.Get("state") != flow.State', 'flow.ID == "never"')),
    ("switches accounts silently", "connect.last_connection_refused", ("auth.go", "!strings.EqualFold(a.Username, result.Session.Name)", "false")),
    ("stores credentials unencrypted", "connect.first_connection", ("main.go", "s.box.Seal(nil, nil, []byte(text), []byte(scope))", "append([]byte(scope), text...)"), ("main.go", "raw, err := s.box.Open(nil, nil, data, []byte(scope))", 'raw, err := []byte(strings.TrimPrefix(string(data), scope)), error(nil)')),
    ("disconnects without asking", "connect.disconnect", ("web.go", 'op == "disconnect" && v.Get("confirm") == "yes"', 'op == "disconnect"')),
    ("resumes where it left off", "review.pausing", ("web.go", "		a.Head = nil\n		a.Pending = nil", "		a.Pending = nil"), ("web.go", "		a.Head = nil\n		a.Activity = 0", "		a.Activity = 0")),
    ("skips the local check", "review.reviewing_without_history", ("web.go", '(s.localOnly() || a.LocalScan) && v.Get("local-check") != "yes"', "false")),
    ("prints names as markup", "review.names_are_not_markup", ("web.go", '"canAdd": func', '"raw": func(s string) template.HTML { return template.HTML(s) }, "canAdd": func'), ("templates/journal.html", "<td>{{.Title}}<span", "<td>{{raw .Title}}<span")),
    ("shares without permission", "live.sharing_what_is_playing", ("sync.go", "a.PublishNowPlaying && !a.Paused", "!a.Paused")),
    ("shows pictures from anywhere", "live.playback_from_last_fm", ("playing.go", 'u.Scheme == "https" && u.User == nil && (u.Host == "lastfm.freetls.fastly.net" || u.Host == "lastfm-img2.akamaized.net" || strings.HasSuffix(u.Host, ".last.fm"))', 'u.Scheme != ""')),
    ("revives old calibration plays", "storage.old_data_file", ("main.go", 'a.Window[i].Decision == "Experiment"', "false")),
    ("lets the file beat the environment", "operations.settings_file_and_shutdown", ("main.go", "godotenv.Load()", "godotenv.Overload()")),
    ("shows every table column on a phone", "layout.journal_table_folds", ("public/journal.css", "@media (max-width: 72rem)", "@media (max-width: 1rem)")),
    ("keeps the rail on a phone", "layout.desktop_and_phone", ("public/style.css", "@media (max-width: 48rem)", "@media (max-width: 1rem)")),
    ("uses a different palette", "layout.colour_and_type", ("public/theme.css", "--rail: #164c62;", "--rail: #5b2333;")),
    ("looks different", "visual.looks_like_the_reference", ("public/theme.css", "--paper: #f7f2e9;", "--paper: #ffffff;"), ("public/theme.css", "--rail: #164c62;", "--rail: #222222;")),
    ("spins for people who asked it not to", "layout.the_record", ("public/journal.css", "@media (prefers-reduced-motion: no-preference)", "@media all")),
    ("asks while the tab is hidden", "layout.playback_refreshes_itself", ("public/playing.js", "if (document.hidden) return;", "")),
    ("does not notice a blocked window", "musickit.apple_window_problems", ("public/music.js", "attempt.popup === null", "false")),
]


def attempt(item, tree, folder, seed):
    number, (name, target, *changes) = item
    try:
        app = build(tree, Path(folder, str(number)), changes)
    except (subprocess.CalledProcessError, SystemExit) as error:
        return name, target, "error", str(error)
    report = Path(folder, f"{number}.json")
    done = subprocess.run([sys.executable, HERE / "judge.py", "--app", app, "--json", report, "--seed", seed, target],
                          capture_output=True, text=True)
    if not report.exists():
        return name, target, "error", done.stdout + done.stderr
    result = json.loads(report.read_text())["results"][0]
    return name, target, result["status"], result["detail"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*", help="only faults whose name contains one of these")
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--json", type=Path)
    options = parser.parse_args()
    items = [(i, m) for i, m in enumerate(MUTANTS) if not options.names or any(n in m[0] for n in options.names)]
    survivors, rows = 0, []
    with tempfile.TemporaryDirectory(prefix="needle-mutants-") as folder:
        tree = Path(folder, "source")
        source(tree)
        build(tree, Path(folder, "warm"))
        with ThreadPoolExecutor(options.jobs) as pool:
            for name, target, status, detail in pool.map(lambda i: attempt(i, tree, folder, "mutants"), items):
                rejected = status == "failed"
                survivors += not rejected
                rows.append({"fault": name, "check": target, "rejected": rejected, "because": detail[:300]})
                print(f"{'rejected' if rejected else 'SURVIVED'}  {name}  [{target}]\n          {detail[:160]!r}", flush=True)
    print(f"{len(items) - survivors} of {len(items)} broken programs rejected")
    if options.json:
        options.json.write_text(json.dumps(rows, indent=1) + "\n")
    return 1 if survivors else 0


if __name__ == "__main__":
    raise SystemExit(main())
