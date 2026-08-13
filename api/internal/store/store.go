package store

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
)

var ErrNotFound = errors.New("not found")

type SourceRef struct {
	SourceName     string `json:"source_name"`
	SourceRecordID string `json:"source_record_id"`
}

type Event struct {
	ID                string         `json:"id"`
	Entity            *string        `json:"entity"`
	EventType         *string        `json:"event_type"`
	Location          *string        `json:"location"`
	Timestamp         *time.Time     `json:"timestamp"`
	Description       string         `json:"description"`
	Extras            map[string]any `json:"extras,omitempty"`
	Sources           []SourceRef    `json:"sources"`
	Status            string         `json:"status"`
	QuarantineReason  *string        `json:"quarantine_reason,omitempty"`
}

func (e Event) MarshalJSON() ([]byte, error) {
	var ts *string
	if e.Timestamp != nil {
		s := e.Timestamp.UTC().Format("2006-01-02T15:04:05Z")
		ts = &s
	}
	return json.Marshal(struct {
		ID               string         `json:"id"`
		Entity           *string        `json:"entity"`
		EventType        *string        `json:"event_type"`
		Location         *string        `json:"location"`
		Timestamp        *string        `json:"timestamp"`
		Description      string         `json:"description"`
		Extras           map[string]any `json:"extras,omitempty"`
		Sources          []SourceRef    `json:"sources"`
		Status           string         `json:"status"`
		QuarantineReason *string        `json:"quarantine_reason,omitempty"`
	}{
		ID: e.ID, Entity: e.Entity, EventType: e.EventType, Location: e.Location,
		Timestamp: ts, Description: e.Description, Extras: e.Extras, Sources: e.Sources,
		Status: e.Status, QuarantineReason: e.QuarantineReason,
	})
}

type StatusCounts struct {
	Quarantined   int `json:"quarantined"`
	PendingReview int `json:"pending_review"`
	Promoted      int `json:"promoted"`
}

type Store struct {
	pool *pgxpool.Pool
}

func New(ctx context.Context, dsn string) (*Store, error) {
	pool, err := pgxpool.New(ctx, dsn)
	if err != nil {
		return nil, err
	}
	if err := pool.Ping(ctx); err != nil {
		pool.Close()
		return nil, err
	}
	return &Store{pool: pool}, nil
}

func (s *Store) Close() {
	s.pool.Close()
}

func (s *Store) ListByStatus(ctx context.Context, status string) ([]Event, error) {
	rows, err := s.pool.Query(ctx, `
		SELECT e.id, e.entity, e.event_type, e.location, e.timestamp, e.description,
		       e.extras, e.status, e.quarantine_reason
		FROM events e
		WHERE e.status = $1
		ORDER BY e.timestamp NULLS LAST, e.id
	`, status)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	return s.scanEvents(ctx, rows)
}

func (s *Store) Get(ctx context.Context, id string) (Event, error) {
	row := s.pool.QueryRow(ctx, `
		SELECT e.id, e.entity, e.event_type, e.location, e.timestamp, e.description,
		       e.extras, e.status, e.quarantine_reason
		FROM events e
		WHERE e.id = $1
	`, id)
	event, err := scanEvent(row)
	if err != nil {
		if errors.Is(err, pgx.ErrNoRows) {
			return Event{}, ErrNotFound
		}
		return Event{}, err
	}
	sources, err := s.sources(ctx, event.ID)
	if err != nil {
		return Event{}, err
	}
	event.Sources = sources
	return event, nil
}

func (s *Store) ListByEntity(ctx context.Context, entity, status string) ([]Event, error) {
	rows, err := s.pool.Query(ctx, `
		SELECT e.id, e.entity, e.event_type, e.location, e.timestamp, e.description,
		       e.extras, e.status, e.quarantine_reason
		FROM events e
		WHERE e.entity = $1 AND e.status = $2
		ORDER BY e.timestamp NULLS LAST, e.id
	`, entity, status)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	return s.scanEvents(ctx, rows)
}

func (s *Store) Promote(ctx context.Context, id, actor string) (Event, error) {
	tx, err := s.pool.Begin(ctx)
	if err != nil {
		return Event{}, err
	}
	defer tx.Rollback(ctx)

	var status string
	err = tx.QueryRow(ctx, `SELECT status FROM events WHERE id = $1 FOR UPDATE`, id).Scan(&status)
	if err != nil {
		if errors.Is(err, pgx.ErrNoRows) {
			return Event{}, ErrNotFound
		}
		return Event{}, err
	}
	if status != "pending_review" {
		return Event{}, fmt.Errorf("cannot promote status %s", status)
	}
	_, err = tx.Exec(ctx, `UPDATE events SET status = 'promoted', updated_at = now() WHERE id = $1`, id)
	if err != nil {
		return Event{}, err
	}
	_, err = tx.Exec(ctx, `
		INSERT INTO audit_log (actor, action, event_id, details)
		VALUES ($1, 'promoted', $2, '{}'::jsonb)
	`, actor, id)
	if err != nil {
		return Event{}, err
	}
	if err := tx.Commit(ctx); err != nil {
		return Event{}, err
	}
	return s.Get(ctx, id)
}

func (s *Store) Counts(ctx context.Context) (StatusCounts, error) {
	var c StatusCounts
	err := s.pool.QueryRow(ctx, `
		SELECT
			COUNT(*) FILTER (WHERE status = 'quarantined'),
			COUNT(*) FILTER (WHERE status = 'pending_review'),
			COUNT(*) FILTER (WHERE status = 'promoted')
		FROM events
	`).Scan(&c.Quarantined, &c.PendingReview, &c.Promoted)
	return c, err
}

func (s *Store) scanEvents(ctx context.Context, rows pgx.Rows) ([]Event, error) {
	var out []Event
	for rows.Next() {
		event, err := scanEvent(rows)
		if err != nil {
			return nil, err
		}
		out = append(out, event)
	}
	if err := rows.Err(); err != nil {
		return nil, err
	}
	for i := range out {
		sources, err := s.sources(ctx, out[i].ID)
		if err != nil {
			return nil, err
		}
		out[i].Sources = sources
	}
	if out == nil {
		out = []Event{}
	}
	return out, nil
}

func (s *Store) sources(ctx context.Context, eventID string) ([]SourceRef, error) {
	rows, err := s.pool.Query(ctx, `
		SELECT source_name, source_record_id
		FROM event_sources
		WHERE event_id = $1
		ORDER BY source_name, source_record_id
	`, eventID)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var out []SourceRef
	for rows.Next() {
		var sref SourceRef
		if err := rows.Scan(&sref.SourceName, &sref.SourceRecordID); err != nil {
			return nil, err
		}
		out = append(out, sref)
	}
	if out == nil {
		out = []SourceRef{}
	}
	return out, rows.Err()
}

type rowScanner interface {
	Scan(dest ...any) error
}

func scanEvent(row rowScanner) (Event, error) {
	var (
		event   Event
		extras  []byte
		ts      *time.Time
	)
	err := row.Scan(
		&event.ID, &event.Entity, &event.EventType, &event.Location, &ts,
		&event.Description, &extras, &event.Status, &event.QuarantineReason,
	)
	if err != nil {
		return Event{}, err
	}
	event.Timestamp = ts
	if len(extras) > 0 && string(extras) != "null" {
		if err := json.Unmarshal(extras, &event.Extras); err != nil {
			return Event{}, err
		}
	}
	return event, nil
}
