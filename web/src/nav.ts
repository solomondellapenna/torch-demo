export type Route =
  | { name: "login" }
  | { name: "pending" }
  | { name: "promoted" }
  | { name: "quarantined" }
  | { name: "entity" }
  | { name: "workflow" }
  | { name: "event"; id: string };

function normalize(raw: string): string {
  const path = raw.startsWith("/") ? raw : `/${raw}`;
  return path.replace(/\/+$/, "") || "/";
}

export function parseRoute(): Route {
  const pathname = normalize(window.location.pathname);
  const hash = normalize(window.location.hash.replace(/^#/, "") || "/");
  const path = pathname !== "/" ? pathname : hash;
  if (path === "/login") {
    return { name: "login" };
  }
  if (path === "/pending") {
    return { name: "pending" };
  }
  if (path === "/promoted" || path === "/") {
    return { name: "promoted" };
  }
  if (path === "/quarantined") {
    return { name: "quarantined" };
  }
  if (path === "/entity") {
    return { name: "entity" };
  }
  if (path === "/workflow") {
    return { name: "workflow" };
  }
  const event = path.match(/^\/event\/([^/]+)$/) || path.match(/^\/events\/([^/]+)$/);
  if (event) {
    return { name: "event", id: decodeURIComponent(event[1]) };
  }
  return { name: "promoted" };
}

export function href(path: string): string {
  return path.startsWith("/") ? path : `/${path}`;
}

export function navigate(path: string): void {
  const next = href(path);
  if (window.location.pathname === next && !window.location.hash) {
    return;
  }
  window.history.pushState({}, "", next);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

export function currentPath(route: Route): string {
  if (route.name === "event") {
    return `/event/${route.id}`;
  }
  if (route.name === "promoted") {
    return "/promoted";
  }
  return `/${route.name}`;
}
