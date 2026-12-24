import { useEffect, useState, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { logIn } from "../api";
import { useLoggedIn } from "../auth";

export default function Login() {
  const loggedIn = useLoggedIn();
  const from: unknown = useLocation().state?.from;
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { document.title = "Log in | Analystick"; }, []);
  if (loggedIn) return <Navigate to={typeof from === "string" ? from : "/"} replace />;

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      await logIn(String(form.get("username")), String(form.get("password")));
    } catch (reason) {
      setError(reason instanceof TypeError ? "The server is not reachable. Try again in a minute." : (reason as Error).message);
      setBusy(false);
    }
  };
  return (
    <div className="page login">
      <form className="card" onSubmit={submit}>
        <h1>Log in</h1>
        <p className="muted">Use the same email and password as in Nalpha.</p>
        <label>Email<input name="username" type="email" autoComplete="username" maxLength={80} required /></label>
        <label>Password<input name="password" type="password" autoComplete="current-password" maxLength={200} required /></label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn" disabled={busy}>{busy ? "Logging in…" : "Log in"}</button>
        {busy && <p className="muted" role="status">The first login after a quiet period can take up to a minute.</p>}
      </form>
    </div>
  );
}
