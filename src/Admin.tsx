import { useState, useEffect } from "react";
import { api, User } from "./api";
import { Download, ExternalLink } from "lucide-react";
type Usage = {
  plan: string;
  seats: number;
  limit: number;
  configured: boolean;
  customer: boolean;
  period_end: number | null;
  history: { period: string; requests: number }[];
  retention: number;
  sso: boolean;
  issuer: string;
  can_enforce: boolean;
  pending: number;
  failed: number;
};
export default function Admin({ user, page }: { user: User; page: string }) {
  const [data, set] = useState<Usage>(),
    [error, fail] = useState(""),
    [msg, say] = useState(""),
    [busy, lock] = useState(false);
  async function run(action = "", body = {}) {
    lock(true);
    fail("");
    say("");
    try {
      if (action) {
        const result = await api<{ url?: string }>(
          action,
          user,
          body,
          action === "operations" ? "PATCH" : "POST",
        );
        if (result.url) {
          window.location.assign(result.url);
          return;
        }
        say(
          action === "operations"
            ? "Workspace settings saved"
            : "Subscription updated",
        );
      }
      set(await api<Usage>("usage", user));
    } catch (e) {
      fail((e as Error).message);
    } finally {
      lock(false);
    }
  }
  useEffect(() => {
    void run();
  }, []);
  return (
    <section className="admin">
      {error && <p role="alert">{error}</p>}
      <div role="status">{msg}</div>
      {data &&
        (page === "Billing" ? (
          <>
            <section className="plan">
              <div className="line">
                <h2>{data.plan} plan</h2>
                <small>Stripe test mode</small>
              </div>
              <p>
                {data.seats} of {data.limit} seats in use
              </p>
              <progress
                aria-label="Seats in use"
                value={Math.min(data.seats, data.limit)}
                max={data.limit}
              />
              {data.seats >= data.limit && (
                <p>Free a seat or change plans before adding a teammate.</p>
              )}
              {data.period_end && (
                <p>
                  Current period ends{" "}
                  {new Date(data.period_end * 1000).toLocaleDateString()}
                </p>
              )}
              {!data.configured ? (
                <p>
                  Checkout is unavailable. Configure Stripe test credentials and
                  a recurring price to enable billing.
                </p>
              ) : (
                <div className="line">
                  {data.plan === "Free" && (
                    <button
                      className="primary"
                      disabled={busy}
                      onClick={() => run("billing/checkout")}
                    >
                      Upgrade to Team <ExternalLink />
                    </button>
                  )}
                  {data.customer && (
                    <>
                      <button
                        disabled={busy}
                        onClick={() => run("billing/portal")}
                      >
                        Manage subscription <ExternalLink />
                      </button>
                      <button
                        disabled={busy}
                        onClick={() => run("billing/sync")}
                      >
                        Sync subscription
                      </button>
                    </>
                  )}
                </div>
              )}
            </section>
            <h2>Monthly usage</h2>
            <p>Submitted requests by calendar month, in UTC.</p>
            {!data.history.length && <p>No requests submitted yet.</p>}
            {data.history.map((r) => (
              <article key={r.period}>
                <b>
                  {new Date(r.period).toLocaleDateString("en", {
                    month: "long",
                    year: "numeric",
                    timeZone: "UTC",
                  })}
                </b>
                <span>
                  {r.requests} {r.requests === 1 ? "request" : "requests"}
                </span>
              </article>
            ))}
          </>
        ) : (
          <>
            <h2>Workspace health</h2>
            <article>
              Pending requests<b>{data.pending}</b>
            </article>
            <article>
              Failed project emails<b>{data.failed}</b>
            </article>
            <h2>Audit history</h2>
            <a
              className="export"
              href={"/api/organizations/" + user.org_id + "/audit.csv"}
            >
              <Download />
              Download audit CSV
            </a>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                const sso = f.has("sso");
                if (
                  sso !== data.sso &&
                  !confirm(
                    "Changing SSO requirements may block password users. Continue?",
                  )
                )
                  return;
                void run("operations", {
                  retention: Number(f.get("days")),
                  sso,
                });
              }}
            >
              <h2>Notification retention</h2>
              <p>
                Older in-app notifications are removed automatically. Audit
                records are kept.
              </p>
              <label>
                Keep notifications for
                <select name="days" defaultValue={data.retention}>
                  {[30, 90, 365].map((d) => (
                    <option key={d} value={d}>
                      {d} days
                    </option>
                  ))}
                </select>
              </label>
              <h2>Single sign-on</h2>
              <p>{data.issuer || "No identity provider configured."}</p>
              <label className="check">
                <input
                  type="checkbox"
                  name="sso"
                  defaultChecked={data.sso}
                  disabled={!data.can_enforce}
                />
                Require SSO for this workspace
              </label>
              {!data.can_enforce && (
                <p>
                  Only an owner signed in through the configured provider can
                  enable SSO.
                </p>
              )}
              <button disabled={busy} className="primary">
                Save settings
              </button>
            </form>
          </>
        ))}
    </section>
  );
}
