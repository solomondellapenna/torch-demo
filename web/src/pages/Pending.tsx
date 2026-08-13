import { useEffect, useState } from "react";
import { ApiError, listPending, promoteEvent, type Event } from "../api";
import { useAuth } from "../auth";
import { EventTable } from "../components/EventTable";
import { navigate } from "../nav";

export function Pending() {
  const { session, hasRole, logout } = useAuth();
  const [events, setEvents] = useState<Event[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [promotingId, setPromotingId] = useState<string | null>(null);

  useEffect(() => {
    if (!hasRole("reviewer", "admin")) {
      navigate("/promoted");
    }
  }, [hasRole]);

  async function load() {
    if (!session) {
      return;
    }
    try {
      setEvents(await listPending(session.token));
      setError(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        logout();
        return;
      }
      setError(err instanceof ApiError && err.status === 403 ? "Forbidden" : "Failed to load pending events");
    }
  }

  useEffect(() => {
    void load();
  }, [session?.token]);

  async function onPromote(id: string) {
    if (!session) {
      return;
    }
    setPromotingId(id);
    try {
      await promoteEvent(session.token, id);
      await load();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        logout();
        return;
      }
      setError("Promote failed");
    } finally {
      setPromotingId(null);
    }
  }

  return (
    <main>
      <h1>Pending review</h1>
      <p className="muted">OSINT-only or low-confidence records. Promote makes them visible on GET /events.</p>
      {error ? <div className="banner error">{error}</div> : null}
      <EventTable
        events={events}
        promotingId={promotingId}
        onOpen={(id) => {
          navigate(`/event/${id}`);
        }}
        onPromote={onPromote}
      />
    </main>
  );
}
