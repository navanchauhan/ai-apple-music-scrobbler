package main

import (
	"context"
	"crypto/aes"
	"crypto/cipher"
	"crypto/rand"
	"database/sql"
	"embed"
	"encoding/base64"
	"encoding/json"
	"errors"
	"hash/fnv"
	"html/template"
	"io/fs"
	"log"
	"net/http"
	"os"
	"os/signal"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"
	_ "time/tzdata"

	"github.com/joho/godotenv"
	_ "modernc.org/sqlite"
)

//go:embed public templates
var files embed.FS

type account struct {
	LocalScan                bool
	PublishNowPlaying        bool
	Apple, Last, Username    string
	Checked, Activity, Total int64
	Paused                   bool
	Issue                    string
	Head                     []string
	Window, Recent, Pending  []track
	Ledger                   []entry
	LastPoll                 int64
}
type entry struct {
	Key, Title, Artist string
	Time               int64
}
type service struct {
	historyMode    string
	recheckHistory atomic.Int64
	db             *sql.DB
	client         *http.Client
	budget         appleBudget
	locks          [1024]sync.Mutex
	playback       [1024]playbackSlot
	box            cipher.AEAD
	origin         string
	ready          bool
	pages          *template.Template
}

var b64 = base64.RawURLEncoding
var env = os.Getenv

func now() int64 { return time.Now().Unix() }
func openService(path string) (*service, error) {
	mode := env("LASTFM_HISTORY_MODE")
	switch mode {
	case "", "auto":
		mode = "auto"
	case "local", "required":
	default:
		return nil, errors.New("LASTFM_HISTORY_MODE must be auto, local or required")
	}
	key, err := base64.StdEncoding.DecodeString(env("SECRET"))
	if env("SECRET") == "" {
		key = make([]byte, 32)
		rand.Read(key)
	} else if err != nil || len(key) != 32 {
		return nil, errors.New("SECRET must be 32 bytes in base64")
	}
	block, _ := aes.NewCipher(key)
	box, _ := cipher.NewGCMWithRandomNonce(block)
	db, err := sql.Open("sqlite", path)
	if err != nil {
		return nil, err
	}
	db.SetMaxOpenConns(1)
	_, err = db.Exec(`PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000;
 CREATE TABLE IF NOT EXISTS listeners(id TEXT PRIMARY KEY, due INTEGER NOT NULL, payload BLOB NOT NULL);
 CREATE INDEX IF NOT EXISTS next_check ON listeners(due);`)
	if err != nil {
		db.Close()
		return nil, err
	}
	s := &service{db: db, box: box, origin: strings.TrimRight(env("APP_URL"), "/"), client: &http.Client{Timeout: 12 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}, ready: true}
	s.historyMode = mode
	if err := s.budget.configure(env("APPLE_REQUESTS_PER_SECOND")); err != nil {
		db.Close()
		return nil, err
	}
	if s.origin == "" {
		s.origin = "http://localhost:8787"
	}
	for _, k := range strings.Fields("SECRET WORKOS_CLIENT_ID WORKOS_API_KEY APPLE_TEAM_ID APPLE_KEY_ID APPLE_PRIVATE_KEY LASTFM_KEY LASTFM_SECRET") {
		if env(k) == "" {
			s.ready = false
		}
	}
	s.pages = template.Must(template.New("").Funcs(funcs).ParseFS(files, "templates/*.html"))
	return s, nil
}
func (s *service) seal(scope, text string) string {
	return b64.EncodeToString(s.box.Seal(nil, nil, []byte(text), []byte(scope)))
}
func (s *service) unseal(scope, value string) (string, error) {
	data, err := b64.DecodeString(value)
	if err != nil {
		return "", err
	}
	raw, err := s.box.Open(nil, nil, data, []byte(scope))
	return string(raw), err
}
func (s *service) load(id string) (account, error) {
	var a account
	var data []byte
	err := s.db.QueryRow("SELECT payload FROM listeners WHERE id=?", id).Scan(&data)
	if errors.Is(err, sql.ErrNoRows) {
		return a, nil
	}
	if err != nil {
		return a, err
	}
	err = json.Unmarshal(data, &a)
	// Keep old calibration plays out of automatic submission and review counts.
	for i := range a.Window {
		if a.Window[i].Decision == "Experiment" {
			a.Window[i].Decision = "Manual review"
			a.Window[i].Dismissed = true
		}
	}
	return a, err
}
func (a account) linked() bool { return a.Apple != "" && a.Last != "" }
func (a account) due() int64 {
	if a.Paused || !a.linked() || strings.HasPrefix(a.Issue, "Reconnect") {
		return 0
	}
	if a.Checked == 0 {
		return 1
	}
	if len(a.Pending) > 0 || a.Issue == retry {
		return a.Checked + 120
	}
	if a.Issue == throttled.Error() {
		return a.Checked + 30
	}
	return a.Checked + interval(a.Checked-a.Activity)
}
func (s *service) save(id string, a account) error {
	data, err := json.Marshal(a)
	if err != nil {
		return err
	}
	due := a.due()
	if due > a.Checked+10 {
		// Vary phase by account and poll, keeping the advertised minimum interval.
		due += int64(listenerSlot(id+number(a.Checked))) % min(31, 1+(due-a.Checked)/10)
	}
	_, err = s.db.Exec("INSERT INTO listeners(id,due,payload) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET due=excluded.due,payload=excluded.payload", id, due, data)
	return err
}
func listenerSlot(id string) uint32 {
	h := fnv.New32a()
	h.Write([]byte(id))
	return h.Sum32() % 1024
}
func (s *service) lock(id string) *sync.Mutex {
	return &s.locks[listenerSlot(id)]
}

// A single process owns the database. Network calls never hold SQLite transactions.
func (s *service) worker(ctx context.Context) {
	queue := make(chan string, 32)
	for range 16 {
		go func() {
			for id := range queue {
				l := s.lock(id)
				if !l.TryLock() {
					continue
				}
				a, err := s.load(id)
				if err == nil && a.due() > 0 && a.due() <= now() {
					err = s.sync(ctx, id, &a)
				}
				if err != nil {
					log.Print("Scheduled check failed")
				}
				l.Unlock()
			}
		}()
	}
	defer close(queue)
	ticker := time.NewTicker(time.Second)
	defer ticker.Stop()
	metrics := time.NewTicker(time.Minute)
	defer metrics.Stop()
	for {
		rows, err := s.db.QueryContext(ctx, "SELECT id FROM listeners WHERE due>0 AND due<=? ORDER BY due LIMIT 1000", now())
		if err == nil {
			var ids []string
			for rows.Next() {
				var id string
				if rows.Scan(&id) == nil {
					ids = append(ids, id)
				}
			}
			rows.Close()
			for _, id := range ids {
				select {
				case queue <- id:
				case <-ctx.Done():
					return
				}
			}
		}
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
		case <-metrics.C:
			s.budget.report()
		}
	}
}
func (s *service) routes() http.Handler {
	mux := http.NewServeMux()
	pub, _ := fs.Sub(files, "public")
	mux.Handle("GET /", http.FileServerFS(pub))
	mux.HandleFunc("GET /{$}", s.page)
	mux.HandleFunc("GET /demo", s.page)
	mux.HandleFunc("GET /api/playing", s.playing)
	mux.HandleFunc("GET /api/", s.auth)
	mux.HandleFunc("POST /action", s.action)
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Referrer-Policy", "same-origin")
		w.Header().Set("X-Frame-Options", "DENY")
		w.Header().Set("X-Content-Type-Options", "nosniff")
		if r.Method == "POST" && r.Header.Get("Origin") != s.origin {
			http.Error(w, "Origin mismatch", 403)
			return
		}
		mux.ServeHTTP(w, r)
	})
}
func main() {
	_ = godotenv.Load()
	dir := env("DATA_DIR")
	if dir == "" {
		dir = "data"
	}
	if err := os.MkdirAll(dir, 0700); err != nil {
		log.Fatal(err)
	}
	s, err := openService(dir + "/needle.sqlite")
	if err != nil {
		log.Fatal(err)
	}
	defer s.db.Close()
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	if s.ready {
		go s.worker(ctx)
	} else {
		log.Print("Demo mode. Configure provider credentials to enable syncing.")
	}
	addr := env("LISTEN_ADDR")
	if addr == "" {
		addr = "127.0.0.1:8787"
	}
	srv := http.Server{Addr: addr, Handler: s.routes(), ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 15 * time.Second, IdleTimeout: 60 * time.Second}
	go func() {
		<-ctx.Done()
		c, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		defer cancel()
		srv.Shutdown(c)
	}()
	log.Print("Needle at ", s.origin)
	if err = srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
		log.Fatal(err)
	}
}
