import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

const TOKEN_KEY = "torch.token";

export type Session = {
  token: string;
  username: string;
  roles: string[];
};

type AuthCtx = {
  session: Session | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
  hasRole: (...roles: string[]) => boolean;
};

const AuthContext = createContext<AuthCtx | null>(null);

type JwtPayload = {
  preferred_username?: string;
  sub?: string;
  realm_access?: { roles?: string[] };
  exp?: number;
};

function decodeJwt(token: string): JwtPayload {
  const parts = token.split(".");
  if (parts.length < 2) {
    throw new Error("invalid token");
  }
  let b64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
  while (b64.length % 4) {
    b64 += "=";
  }
  const json = atob(b64);
  return JSON.parse(json) as JwtPayload;
}

function sessionFromToken(token: string): Session {
  const payload = decodeJwt(token);
  if (payload.exp && payload.exp * 1000 < Date.now()) {
    throw new Error("expired");
  }
  return {
    token,
    username: payload.preferred_username || payload.sub || "user",
    roles: payload.realm_access?.roles ?? [],
  };
}

function loadStored(): Session | null {
  const token = sessionStorage.getItem(TOKEN_KEY);
  if (!token) {
    return null;
  }
  try {
    return sessionFromToken(token);
  } catch {
    sessionStorage.removeItem(TOKEN_KEY);
    return null;
  }
}

const keycloakUrl = import.meta.env.VITE_KEYCLOAK_URL || "http://localhost:8082";

export async function requestToken(username: string, password: string): Promise<string> {
  const body = new URLSearchParams({
    client_id: "review-api",
    username,
    password,
    grant_type: "password",
  });
  const res = await fetch(`${keycloakUrl}/realms/torch/protocol/openid-connect/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });
  if (!res.ok) {
    throw new Error("login failed");
  }
  const data = (await res.json()) as { access_token?: string };
  if (!data.access_token) {
    throw new Error("login failed");
  }
  return data.access_token;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(() => loadStored());

  const value = useMemo<AuthCtx>(
    () => ({
      session,
      login: async (username, password) => {
        const token = await requestToken(username, password);
        sessionStorage.setItem(TOKEN_KEY, token);
        setSession(sessionFromToken(token));
      },
      logout: () => {
        sessionStorage.removeItem(TOKEN_KEY);
        setSession(null);
        window.history.pushState({}, "", "/login");
        window.dispatchEvent(new PopStateEvent("popstate"));
      },
      hasRole: (...roles) => !!session && roles.some((r) => session.roles.includes(r)),
    }),
    [session],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthCtx {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth outside AuthProvider");
  }
  return ctx;
}
