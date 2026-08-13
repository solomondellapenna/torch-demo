import { useEffect, useState } from "react";
import { ApiError, listQuarantined, type Event } from "../api";
import { useAuth } from "../auth";
import { EventTable } from "../components/EventTable";
import { navigate } from "../nav";

export function Quarantined() {
  const { session, hasRole, logout } = useAuth();
  const [events, setEvents] = useState<Event[]>([]);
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
    listQuarantined(session.token)
      .then(setEvents)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) {
          logout();
          return;
        }
        setError(err instanceof ApiError && err.status === 403 ? "Forbidden" : "Failed to load quarantined events");
      });
  }, [session?.token]);

  return (
    <main>
      <h1>Quarantined</h1>
      <p className="muted">Fail-closed records (missing entity, unparseable time, and similar). Admin only; they never appear on GET /events.</p>
      {error ? <div className="banner error">{error}</div> : null}
      <EventTable
        events={events}
        showReason
        onOpen={(id) => {
          navigate(`/event/${id}`);
        }}
      />
    </main>
  );
}
