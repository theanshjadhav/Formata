"use client";

import { useEffect, useRef, useState } from "react";

type Config = { url: string; key: string };
type Status = { authenticated: boolean; supabase: Config | null };

async function connect(config: Config) {
  const { AuthClient } = await import("@supabase/auth-js");
  return new AuthClient({
    url: config.url + "/auth/v1",
    headers: { apikey: config.key },
    flowType: "pkce",
    detectSessionInUrl: false,
    autoRefreshToken: false,
    storageKey: "formata-auth",
    // Only the OAuth verifier needs to survive navigation.
    storage: {
      getItem: (key) => sessionStorage.getItem(key),
      setItem: (key, value) => {
        if (key.endsWith("-code-verifier")) sessionStorage.setItem(key, value);
      },
      removeItem: (key) => sessionStorage.removeItem(key),
    },
  });
}

async function exchange(accessToken: string | undefined) {
  if (!accessToken) throw Error();
  const response = await fetch("/api/v1/login/supabase", {
    method: "POST",
    headers: { "x-formata": "workspace" },
    body: accessToken,
  });
  if (!response.ok) throw Error();
  location.replace("/workspace");
}

export default function Account() {
  const [status, setStatus] = useState<Status>();
  const [busy, setBusy] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const client = useRef<ReturnType<typeof connect> | null>(null);
  const started = useRef(false);
  const failure = "Sign-in unavailable. Check your details and try again.";
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    async function init() {
      const code = new URLSearchParams(location.search).get("code");
      const response = await fetch("/api/v1/session", { cache: "no-store" });
      if (!response.ok) throw Error();
      const data: Status = await response.json();
      setStatus(data);
      if (code && data.supabase) {
        setBusy(true);
        client.current = connect(data.supabase);
        const result = await (
          await client.current
        ).exchangeCodeForSession(code);
        await exchange(result.data.session?.access_token);
      }
    }
    init().catch(() => {
      setBusy(false);
      setMessage(failure);
    });
  }, []);
  async function act(
    action: "google" | "github" | "login" | "signup" | "logout",
  ) {
    setBusy(true);
    setMessage("");
    try {
      if (action === "logout") {
        const res = await fetch("/api/v1/logout", { method: "POST" });
        if (!res.ok) throw Error();
        location.replace("/workspace");
        return;
      }
      if (!status?.supabase) return;
      const auth = await (client.current ??= connect(status.supabase));
      const redirectTo = location.origin + "/workspace";
      if (action === "google" || action === "github") {
        const { error } = await auth.signInWithOAuth({
          provider: action,
          options: { redirectTo },
        });
        if (error) throw error;
        return;
      }
      const { data, error } =
        action === "login"
          ? await auth.signInWithPassword({ email, password })
          : await auth.signUp({
              email,
              password,
              options: { emailRedirectTo: redirectTo },
            });
      if (error) throw error;
      if (data.session) await exchange(data.session.access_token);
      else
        setMessage("Check your email to confirm your account, then sign in.");
    } catch {
      setMessage(action === "logout" ? "Sign-out failed. Try again." : failure);
    } finally {
      setPassword("");
      setBusy(false);
    }
  }
  if (status?.authenticated)
    return (
      <div className="actions">
        Signed in · 24-hour file retention
        <button disabled={busy} onClick={() => act("logout")}>
          Sign out
        </button>
        {message}
      </div>
    );
  if (!status?.supabase) return message ? <p role="alert">{message}</p> : null;
  return (
    <details className="account" open={!!message || undefined}>
      <summary>Sign in or create an account</summary>
      <p>
        Guest files stay separate. Download them before signing in. Files expire
        after 24 hours.
      </p>
      <fieldset disabled={busy}>
        <div className="actions">
          <button onClick={() => act("google")}>Continue with Google</button>
          <button onClick={() => act("github")}>Continue with GitHub</button>
        </div>
        <form
          className="actions"
          onSubmit={(event) => {
            event.preventDefault();
            void act(
              (event.nativeEvent as SubmitEvent).submitter?.id === "signup"
                ? "signup"
                : "login",
            );
          }}
        >
          <label>
            Email
            <input
              required
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <label>
            Password
            <input
              required
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          <button className="primary">Sign in</button>
          <button id="signup">Create account</button>
        </form>
      </fieldset>
      {message && <p role="status">{message}</p>}
    </details>
  );
}
