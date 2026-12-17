import { useEffect, useState, FormEvent } from "react";
import { LogOut, ArrowLeft } from "lucide-react";
import { api, Profile } from "./api";
import Board from "./Board";

import { Brand, Blueprint, Theme } from "./Identity";
import Landing from "./Landing";
export default function App() {
  const [me, set] = useState<Profile>(),
    [oid, select] = useState(0),
    [mode, go] = useState("home"),
    [error, fail] = useState(""),
    [busy, lock] = useState(true);
  const [options, configure] = useState({ local: false, sso: false }),
    [notice, info] = useState("");
  useEffect(() => {
    api<typeof options>("auth/options")
      .then(configure)
      .catch(() => fail("Unable to load sign-in options."));
  }, []);
  const org = me?.organizations.find((o) => o.id === oid);
  async function load(id?: number) {
    const p = await api<Profile>("me");
    set(p);
    const preferred = Number(new URLSearchParams(location.search).get("org"));
    select(
      id ??
        p.organizations.find((o) => o.id === preferred)?.id ??
        p.organizations[0]?.id ??
        0,
    );
  }
  useEffect(() => {
    load()
      .catch((e) => {
        if (e.message !== "Sign in again") fail(e.message);
      })
      .finally(() => lock(false));
  }, []);
  function change(m: string) {
    go(m);
    window.scrollTo(0, 0);
    fail("");
    info("");
  }
  async function send(e: FormEvent<HTMLFormElement>, path: string) {
    e.preventDefault();
    lock(true);
    fail("");
    try {
      const result = await api<{ id: number; verify?: boolean }>(
        path,
        undefined,
        Object.fromEntries(new FormData(e.currentTarget)),
      );
      if (result.verify) {
        change("verify");
      } else if (mode === "forgot") {
        change("reset");
      } else if (mode === "reset") {
        change("login");
        info("Password changed. Sign in with your new password.");
      } else if (path.startsWith("auth/logout")) {
        set(undefined);
        change("login");
      } else await load(path.startsWith("auth/") ? undefined : result.id);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      lock(false);
    }
  }
  const signout = (
    <form onSubmit={(e) => send(e, "auth/logout")}>
      <button disabled={busy} className="quiet">
        <LogOut /> Sign out
      </button>
      <button
        className="quiet"
        type="button"
        disabled={busy}
        onClick={async () => {
          try {
            await api("auth/logout-all", undefined, {});
            set(undefined);
            change("login");
          } catch (e) {
            fail((e as Error).message);
          }
        }}
      >
        Sign out everywhere
      </button>
    </form>
  );
  const alert = error && <p role="alert">{error}</p>;
  if (me && org)
    return (
      <Board
        key={oid}
        me={me}
        user={{ org_id: oid, user_id: me.id, role: org.role, org: org.name }}
        select={select}
        footer={
          <>
            {alert}
            {signout}
          </>
        }
      />
    );
  if (!me && mode === "home")
    return busy ? (
      <main className="loading">
        <Brand />
        Loading workspace…
      </main>
    ) : (
      <Landing enter={change} />
    );
  const register = mode === "register";
  return (
    <main className="gate">
      <section className="intro">
        <div className="line">
          <Brand />
          <Theme />
        </div>
        <Blueprint />
        <div>
          <h1>{me ? "Find your team." : "A clear path to approval."}</h1>
          <p>
            {me
              ? me.email
              : "Send project requests to the right people and follow each decision from submission to sign-off."}
          </p>
        </div>
        {me ? (
          signout
        ) : (
          <button className="quiet" onClick={() => change("home")}>
            <ArrowLeft />
            Back to overview
          </button>
        )}
      </section>
      <section className="entry">
        {alert}
        {me ? (
          <>
            <h2>Create a workspace</h2>
            <form onSubmit={(e) => send(e, "organizations")}>
              <label>
                Organization name
                <input required name="name" maxLength={80} />
              </label>
              <button className="primary" disabled={busy}>
                Create workspace
              </button>
            </form>
            <hr />
            <h2>Join your team</h2>
            <form onSubmit={(e) => send(e, "invitations/accept")}>
              <label>
                Invitation code
                <input name="token" required />
              </label>
              <button disabled={busy}>Join workspace</button>
            </form>
            {me.organizations.length > 0 && (
              <button
                className="quiet"
                onClick={() => select(me.organizations[0].id)}
              >
                Back to workspace
              </button>
            )}
          </>
        ) : (
          <>
            <h2>
              {
                {
                  login: "Sign in",
                  register: "Create your account",
                  verify: "Verify your email",
                  forgot: "Recover your account",
                  reset: "Choose a new password",
                }[mode]
              }
            </h2>
            {notice && <p role="status">{notice}</p>}
            {(mode === "verify" || mode === "reset") && (
              <p>
                {mode === "reset"
                  ? "If the account exists, a code has been sent. "
                  : "Enter the verification code. "}
                {options.local
                  ? "Open the latest matching file in .local/dev/mail on this computer."
                  : "Check your email."}{" "}
                Codes expire in 30 minutes.
              </p>
            )}
            <form key={mode} onSubmit={(e) => send(e, "auth/" + mode)}>
              {register && (
                <label>
                  Full name
                  <input
                    autoComplete="name"
                    name="name"
                    required
                    maxLength={80}
                  />
                </label>
              )}
              {["login", "register", "forgot"].includes(mode) ? (
                <label>
                  Email
                  <input
                    required
                    type="email"
                    autoComplete="email"
                    name="email"
                  />
                </label>
              ) : (
                <label>
                  Security code
                  <input
                    required
                    autoComplete="one-time-code"
                    name="token"
                    minLength={32}
                  />
                </label>
              )}
              {["login", "register", "reset"].includes(mode) && (
                <label>
                  Password
                  <input
                    required
                    name="password"
                    autoComplete={
                      mode === "login" ? "current-password" : "new-password"
                    }
                    type="password"
                    minLength={12}
                    maxLength={128}
                  />
                </label>
              )}
              {(register || mode === "reset") && (
                <small>Use at least 12 characters.</small>
              )}
              <button disabled={busy} className="primary">
                {
                  {
                    login: "Sign in",
                    register: "Register",
                    verify: "Verify email",
                    forgot: "Send reset code",
                    reset: "Reset password",
                  }[mode]
                }
              </button>
            </form>
            {mode === "login" && (
              <>
                {options.sso && <a href="/api/auth/sso">Sign in with SSO</a>}
                <button className="quiet" onClick={() => change("forgot")}>
                  Forgot password?
                </button>
              </>
            )}
            <button
              className="quiet"
              onClick={() => change(mode === "login" ? "register" : "login")}
            >
              {mode === "login" ? "Create account" : "Back to sign in"}
            </button>
          </>
        )}
      </section>
    </main>
  );
}
