package httpapi

import (
	"context"
	"encoding/json"
	"errors"
	"io/fs"
	"log/slog"
	"net/http"
	"strconv"
	"strings"
	"time"

	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/promhttp"

	"reviewapi/internal/auth"
	"reviewapi/internal/store"
)

type Server struct {
	store    EventStore
	verifier auth.Verifier
	log      *slog.Logger
	requests *prometheus.CounterVec
	ui       fs.FS
}

type EventStore interface {
	ListByStatus(ctx context.Context, status string) ([]store.Event, error)
	Get(ctx context.Context, id string) (store.Event, error)
	ListByEntity(ctx context.Context, entity, status string) ([]store.Event, error)
	Promote(ctx context.Context, id, actor string) (store.Event, error)
	Counts(ctx context.Context) (store.StatusCounts, error)
}

func New(st EventStore, verifier auth.Verifier, log *slog.Logger, reg prometheus.Registerer) *Server {
	requests := prometheus.NewCounterVec(prometheus.CounterOpts{
		Name: "review_api_http_requests_total",
		Help: "Review API HTTP requests",
	}, []string{"method", "path", "code"})
	reg.MustRegister(requests)
	return &Server{store: st, verifier: verifier, log: log, requests: requests}
}

func (s *Server) WithUI(ui fs.FS) *Server {
	s.ui = ui
	return s
}

func (s *Server) Handler(gatherer prometheus.Gatherer) http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", s.health)
	mux.Handle("GET /metrics", promhttp.HandlerFor(gatherer, promhttp.HandlerOpts{}))
	mux.HandleFunc("GET /events", s.require(s.listPromoted, "analyst", "reviewer", "admin"))
	mux.HandleFunc("GET /events/pending-review", s.require(s.listPending, "reviewer", "admin"))
	mux.HandleFunc("GET /events/quarantined", s.require(s.listQuarantined, "admin"))
	mux.HandleFunc("GET /events/{id}", s.require(s.getEvent, "analyst", "reviewer", "admin"))
	mux.HandleFunc("POST /events/{id}/promote", s.require(s.promote, "reviewer", "admin"))
	mux.HandleFunc("GET /entities/{entity}", s.require(s.listEntity, "analyst", "reviewer", "admin"))
	mux.HandleFunc("GET /workflow/status", s.require(s.workflow, "admin"))
	if s.ui != nil {
		uiFS, err := fs.Sub(s.ui, "dist")
		if err == nil {
			fileServer := http.FileServer(http.FS(uiFS))
			mux.Handle("GET /assets/", fileServer)
			index := func(w http.ResponseWriter, r *http.Request) {
				data, readErr := fs.ReadFile(uiFS, "index.html")
				if readErr != nil {
					http.NotFound(w, r)
					return
				}
				w.Header().Set("Content-Type", "text/html; charset=utf-8")
				_, _ = w.Write(data)
			}
			for _, pattern := range []string{
				"GET /{$}",
				"GET /login",
				"GET /pending",
				"GET /promoted",
				"GET /quarantined",
				"GET /entity",
				"GET /workflow",
				"GET /event/{id}",
			} {
				mux.HandleFunc(pattern, index)
			}
		}
	}
	return s.accessLog(mux)
}

func (s *Server) health(w http.ResponseWriter, _ *http.Request) {
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write([]byte("ok"))
}

func (s *Server) listPromoted(w http.ResponseWriter, r *http.Request) {
	events, err := s.store.ListByStatus(r.Context(), "promoted")
	if err != nil {
		s.fail(w, http.StatusInternalServerError, err)
		return
	}
	s.json(w, http.StatusOK, events)
}

func (s *Server) listPending(w http.ResponseWriter, r *http.Request) {
	events, err := s.store.ListByStatus(r.Context(), "pending_review")
	if err != nil {
		s.fail(w, http.StatusInternalServerError, err)
		return
	}
	s.json(w, http.StatusOK, events)
}

func (s *Server) listQuarantined(w http.ResponseWriter, r *http.Request) {
	events, err := s.store.ListByStatus(r.Context(), "quarantined")
	if err != nil {
		s.fail(w, http.StatusInternalServerError, err)
		return
	}
	s.json(w, http.StatusOK, events)
}

func (s *Server) getEvent(w http.ResponseWriter, r *http.Request) {
	p, _ := auth.FromContext(r.Context())
	event, err := s.store.Get(r.Context(), r.PathValue("id"))
	if err != nil {
		if errors.Is(err, store.ErrNotFound) {
			http.NotFound(w, r)
			return
		}
		s.fail(w, http.StatusInternalServerError, err)
		return
	}
	if !canSee(p, event.Status) {
		http.NotFound(w, r)
		return
	}
	s.json(w, http.StatusOK, event)
}

func (s *Server) listEntity(w http.ResponseWriter, r *http.Request) {
	events, err := s.store.ListByEntity(r.Context(), r.PathValue("entity"), "promoted")
	if err != nil {
		s.fail(w, http.StatusInternalServerError, err)
		return
	}
	s.json(w, http.StatusOK, events)
}

func (s *Server) promote(w http.ResponseWriter, r *http.Request) {
	p, _ := auth.FromContext(r.Context())
	actor := p.Username
	if actor == "" {
		actor = p.Subject
	}
	event, err := s.store.Promote(r.Context(), r.PathValue("id"), actor)
	if err != nil {
		if errors.Is(err, store.ErrNotFound) {
			http.NotFound(w, r)
			return
		}
		if strings.HasPrefix(err.Error(), "cannot promote") {
			s.json(w, http.StatusConflict, map[string]string{"error": err.Error()})
			return
		}
		s.fail(w, http.StatusInternalServerError, err)
		return
	}
	s.json(w, http.StatusOK, event)
}

func (s *Server) workflow(w http.ResponseWriter, r *http.Request) {
	counts, err := s.store.Counts(r.Context())
	if err != nil {
		s.fail(w, http.StatusInternalServerError, err)
		return
	}
	s.json(w, http.StatusOK, map[string]any{
		"counts": counts,
		"stages": []string{"ingest", "process", "validate_review", "promotion"},
	})
}

func (s *Server) require(next http.HandlerFunc, roles ...string) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		token, err := auth.Bearer(r)
		if err != nil {
			s.json(w, http.StatusUnauthorized, map[string]string{"error": "missing token"})
			return
		}
		p, err := s.verifier.Verify(token)
		if err != nil {
			s.json(w, http.StatusUnauthorized, map[string]string{"error": "invalid token"})
			return
		}
		allowed := false
		for _, role := range roles {
			if p.Has(role) {
				allowed = true
				break
			}
		}
		if !allowed {
			s.json(w, http.StatusForbidden, map[string]string{"error": "forbidden"})
			return
		}
		next(w, r.WithContext(auth.WithPrincipal(r.Context(), p)))
	}
}

func canSee(p auth.Principal, status string) bool {
	switch status {
	case "promoted":
		return p.Has("analyst") || p.Has("reviewer") || p.Has("admin")
	case "pending_review":
		return p.Has("reviewer") || p.Has("admin")
	case "quarantined":
		return p.Has("admin")
	default:
		return p.Has("admin")
	}
}

func (s *Server) json(w http.ResponseWriter, code int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(code)
	_ = json.NewEncoder(w).Encode(v)
}

func (s *Server) fail(w http.ResponseWriter, code int, err error) {
	s.log.Error("request failed", "err", err)
	s.json(w, code, map[string]string{"error": http.StatusText(code)})
}

func (s *Server) accessLog(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		sw := &statusWriter{ResponseWriter: w, code: http.StatusOK}
		start := time.Now()
		next.ServeHTTP(sw, r)
		path := r.URL.Path
		switch {
		case strings.HasPrefix(path, "/events/") && strings.HasSuffix(path, "/promote"):
			path = "/events/{id}/promote"
		case strings.HasPrefix(path, "/events/") && path != "/events/pending-review" && path != "/events/quarantined":
			path = "/events/{id}"
		case strings.HasPrefix(path, "/entities/"):
			path = "/entities/{entity}"
		}
		s.requests.WithLabelValues(r.Method, path, itoa(sw.code)).Inc()
		p, _ := auth.FromContext(r.Context())
		s.log.Info("http",
			"method", r.Method,
			"path", r.URL.Path,
			"status", sw.code,
			"duration", time.Since(start),
			"actor", p.Username,
		)
	})
}

type statusWriter struct {
	http.ResponseWriter
	code int
}

func (w *statusWriter) WriteHeader(code int) {
	w.code = code
	w.ResponseWriter.WriteHeader(code)
}

func itoa(v int) string {
	return strconv.Itoa(v)
}
