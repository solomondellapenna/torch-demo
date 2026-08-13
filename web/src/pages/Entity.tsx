import { FormEvent, useState } from "react";
import { ApiError, listEntity, type Event } from "../api";
import { useAuth } from "../auth";
import { EventTable } from "../components/EventTable";
import { navigate } from "../nav";

export function Entity() {
  const { session, logout } = useAuth();
  const [name, setName] = useState("foxtrot");
  const [events, setEvents] = useState<Event[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!session) {
      return;
    }
    try {
      setEvents(await listEntity(session.token, name.trim().toLowerCase()));
      setError(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        logout();
        return;
      }
      setError("Search failed");
    }
  }

  return (
    <main>
      <h1>Entity</h1>
      <p className="muted">Promoted events for a canonical entity name.</p>
      <form className="card" onSubmit={onSubmit} style={{ maxWidth: 420, marginBottom: "1rem" }}>
        <label htmlFor="entity">Entity</label>
        <input id="entity" value={name} onChange={(e) => setName(e.target.value)} />
        <button type="submit">Search</button>
      </form>
      {error ? <div className="banner error">{error}</div> : null}
      {events ? (
        <EventTable
          events={events}
          onOpen={(id) => {
            navigate(`/event/${id}`);
          }}
        />
      ) : null}
    </main>
  );
}
