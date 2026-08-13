export type SourceRef = {
  source_name: string;
  source_record_id: string;
};

export type Event = {
  id: string;
  entity: string | null;
  event_type: string | null;
  location: string | null;
  timestamp: string | null;
  description: string;
  extras?: Record<string, unknown>;
  sources: SourceRef[];
  status: string;
  quarantine_reason?: string;
};

export type WorkflowStatus = {
  counts: {
    quarantined: number;
    pending_review: number;
    promoted: number;
  };
  stages: string[];
};

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function api<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(path, { ...init, headers });
  if (res.status === 401) {
    throw new ApiError(401, "unauthorized");
  }
  if (res.status === 403) {
    throw new ApiError(403, "forbidden");
  }
  if (res.status === 404) {
    throw new ApiError(404, "not found");
  }
  if (!res.ok) {
    throw new ApiError(res.status, await res.text());
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

async function listEvents(path: string, token: string): Promise<Event[]> {
  return (await api<Event[] | null>(path, token)) ?? [];
}

export const listPromoted = (token: string) => listEvents("/events", token);
export const listPending = (token: string) => listEvents("/events/pending-review", token);
export const listQuarantined = (token: string) => listEvents("/events/quarantined", token);
export const getEvent = (token: string, id: string) => api<Event>(`/events/${id}`, token);
export const promoteEvent = (token: string, id: string) =>
  api<Event>(`/events/${id}/promote`, token, { method: "POST" });
export const listEntity = (token: string, entity: string) =>
  listEvents(`/entities/${encodeURIComponent(entity)}`, token);
export const workflowStatus = (token: string) => api<WorkflowStatus>("/workflow/status", token);
