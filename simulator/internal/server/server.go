package server

import (
	"log/slog"
	"net/http"
	"time"

	"golang.org/x/time/rate"
)

type Server struct {
	mux     *http.ServeMux
	events  []Event
	logger  *slog.Logger
	limiter *rate.Limiter
}

func New(path string, logger *slog.Logger, rps float64) (*Server, error) {
	events, err := loadEvents(path)
	if err != nil {
		return nil, err
	}
	logger.Debug("Loaded events", "count", len(events))

	var limiter *rate.Limiter
	if rps > 0 {
		burst := int(rps)
		if burst < 1 {
			burst = 1
		}
		limiter = rate.NewLimiter(rate.Limit(rps), burst)
		logger.Debug("rate limit enabled", "rps", rps, "burst", burst)
	}

	s := &Server{
		mux:     http.NewServeMux(),
		events:  events,
		logger:  logger,
		limiter: limiter,
	}
	s.routes()
	return s, nil
}

func (s *Server) routes() {
	s.mux.HandleFunc("GET /external/events", s.handleEvents)
	s.mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte("ok"))
	})
}

func (s *Server) Run() error {
	s.logger.Info("Starting server", "port", ":8080")
	return http.ListenAndServe(":8080", s.logRequests(s.limitRequests(s.mux)))
}

func (s *Server) limitRequests(next http.Handler) http.Handler {
	if s.limiter == nil {
		return next
	}
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if !s.limiter.Allow() {
			http.Error(w, http.StatusText(http.StatusTooManyRequests), http.StatusTooManyRequests)
			return
		}
		next.ServeHTTP(w, r)
	})
}

type statusWriter struct {
	http.ResponseWriter
	status int
}

func (w *statusWriter) WriteHeader(code int) {
	w.status = code
	w.ResponseWriter.WriteHeader(code)
}

func (s *Server) logRequests(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		sw := &statusWriter{ResponseWriter: w, status: http.StatusOK}
		start := time.Now()
		next.ServeHTTP(sw, r)
		s.logger.Debug("request",
			"method", r.Method,
			"path", r.URL.Path,
			"status", sw.status,
			"duration", time.Since(start),
			"remote", r.RemoteAddr,
		)
	})
}
