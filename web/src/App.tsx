import { useEffect, useState } from "react";
import { useAuth } from "./auth";
import { currentPath, navigate, parseRoute, type Route } from "./nav";
import { Entity } from "./pages/Entity";
import { EventDetail } from "./pages/Event";
import { Login } from "./pages/Login";
import { Pending } from "./pages/Pending";
import { Promoted } from "./pages/Promoted";
import { Quarantined } from "./pages/Quarantined";
import { Workflow } from "./pages/Workflow";

function NavLink({ href, label, current }: { href: string; label: string; current: string }) {
  const active = current === href || (href === "/promoted" && current.startsWith("/event"));
  return (
    <a
      href={href}
      className={active ? "active" : undefined}
      onClick={(e) => {
        e.preventDefault();
        navigate(href);
      }}
    >
      {label}
    </a>
  );
}

export function App() {
  const { session, hasRole, logout } = useAuth();
  const [route, setRoute] = useState<Route>(() => parseRoute());

  useEffect(() => {
    const onChange = () => setRoute(parseRoute());
    window.addEventListener("popstate", onChange);
    window.addEventListener("hashchange", onChange);
    return () => {
      window.removeEventListener("popstate", onChange);
      window.removeEventListener("hashchange", onChange);
    };
  }, []);

  useEffect(() => {
    if (!session && route.name !== "login") {
      navigate("/login");
    }
    if (session && route.name === "login") {
      navigate(hasRole("reviewer", "admin") ? "/pending" : "/promoted");
    }
  }, [session, route.name, hasRole]);

  if (!session || route.name === "login") {
    return <Login />;
  }

  const current = currentPath(route);

  return (
    <>
      <header className="app">
        <nav>
          {hasRole("reviewer", "admin") ? <NavLink href="/pending" label="Pending" current={current} /> : null}
          <NavLink href="/promoted" label="Promoted" current={current} />
          {hasRole("admin") ? <NavLink href="/quarantined" label="Quarantined" current={current} /> : null}
          <NavLink href="/entity" label="Entity" current={current} />
          {hasRole("admin") ? <NavLink href="/workflow" label="Workflow" current={current} /> : null}
        </nav>
        <div className="user">
          {session.username} ({session.roles.filter((r) => ["analyst", "reviewer", "admin"].includes(r)).join(", ")}){" "}
          <button type="button" className="secondary" onClick={logout}>
            Sign out
          </button>
        </div>
      </header>
      {route.name === "pending" ? <Pending /> : null}
      {route.name === "promoted" ? <Promoted /> : null}
      {route.name === "quarantined" ? <Quarantined /> : null}
      {route.name === "entity" ? <Entity /> : null}
      {route.name === "workflow" ? <Workflow /> : null}
      {route.name === "event" ? <EventDetail id={route.id} /> : null}
    </>
  );
}
