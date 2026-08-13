package httpapi

import (
	"bytes"
	"context"
	"encoding/json"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"testing"
	"testing/fstest"

	"github.com/prometheus/client_golang/prometheus"

	"reviewapi/internal/auth"
	"reviewapi/internal/store"
)

type fakeVerifier struct {
	principals map[string]auth.Principal
}

func (f fakeVerifier) Verify(token string) (auth.Principal, error) {
	p, ok := f.principals[token]
	if !ok {
		return auth.Principal{}, errInvalid
	}
	return p, nil
}

type errInvalidToken struct{}

func (errInvalidToken) Error() string { return "invalid token" }

var errInvalid = errInvalidToken{}

type fakeStore struct {
	events map[string]store.Event
}

func (f *fakeStore) ListByStatus(_ context.Context, status string) ([]store.Event, error) {
	var out []store.Event
	for _, e := range f.events {
		if e.Status == status {
			out = append(out, e)
		}
	}
	return out, nil
}

func (f *fakeStore) Get(_ context.Context, id string) (store.Event, error) {
	e, ok := f.events[id]
	if !ok {
		return store.Event{}, store.ErrNotFound
	}
	return e, nil
}

func (f *fakeStore) ListByEntity(_ context.Context, entity, status string) ([]store.Event, error) {
	var out []store.Event
	for _, e := range f.events {
		if e.Status == status && e.Entity != nil && *e.Entity == entity {
			out = append(out, e)
		}
	}
	return out, nil
}

func (f *fakeStore) Promote(_ context.Context, id, _ string) (store.Event, error) {
	e, ok := f.events[id]
	if !ok {
		return store.Event{}, store.ErrNotFound
	}
	if e.Status != "pending_review" {
		return store.Event{}, errCannotPromote
	}
	e.Status = "promoted"
	f.events[id] = e
	return e, nil
}

type cannotPromote struct{}

func (cannotPromote) Error() string { return "cannot promote status promoted" }

var errCannotPromote = cannotPromote{}

func (f *fakeStore) Counts(_ context.Context) (store.StatusCounts, error) {
	var c store.StatusCounts
	for _, e := range f.events {
		switch e.Status {
		case "quarantined":
			c.Quarantined++
		case "pending_review":
			c.PendingReview++
		case "promoted":
			c.Promoted++
		}
	}
	return c, nil
}

func testServer() *Server {
	foxtrot := "foxtrot"
	alpha := "alpha"
	reason := "missing_entity"
	st := &fakeStore{events: map[string]store.Event{
		"pending-1": {ID: "pending-1", Entity: &foxtrot, Status: "pending_review"},
		"promo-1":   {ID: "promo-1", Entity: &alpha, Status: "promoted"},
		"q-1":       {ID: "q-1", Status: "quarantined", QuarantineReason: &reason},
	}}
	v := fakeVerifier{principals: map[string]auth.Principal{
		"analyst":  {Username: "analyst", Roles: []string{"analyst"}},
		"reviewer": {Username: "reviewer", Roles: []string{"reviewer"}},
		"admin":    {Username: "admin", Roles: []string{"admin", "reviewer", "analyst"}},
	}}
	reg := prometheus.NewRegistry()
	return New(st, v, slog.New(slog.NewTextHandler(os.Stdout, nil)), reg)
}

func do(t *testing.T, h http.Handler, method, path, token string) *httptest.ResponseRecorder {
	t.Helper()
	req := httptest.NewRequest(method, path, bytes.NewReader(nil))
	if token != "" {
		req.Header.Set("Authorization", "Bearer "+token)
	}
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	return rec
}

func TestAnalystForbiddenOnPendingReview(t *testing.T) {
	s := testServer()
	h := s.Handler(prometheus.NewRegistry())
	rec := do(t, h, http.MethodGet, "/events/pending-review", "analyst")
	if rec.Code != http.StatusForbidden {
		t.Fatalf("got %d", rec.Code)
	}
}

func TestReviewerCanPromote(t *testing.T) {
	s := testServer()
	h := s.Handler(prometheus.NewRegistry())
	rec := do(t, h, http.MethodPost, "/events/pending-1/promote", "reviewer")
	if rec.Code != http.StatusOK {
		t.Fatalf("got %d body %s", rec.Code, rec.Body.String())
	}
	var event store.Event
	if err := json.Unmarshal(rec.Body.Bytes(), &event); err != nil {
		t.Fatal(err)
	}
	if event.Status != "promoted" {
		t.Fatalf("status %s", event.Status)
	}
}

func TestQuarantinedAdminOnly(t *testing.T) {
	s := testServer()
	h := s.Handler(prometheus.NewRegistry())
	if rec := do(t, h, http.MethodGet, "/events/quarantined", "reviewer"); rec.Code != http.StatusForbidden {
		t.Fatalf("reviewer got %d", rec.Code)
	}
	rec := do(t, h, http.MethodGet, "/events/quarantined", "admin")
	if rec.Code != http.StatusOK {
		t.Fatalf("admin got %d body %s", rec.Code, rec.Body.String())
	}
	var events []store.Event
	if err := json.Unmarshal(rec.Body.Bytes(), &events); err != nil {
		t.Fatal(err)
	}
	if len(events) != 1 || events[0].ID != "q-1" {
		t.Fatalf("events %+v", events)
	}
}

func TestAnalystCannotSeePendingByID(t *testing.T) {
	s := testServer()
	h := s.Handler(prometheus.NewRegistry())
	rec := do(t, h, http.MethodGet, "/events/pending-1", "analyst")
	if rec.Code != http.StatusNotFound {
		t.Fatalf("got %d", rec.Code)
	}
}

func TestSPAFallbackServesPending(t *testing.T) {
	s := testServer().WithUI(fstest.MapFS{
		"dist/index.html": {Data: []byte("<!doctype html><title>ui</title>")},
	})
	h := s.Handler(prometheus.NewRegistry())
	rec := do(t, h, http.MethodGet, "/pending", "")
	if rec.Code != http.StatusOK {
		t.Fatalf("pending got %d", rec.Code)
	}
	if !strings.Contains(rec.Body.String(), "ui") {
		t.Fatalf("pending body %s", rec.Body.String())
	}
	rec = do(t, h, http.MethodGet, "/events", "")
	if rec.Code != http.StatusUnauthorized {
		t.Fatalf("events got %d", rec.Code)
	}
}

func TestMissingTokenUnauthorized(t *testing.T) {
	s := testServer()
	h := s.Handler(prometheus.NewRegistry())
	rec := do(t, h, http.MethodGet, "/events", "")
	if rec.Code != http.StatusUnauthorized {
		t.Fatalf("got %d", rec.Code)
	}
}
