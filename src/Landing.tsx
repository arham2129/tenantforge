import { useState } from "react";
import { ArrowRight, ArrowUpRight, RotateCcw } from "lucide-react";
import { Brand, Express, Theme } from "./Identity";
import { Requests } from "./Requests";
import { Workspace } from "./api";
const sample: Workspace["projects"] = [
  {
    title: "Platform migration",
    decisions: [{ name: "Nora Hall", at: "2026-09-23T14:30:00Z" }],
    name: "Maya Chen",
    budget: 12400,
    status: "pending",
    steps: 2,
    stage: 2,
    rationale:
      "Move reporting to dedicated infrastructure ahead of the autumn release.",
  },
  {
    title: "Research sprint",
    name: "Nora Hall",
    budget: 6800,
    status: "pending",
    steps: 2,
    stage: 1,
    rationale:
      "Run eight customer interviews and test the new onboarding flow.",
  },
  {
    title: "Studio lighting",
    name: "Leo Park",
    budget: 2160,
    status: "approved",
    steps: 1,
    stage: 1,
    rationale: "Replace two studio lights for product shoots.",
  },
  {
    title: "New hire equipment",
    name: "Sam Ellis",
    budget: 6200,
    status: "approved",
    steps: 2,
    stage: 2,
    rationale: "Equip two designers joining next week.",
  },
  {
    title: "Studio offsite",
    name: "Nora Hall",
    budget: 1650,
    status: "declined",
    steps: 1,
    stage: 1,
    rationale: "Reserve an offsite venue for the planning day.",
  },
].map((p, i) => ({
  ...p,
  creator_id: i + 1,
  first_reviewer: p.stage === 2 ? 7 : null,
  id: 148 - i,
  created_at: "2026-09-" + (23 - i) + "T12:00:00Z",
}));
export default function Landing({ enter }: { enter: (m: string) => void }) {
  const [projects, set] = useState(sample),
    [message, say] = useState("");
  const [large, route] = useState(true);
  const [revision, reset] = useState(0);
  function restart(two: boolean) {
    route(two);
    set(
      sample.map((p, i) =>
        i
          ? p
          : two
            ? p
            : {
                ...p,
                budget: 2400,
                steps: 1,
                stage: 1,
                first_reviewer: null,
                decisions: [],
              },
      ),
    );
    reset((v) => v + 1);
    say("");
  }
  return (
    <main className="landing">
      <header>
        <Brand />
        <div className="directory">
          <a href="#routing">How it works</a>
          <a href="#example">Demo workspace</a>
          <a href="https://github.com/arham2129/tenantforge">
            GitHub <ArrowUpRight />
          </a>
        </div>
        <div className="line">
          <Theme />
          <button className="quiet" onClick={() => enter("login")}>
            Sign in
          </button>
          <button className="primary" onClick={() => enter("register")}>
            Create account <ArrowUpRight />
          </button>
        </div>
      </header>
      <section className="hero">
        <Express />
        <div className="dispatch">
          <div className="kicker">Project approvals</div>
          <h1>
            Budgets
            <br />
            <em>on track.</em>
          </h1>
          <p>
            Route requests by amount, see who reviews next and keep a record of
            every decision.
          </p>
          <div className="line">
            <button className="primary" onClick={() => enter("register")}>
              Get started <ArrowRight />
            </button>
            <a href="#example">
              Try a review <ArrowRight />
            </a>
          </div>
        </div>
      </section>
      <section id="routing" aria-label="Sample approval routes">
        <div>
          <span className="eyebrow">Sample policy · $5,000 threshold</span>
          <h2>Choose a budget</h2>
          <div className="fares">
            {[false, true].map((two) => (
              <button
                key={String(two)}
                aria-pressed={two === large}
                onClick={() => restart(two)}
              >
                {two ? "$12,400" : "$2,400"}
              </button>
            ))}
          </div>
        </div>
        <div className="pathway" aria-live="polite">
          <span className="eyebrow">
            {large ? "Two-step approval" : "Single approval"}
          </span>
          <ol data-recorded={projects[0].status !== "pending"}>
            <li>Submitted</li>
            {large && <li>Admin review</li>}
            <li>{large ? "Owner review" : "Admin or owner"}</li>
            <li>
              {projects[0].status === "pending"
                ? "Recorded"
                : projects[0].status}
            </li>
          </ol>
        </div>
        <a className="ticket" href="#example">
          <span className="eyebrow">Demo request · TF-148</span>
          <strong>
            Platform migration <ArrowRight />
          </strong>
          <i aria-hidden="true" />
        </a>
      </section>
      <section id="example">
        <div className="line">
          <div>
            <div className="eyebrow">Interactive demo · Northstar Studio</div>
            <h2>Take the owner’s seat</h2>
          </div>
          <button
            onClick={() => {
              restart(large);
              say("Demo reset");
            }}
          >
            <RotateCcw />
            Reset demo
          </button>
        </div>
        <p>
          {projects[0].status === "pending"
            ? "Open Platform migration to make the final decision."
            : "Reset the demo to try another decision."}{" "}
          Changes stay in this preview.
        </p>
        <div role="status">{message}</div>
        <Requests
          key={revision}
          projects={projects}
          reviewer
          busy={false}
          eligible={(p) =>
            (p.stage === 2 || p.steps === 1) && p.status === "pending"
          }
          decide={(verb, id) => {
            set(
              projects.map((p) =>
                p.id === id
                  ? {
                      ...p,
                      status: verb === "Approve" ? "approved" : "declined",
                    }
                  : p,
              ),
            );
            say(
              "Platform migration " +
                (verb === "Approve" ? "approved" : "declined") +
                " in the demo.",
            );
          }}
        />
      </section>
      <footer className="line">
        <Brand />
        <a href="https://github.com/arham2129/tenantforge">
          View source on GitHub ↗
        </a>
      </footer>
    </main>
  );
}
