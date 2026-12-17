import Admin from "./Admin";
import { CreditCard, Settings } from "lucide-react";
import { useState, useEffect, useRef, ReactNode, FormEvent } from "react";
import {
  Inbox,
  Users,
  History,
  RefreshCw,
  Plus,
  Search,
  X,
  Check,
  Clock,
  Menu,
  Bell,
  GitBranch,
} from "lucide-react";
import { User, Workspace, Profile, api } from "./api";
import { Brand } from "./App";
const date = (d: string) =>
  new Date(d).toLocaleString("en", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
export default function Board({
  user,
  me,
  select,
  footer,
}: {
  user: User;
  me: Profile;
  select: (n: number) => void;
  footer: ReactNode;
}) {
  const [page, show] = useState(
      new URLSearchParams(location.search).has("billing") &&
        user.role === "owner"
        ? "Billing"
        : "Requests",
    ),
    [data, set] = useState<Workspace>(),
    [busy, lock] = useState(false),
    [error, fail] = useState(""),
    [msg, say] = useState(""),
    [filter, choose] = useState("All"),
    [q, search] = useState(""),
    [code, reveal] = useState(""),
    [open, toggle] = useState(false);
  const [modal, display] = useState(""),
    [target, pick] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null),
    heading = useRef<HTMLHeadingElement>(null);
  const projects = data?.projects ?? [],
    project = projects.find((p) => p.id === target);
  const owner = user.role === "owner";
  const eligible = (p: Workspace["projects"][number]) =>
    p.status === "pending" &&
    p.creator_id !== me.id &&
    user.role !== "member" &&
    p.first_reviewer !== me.id &&
    (p.steps === 1 || user.role === (p.stage === 1 ? "admin" : "owner"));
  const visible = projects.filter(
    (p) =>
      (filter === "All" ||
        (filter === "Needs my review"
          ? eligible(p)
          : p.status === filter.toLowerCase())) &&
      [p.name, p.title, p.rationale]
        .join(" ")
        .toLowerCase()
        .includes(q.toLowerCase()),
  );
  function openDialog(title: string, id = 0) {
    fail("");
    display(title);
    pick(id);
    dialog.current?.showModal();
  }
  async function refresh(path?: string, body?: object, message = "") {
    const previous = data;
    if (path === "preferences" && data && body) set({ ...data, ...body });
    lock(true);
    fail("");
    say("");
    try {
      if (path) {
        const result = await api<{ token?: string }>(
          path,
          user,
          body,
          path.startsWith("members/") || path === "preferences"
            ? "PATCH"
            : undefined,
        );
        if (result.token) reveal(result.token);
        if (path === "projects") {
          choose("All");
          search("");
        }
        dialog.current?.close();
        display("");
        say(message);
        if (modal) heading.current?.focus();
      }
      set(await api<Workspace>("workspace", user));
    } catch (e) {
      if (path === "preferences") set(previous);
      fail((e as Error).message);
    } finally {
      lock(false);
    }
  }
  useEffect(() => {
    void refresh();
  }, []);
  function post(e: FormEvent<HTMLFormElement>, path: string, message: string) {
    e.preventDefault();
    void refresh(
      path,
      Object.fromEntries(new FormData(e.currentTarget)),
      message,
    );
  }
  const tabs = [
    ["Requests", Inbox],
    ["Notifications", Bell],
    ["Workflows", GitBranch],
    ["Team", Users],
    ["Activity", History],
    ...(owner
      ? ([
          ["Billing", CreditCard],
          ["Operations", Settings],
        ] as const)
      : []),
  ] as const;
  const alert = error && <p role="alert">{error}</p>;
  return (
    <div className="shell">
      <aside className={open ? "expanded" : ""}>
        <div className="line">
          <Brand />
          <button
            className="menu"
            aria-expanded={open}
            aria-label="Menu"
            onClick={() => toggle(!open)}
          >
            <Menu />
          </button>
        </div>
        <select
          aria-label="Workspace"
          value={user.org_id}
          onChange={(e) => select(+e.target.value)}
        >
          {me.organizations.map((o) => (
            <option value={o.id} key={o.id}>
              {o.name}
            </option>
          ))}
          <option value={0}>Create or join workspace</option>
        </select>
        <nav>
          {tabs.map(([name, Icon]) => (
            <button
              key={name}
              aria-current={page === name ? "page" : undefined}
              onClick={() => {
                show(name);
                toggle(false);
                fail("");
                say("");
                reveal("");
              }}
            >
              <Icon />
              {name}
              {name === "Notifications" &&
                !!data?.notifications.some((n) => !n.seen) && (
                  <b className="count">
                    {data.notifications.filter((n) => !n.seen).length}
                  </b>
                )}
            </button>
          ))}
        </nav>
        <footer>
          <b>{me.name}</b>
          <small>{user.role}</small>
          {footer}
        </footer>
      </aside>
      <main className="desk">
        <div className="line">
          <div>
            <small>{user.org}</small>
            <h1 ref={heading} tabIndex={-1}>
              {page === "Requests" ? "Project requests" : page}
            </h1>
          </div>
          <div className="line">
            <button
              aria-label="Refresh"
              title="Refresh"
              disabled={busy}
              onClick={() => refresh()}
            >
              <RefreshCw />
            </button>
            {page === "Requests" && (
              <button
                className="primary"
                onClick={() => openDialog("New request")}
              >
                <Plus />
                New request
              </button>
            )}
          </div>
        </div>
        <div role="status">{msg}</div>
        {!modal && alert}
        {owner && (page === "Billing" || page === "Operations") && (
          <Admin key={page + String(busy)} user={user} page={page} />
        )}
        {page === "Requests" && (
          <>
            <div className="tools">
              <div className="search">
                <Search />
                <input
                  aria-label="Search requests"
                  placeholder="Search title or author"
                  value={q}
                  onChange={(e) => search(e.target.value)}
                />
              </div>
              <select
                aria-label="Filter requests"
                value={filter}
                onChange={(e) => choose(e.target.value)}
              >
                {[
                  "All",
                  ...(user.role === "member" ? [] : ["Needs my review"]),
                  "Pending",
                  "Approved",
                  "Declined",
                ].map((f) => (
                  <option key={f} value={f}>
                    {f === "All" ? "All statuses" : f}
                  </option>
                ))}
              </select>
            </div>
            <div className="line summary">
              <b>
                {visible.length} {visible.length === 1 ? "request" : "requests"}
              </b>
              <small>Newest first</small>
            </div>
            {visible.map((p) => (
              <article key={p.id}>
                <div>
                  <small>
                    #{p.id} · {p.name} · {date(p.created_at)}
                  </small>
                  <h2>{p.title}</h2>
                  <p>{p.rationale}</p>
                  <small className="stage">
                    {p.budget
                      ? "$" + p.budget.toLocaleString("en-US") + " · "
                      : ""}
                    {p.status === "pending"
                      ? p.steps === 2
                        ? p.stage === 1
                          ? "Step 1 of 2 · Admin review"
                          : "Step 2 of 2 · Owner review"
                        : "Admin or owner review"
                      : p.steps === 2
                        ? "Step " + p.stage + " of 2"
                        : "Single review"}
                  </small>
                </div>
                <div className="actions">
                  <span className={p.status}>
                    {p.status === "pending" ? (
                      <Clock />
                    ) : p.status === "approved" ? (
                      <Check />
                    ) : (
                      <X />
                    )}
                    {p.status}
                  </span>
                  {eligible(p) && (
                    <div className="line">
                      {["Decline", "Approve"].map((d) => (
                        <button
                          key={d}
                          className={d === "Approve" ? "primary" : ""}
                          onClick={() => openDialog(d, p.id)}
                        >
                          {d}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </article>
            ))}
            {!visible.length && (
              <div className="empty">
                <Inbox />
                <h2>
                  {busy
                    ? "Loading requests…"
                    : projects.length
                      ? "No matching requests"
                      : "No requests yet"}
                </h2>
                <p>
                  {projects.length
                    ? "Try another search or status."
                    : "Select New request to send a proposal for review."}
                </p>
              </div>
            )}
          </>
        )}
        {page === "Workflows" && (
          <section className="settings">
            <h2>Budget approval policy</h2>
            <p>
              {data?.policy?.threshold
                ? "Requests of $" +
                  data.policy.threshold.toLocaleString("en-US") +
                  " or more go to an admin first, then the owner. Lower amounts need one reviewer."
                : "All requests need one admin or owner decision."}
            </p>
            <p>
              Authors cannot review their own requests. A decline ends the
              review. Published changes apply only to new requests.
            </p>
            {data?.policy && <small>Current policy #{data.policy.id}</small>}
            {owner && data && (
              <form
                key={data.policy?.id}
                onSubmit={(e) => post(e, "workflows", "Policy published")}
              >
                <label>
                  Two-step threshold (USD)
                  <input
                    type="number"
                    name="threshold"
                    min="0"
                    max="1000000000"
                    required
                    defaultValue={data.policy?.threshold ?? 0}
                  />
                </label>
                <p>Enter 0 to use one reviewer for every request.</p>
                <button className="primary" disabled={busy}>
                  Publish policy
                </button>
              </form>
            )}
          </section>
        )}
        {page === "Notifications" && data && (
          <>
            <div className="line">
              <label className="check">
                <input
                  type="checkbox"
                  disabled={busy}
                  checked={data.email_enabled}
                  onChange={(e) =>
                    refresh(
                      "preferences",
                      { email_enabled: e.target.checked },
                      "Email preference saved",
                    )
                  }
                />
                Email updates and reminders
              </label>
              <button
                disabled={busy}
                onClick={() =>
                  refresh(
                    "notifications/read",
                    {},
                    "Notifications marked as read",
                  )
                }
              >
                Mark all read
              </button>
            </div>
            {data.notifications.length === 0 && (
              <p>No updates yet. New reviews and decisions will appear here.</p>
            )}
            {data.notifications.map((n) => (
              <article key={n.id}>
                <div>
                  {!n.seen && <b>New · </b>}
                  {n.body}
                </div>
                <small>{date(n.created_at)}</small>
              </article>
            ))}
          </>
        )}
        {page === "Team" && (
          <>
            <p>
              Owners manage access. Admins and owners review requests from
              others.
            </p>
            {owner && (
              <form
                className="invite"
                onSubmit={(e) => {
                  reveal("");
                  post(e, "invitations", "Invitation created");
                }}
              >
                <label>
                  Email
                  <input required type="email" name="email" />
                </label>
                <label>
                  Role
                  <select name="role">
                    <option value="member">Member</option>
                    <option value="admin">Admin</option>
                  </select>
                </label>
                <button className="primary" disabled={busy}>
                  Create invitation
                </button>
              </form>
            )}
            {code && (
              <section>
                <p>
                  An invitation email is queued. Share this code privately if
                  needed. It expires in 48 hours.
                </p>
                <code>{code}</code>
                <button onClick={() => reveal("")}>Hide code</button>
              </section>
            )}
            {data?.members.map((m) => (
              <article key={m.user_id}>
                <b>
                  {m.name} · #{m.user_id}
                </b>
                {owner && m.role !== "owner" ? (
                  <select
                    disabled={busy}
                    aria-label={"Role for " + m.name}
                    value={m.active ? m.role : "disabled"}
                    onChange={(e) => {
                      const role = e.target.value;
                      if (confirm("Set " + m.name + " to " + role + "?"))
                        void refresh(
                          "members/" + m.user_id,
                          { role },
                          "Access updated",
                        );
                    }}
                  >
                    <option value="member">Member</option>
                    <option value="admin">Admin</option>
                    <option value="disabled">Disabled</option>
                  </select>
                ) : (
                  <small>{m.active ? m.role : "disabled"}</small>
                )}
              </article>
            ))}
          </>
        )}
        {page === "Activity" &&
          data?.events.map((e) => (
            <article key={e.id}>
              <div>
                <b>{e.name}</b> {e.action} <b>{e.title}</b>
              </div>
              <small>{date(e.created_at)}</small>
            </article>
          ))}
        <dialog
          ref={dialog}
          aria-labelledby="modalTitle"
          onClose={() => {
            display("");
            fail("");
          }}
        >
          <h2 id="modalTitle">
            {modal === "New request"
              ? modal
              : modal + " “" + project?.title + "”?"}
          </h2>
          {modal && (
            <form
              key={modal}
              onSubmit={(e) => {
                if (modal === "New request")
                  post(e, "projects", "Request submitted");
                else {
                  e.preventDefault();
                  void refresh(
                    "projects/" + target + "/decision",
                    { status: modal === "Approve" ? "approved" : "declined" },
                    "Decision recorded",
                  );
                }
              }}
            >
              {modal === "New request" ? (
                <>
                  <label>
                    Project title
                    <input autoFocus required name="title" maxLength={100} />
                  </label>
                  <label>
                    Budget (USD)
                    <input
                      required
                      type="number"
                      min="0"
                      max="1000000000"
                      name="budget"
                      defaultValue={0}
                    />
                  </label>
                  {!!data?.policy?.threshold && (
                    <small>
                      From ${data.policy.threshold.toLocaleString("en-US")}, an
                      admin and the owner must review.
                    </small>
                  )}
                  <label>
                    Why is this needed?
                    <textarea
                      name="rationale"
                      rows={4}
                      required
                      maxLength={600}
                    />
                  </label>
                </>
              ) : (
                <p>
                  {modal === "Approve" &&
                  project?.stage === 1 &&
                  project.steps === 2
                    ? "The owner will review next. "
                    : ""}
                  This decision cannot be undone.
                </p>
              )}
              {alert}
              <div className="line">
                <button type="button" onClick={() => dialog.current?.close()}>
                  Cancel
                </button>
                <button className="primary" disabled={busy}>
                  {modal === "New request"
                    ? "Submit request"
                    : modal === "Approve"
                      ? "Confirm approval"
                      : "Confirm decline"}
                </button>
              </div>
            </form>
          )}
        </dialog>
      </main>
    </div>
  );
}
