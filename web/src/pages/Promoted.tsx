import { useEffect, useState } from "react";
import { ApiError, listPromoted, type Event } from "../api";
import { useAuth } from "../auth";
import { EventTable } from "../components/EventTable";
import { navigate } from "../nav";

export function Promoted() {
  const { session, logout } = useAuth();
  const [events, setEvents] = useState<Event[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!session) {
      return;
    }
    listPromoted(session.token)
      .then(setEvents)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) {
          logout();
          return;
        }
        setError("Failed to load promoted events");
      });
  }, [session?.token]);

  return (
    <main>
      <h1>Promoted</h1>
      <p className="muted">Downstream-visible records. Analysts only see this set.</p>
      {error ? <div className="banner error">{error}</div> : null}
      <EventTable
        events={events}
        onOpen={(id) => {
          navigate(`/event/${id}`);
        }}
      />
    </main>
  );
}
