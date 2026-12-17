import { useRef, useState } from "react";
import {
  ArrowRight,
  Check,
  ChevronRight,
  Clock3,
  Search,
  X,
  CircleDashed,
  CheckCircle2,
  XCircle,
} from "lucide-react";
import { Workspace } from "./api";
import { Blueprint } from "./Identity";
type Project = Workspace["projects"][number];
export const money = (v: number) =>
  new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(v);
const when = (d: string) =>
  new Date(d).toLocaleDateString("en-US", { month: "short", day: "numeric" });
export const initials = (name: string) =>
  name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0])
    .join("")
    .toUpperCase();
const stage = (p: Project) =>
  p.steps === 2
    ? p.stage === 1
      ? "Admin review"
      : "Owner review"
    : "Single review";
function Status({ p }: { p: Project }) {
  const Icon =
    p.status === "pending"
      ? Clock3
      : p.status === "approved"
        ? CheckCircle2
        : XCircle;
  return (
    <span className={"state " + p.status}>
      <Icon />
      {p.status === "pending" ? stage(p) : p.status}
    </span>
  );
}
export function Overview({ projects }: { projects: Project[] }) {
  const sum = (state: string) =>
    projects.reduce((n, p) => (p.status === state ? n + p.budget : n), 0);
  const pending = sum("pending"),
    approved = sum("approved"),
    declined = sum("declined");
  const total = approved + pending + declined;
  const count = projects.filter((p) => p.status === "pending").length;
  return (
    <section className="overview" aria-label="Budget overview">
      <div className="pendingTotal">
        <div className="eyebrow">Pending budget</div>
        <strong>{money(pending)}</strong>
        <span>
          {count} {count === 1 ? "request" : "requests"} awaiting review
        </span>
      </div>
      <div className="mix">
        <div>
          <span>Approved</span>
          <b>{money(approved)}</b>
        </div>
        <div>
          <span>Declined</span>
          <b>{money(declined)}</b>
        </div>
        <svg aria-label="Budget by status" role="img" viewBox="0 0 240 8">
          <title>
            {money(pending)} pending, {money(approved)} approved,{" "}
            {money(declined)} declined
          </title>
          {total > 0 && (
            <>
              <rect
                width={(240 * pending) / total}
                height="8"
                fill="var(--accent)"
              />
              <rect
                x={(240 * pending) / total}
                width={(240 * approved) / total}
                height="8"
                fill="var(--green)"
              />
              <rect
                x={(240 * (pending + approved)) / total}
                width={(240 * declined) / total}
                height="8"
                fill="var(--red)"
              />
            </>
          )}
        </svg>
      </div>
      <Blueprint />
    </section>
  );
}
export function Requests({
  projects,
  reviewer,
  eligible,
  decide,
  busy,
}: {
  projects: Project[];
  reviewer: boolean;
  eligible: (p: Project) => boolean;
  decide: (action: string, id: number) => void;
  busy: boolean;
}) {
  const [filter, choose] = useState("All"),
    [q, search] = useState(""),
    [id, select] = useState<number>();
  const drawer = useRef<HTMLDialogElement>(null);
  const current = projects.find((p) => p.id === id);
  const mine = projects.filter(eligible).length;
  const visible = projects.filter(
    (p) =>
      (filter === "All" ||
        (filter === "Needs my review"
          ? eligible(p)
          : p.status === filter.toLowerCase())) &&
      [p.title, p.name, p.rationale, String(p.id)]
        .join(" ")
        .toLowerCase()
        .includes(q.trim().toLowerCase()),
  );
  function inspect(p: Project) {
    select(p.id);
    drawer.current?.showModal();
  }
  function action(verb: string, p: Project) {
    drawer.current?.close();
    decide(verb, p.id);
  }
  return (
    <>
      <Overview projects={projects} />
      <section className="register" aria-label="Approval queue">
        <div className="tools">
          <div className="segments">
            <button
              aria-pressed={filter === "All"}
              onClick={() => choose("All")}
            >
              All requests <b>{projects.length}</b>
            </button>
            {reviewer && (
              <button
                aria-pressed={filter === "Needs my review"}
                onClick={() => choose("Needs my review")}
              >
                Needs my review <b>{mine}</b>
              </button>
            )}
          </div>
          <div className="filters">
            <label className="search">
              <Search />
              <input
                type="search"
                aria-label="Search requests"
                placeholder="Search requests"
                value={q}
                onChange={(e) => search(e.target.value)}
              />
            </label>
            <select
              aria-label="Filter requests"
              value={filter}
              onChange={(e) => choose(e.target.value)}
            >
              {[
                "All",
                ...(reviewer ? ["Needs my review"] : []),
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
        </div>
        <div className="listHead" aria-hidden="true">
          <span>Project</span>
          <span>Requested by</span>
          <span>Status</span>
          <span>Budget</span>
          <span />
        </div>
        {visible.map((p) => (
          <article className="request" key={p.id}>
            <div>
              <h2>
                <button className="titleLink" onClick={() => inspect(p)}>
                  {p.title}
                </button>
              </h2>
              <small>
                TF-{String(p.id).padStart(3, "0")} · {when(p.created_at)}
              </small>
            </div>
            <span className="person">
              <i className={"avatar tone" + (p.name.charCodeAt(0) % 4)}>
                {initials(p.name)}
              </i>
              {p.name}
            </span>
            <Status p={p} />
            <strong>{money(p.budget)}</strong>
            <span className="inspect" aria-hidden="true">
              <ChevronRight />
            </span>
          </article>
        ))}
        {!visible.length && (
          <div className="empty">
            <CircleDashed />
            <h2>
              {busy
                ? "Loading requests…"
                : projects.length
                  ? "No matching requests"
                  : "No requests yet"}
            </h2>
            {!busy &&
              (projects.length ? (
                <button
                  onClick={() => {
                    search("");
                    choose("All");
                  }}
                >
                  Clear filters
                </button>
              ) : (
                <p>Select New request to submit your first proposal.</p>
              ))}
          </div>
        )}
      </section>
      <dialog
        ref={drawer}
        className="drawer"
        aria-label="Request details"
        onClose={() => select(undefined)}
      >
        {current && (
          <>
            <div className="line">
              <small>TF-{String(current.id).padStart(3, "0")}</small>
              <button
                onClick={() => drawer.current?.close()}
                className="icon"
                aria-label="Close details"
              >
                <X />
              </button>
            </div>
            <h2>{current.title}</h2>
            <strong>{money(current.budget)}</strong>
            <Status p={current} />
            <p>{current.rationale}</p>
            <h3>Review path</h3>
            <ol className="steps">
              <li>
                <Check />
                {current.name} submitted · {when(current.created_at)}
              </li>
              {(current.steps === 2
                ? ["Admin review", "Owner review"]
                : ["Admin or owner review"]
              ).map((label, n) => {
                const result =
                  n + 1 < current.stage
                    ? "approved"
                    : n + 1 === current.stage
                      ? current.status
                      : current.status === "declined"
                        ? "skipped"
                        : "waiting";
                const review = current.decisions?.[n];
                const Icon =
                  result === "approved"
                    ? Check
                    : result === "declined"
                      ? X
                      : result === "pending"
                        ? Clock3
                        : CircleDashed;
                return (
                  <li key={label}>
                    <Icon />
                    <div>
                      {label}
                      {review && (
                        <div className="reviewer">
                          {review.name} ·{" "}
                          {new Date(review.at).toLocaleString("en-US", {
                            month: "short",
                            day: "numeric",
                            hour: "numeric",
                            minute: "2-digit",
                          })}
                        </div>
                      )}
                    </div>
                    <small>{result}</small>
                  </li>
                );
              })}
            </ol>
            {eligible(current) ? (
              <div className="line">
                <button
                  aria-label={"Decline " + current.title}
                  onClick={() => action("Decline", current)}
                >
                  Decline
                </button>
                <button
                  className="primary"
                  aria-label={"Approve " + current.title}
                  onClick={() => action("Approve", current)}
                >
                  Approve
                  <ArrowRight />
                </button>
              </div>
            ) : (
              current.status === "pending" && (
                <p>Waiting for another eligible reviewer.</p>
              )
            )}
          </>
        )}
      </dialog>
    </>
  );
}
