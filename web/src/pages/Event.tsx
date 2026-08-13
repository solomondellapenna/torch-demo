import { useEffect, useState } from "react";
import { ApiError, getEvent, promoteEvent, type Event } from "../api";
import { useAuth } from "../auth";

export function EventDetail({ id }: { id: string }) {
  const { session, hasRole, logout } = useAuth();
  const [event, setEvent] = useState<Event | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!session) {
      return;
    }
    getEvent(session.token, id)
      .then((e) => {
        setEvent(e);
        setError(null);
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) {
          logout();
          return;
        }
        setEvent(null);
        setError(err instanceof ApiError && err.status === 404 ? "Not found, or your role cannot see this record." : "Failed to load event");
      });
  }, [session?.token, id]);

  async function onPromote() {
    if (!session) {
      return;
    }
    setBusy(true);
    try {
      setEvent(await promoteEvent(session.token, id));
    } catch {
      setError("Promote failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <h1>Event</h1>
      {error ? <div className="banner error">{error}</div> : null}
      {event ? (
        <div className="card">
          <div className="meta">
            <span className="muted">ID</span>
            <span>{event.id}</span>
            <span className="muted">Status</span>
            <span>{event.status}</span>
            <span className="muted">Entity</span>
            <span>{event.entity ?? "—"}</span>
            <span className="muted">Type</span>
            <span>{event.event_type ?? "—"}</span>
            <span className="muted">Location</span>
            <span>{event.location ?? "—"}</span>
            <span className="muted">Time</span>
            <span>{event.timestamp ?? "—"}</span>
            <span className="muted">Description</span>
            <span>{event.description || "—"}</span>
            <span className="muted">Sources</span>
            <span>{(event.sources || []).map((s) => `${s.source_name}:${s.source_record_id}`).join(", ")}</span>
            {event.quarantine_reason ? (
              <>
                <span className="muted">Quarantine</span>
                <span>{event.quarantine_reason}</span>
              </>
            ) : null}
            {event.extras ? (
              <>
                <span className="muted">Extras</span>
                <span>{JSON.stringify(event.extras)}</span>
              </>
            ) : null}
          </div>
          {event.status === "pending_review" && hasRole("reviewer", "admin") ? (
            <button type="button" disabled={busy} onClick={() => void onPromote()}>
              {busy ? "Promoting…" : "Promote"}
            </button>
          ) : null}
        </div>
      ) : null}
    </main>
  );
}
