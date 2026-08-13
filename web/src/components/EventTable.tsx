import type { Event } from "../api";

type Props = {
  events: Event[];
  onOpen: (id: string) => void;
  onPromote?: (id: string) => void;
  promotingId?: string | null;
  showReason?: boolean;
};

function sources(e: Event): string {
  return (e.sources || []).map((s) => `${s.source_name}:${s.source_record_id}`).join(", ");
}

export function EventTable({ events, onOpen, onPromote, promotingId, showReason }: Props) {
  if (!events || events.length === 0) {
    return <p className="muted">No events.</p>;
  }
  return (
    <table>
      <thead>
        <tr>
          <th>Entity</th>
          <th>Type</th>
          <th>Location</th>
          <th>Time</th>
          <th>Sources</th>
          {showReason ? <th>Reason</th> : null}
          <th>Extras</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        {events.map((e) => (
          <tr key={e.id}>
            <td>{e.entity ?? "—"}</td>
            <td>{e.event_type ?? "—"}</td>
            <td>{e.location ?? "—"}</td>
            <td>{e.timestamp ?? "—"}</td>
            <td>{sources(e)}</td>
            {showReason ? <td>{e.quarantine_reason ?? "—"}</td> : null}
            <td>{e.extras ? JSON.stringify(e.extras) : ""}</td>
            <td>
              <div className="row-actions">
                <button type="button" className="secondary" onClick={() => onOpen(e.id)}>
                  Open
                </button>
                {onPromote ? (
                  <button
                    type="button"
                    disabled={promotingId === e.id}
                    onClick={() => onPromote(e.id)}
                  >
                    {promotingId === e.id ? "Promoting…" : "Promote"}
                  </button>
                ) : null}
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
