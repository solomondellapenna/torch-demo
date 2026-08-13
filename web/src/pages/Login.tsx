import { FormEvent, useState } from "react";
import { useAuth } from "../auth";

export function Login() {
  const { login } = useAuth();
  const [username, setUsername] = useState("reviewer");
  const [password, setPassword] = useState("reviewer-pass");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await login(username, password);
    } catch {
      setError("Login failed. Check username and password.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <h1>Review console</h1>
      <p className="muted">Human-in-the-loop promotion. Demo users: analyst, reviewer, admin (password is username-pass).</p>
      <form className="card" onSubmit={onSubmit} style={{ maxWidth: 360, marginTop: "1rem" }}>
        {error ? <div className="banner error">{error}</div> : null}
        <label htmlFor="user">Username</label>
        <input id="user" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" />
        <label htmlFor="pass">Password</label>
        <input
          id="pass"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
        />
        <button type="submit" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </main>
  );
}
