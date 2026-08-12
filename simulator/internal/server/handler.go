package server

import (
	"encoding/json"
	"net/http"
	"os"
)

// technically unnecessary, could just pass the json data directly to the handler
type Event struct {
	Identifier string   `json:"identifier"`
	Text       string   `json:"text"`
	Time       string   `json:"time"`
	Confidence *float64 `json:"confidence,omitempty"`
}

func (s *Server) handleEvents(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	if err := json.NewEncoder(w).Encode(s.events); err != nil {
		s.logger.Debug("encode failed", "err", err)
		http.Error(w, err.Error(), http.StatusInternalServerError)
		return
	}
}

func loadEvents(path string) ([]Event, error) {
	jsonData, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var events []Event
	if err := json.Unmarshal(jsonData, &events); err != nil {
		return nil, err
	}
	return events, nil
}
