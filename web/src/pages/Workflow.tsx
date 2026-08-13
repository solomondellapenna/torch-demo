import { useEffect, useState } from "react";
import { ApiError, getEvent, workflowStatus, type Event, type WorkflowStatus } from "../api";
import { useAuth } from "../auth";
import { navigate } from "../nav";

export function Workflow() {
  const { session, hasRole, logout } = useAuth();
  const [status, setStatus] = useState<WorkflowStatus | null>(null);
  const [qid, setQid] = useState("");
  const [event, setEvent] = useState<Event | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!hasRole("admin")) {
      navigate("/promoted");
    }
  }, [hasRole]);

  useEffect(() => {
    if (!session) {
      return;
    }
    workflowStatus(session.token)
      .then(setStatus)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) {
          logout();
          return;
        }
        setError("Failed to load workflow status");
      });
  }, [session?.token]);

  async function openId() {
    if (!session || !qid.trim()) {
      return;
    }
    try {
      setEvent(await getEvent(session.token, qid.trim()));
      setError(null);
    } catch (err) {
      setEvent(null);
      setError(err instanceof ApiError && err.status === 404 ? "Not found" : "Lookup failed");
    }
  }

  return (
    <main>
      <h1>Workflow</h1>
      <p className="muted">Record counts by stage. Admin only.</p>
      {error ? <div className="banner error">{error}</div> : null}
      {status ? (
        <div className="counts">
          <div className="card">
            <span className="muted">Quarantined</span>
            <strong>
              <a
                href="/quarantined"
                onClick={(e) => {
                  e.preventDefault();
                  navigate("/quarantined");
                }}
              >
                {status.counts.quarantined}
              </a>
            </strong>
          </div>
          <div className="card">
            <span className="muted">Pending review</span>
            <strong>{status.counts.pending_review}</strong>
          </div>
          <div className="card">
            <span className="muted">Promoted</span>
            <strong>{status.counts.promoted}</strong>
          </div>
        </div>
      ) : null}
      <div className="card" style={{ marginTop: "1rem" }}>
        <label htmlFor="qid">Open event by id (includes quarantined)</label>
        <input id="qid" value={qid} onChange={(e) => setQid(e.target.value)} />
        <button type="button" onClick={() => void openId()}>
          Open
        </button>
        {event ? (
          <p style={{ marginTop: "1rem" }}>
            <a
              href={`/event/${event.id}`}
              onClick={(e) => {
                e.preventDefault();
                navigate(`/event/${event.id}`);
              }}
            >
              {event.entity ?? event.id} — {event.status}
              {event.quarantine_reason ? ` (${event.quarantine_reason})` : ""}
            </a>
          </p>
        ) : null}
      </div>
    </main>
  );
}
