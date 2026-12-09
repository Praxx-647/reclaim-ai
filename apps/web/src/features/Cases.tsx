import { useState } from "react";
import { Link, useParams, useLocation } from "react-router-dom";
import {
  ArrowUpRight,
  ScanLine,
  Activity,
  Headphones,
  MapPin,
  ImageOff,
} from "lucide-react";
import { useWorkspace } from "../app/state";
import {
  Head,
  Status,
  Label,
  Empty,
  Field,
  ActionLink,
} from "../components/ui";
import { type Action, type Report, type Stage } from "../domain";
const descriptions: Record<Stage, string> = {
  matched: "A candidate is available for comparison.",
  watching: "Waiting for another relevant report.",
  failed: "Evidence processing needs attention.",
  queued: "Saved in this session. Live processing is unavailable.",
  closed: "Recovery has been recorded.",
};
export function Timeline({ events }: { events: Action[] }) {
  return (
    <section className="panel">
      <Label>
        <Activity size={15} /> Synthetic agent activity
      </Label>
      {events.length ? (
        events.map((e) => (
          <div className="event" key={e.caseId + e.agent}>
            <i />
            <div>
              <b>{e.agent} Agent</b>
              <p>
                {e.summary} · {e.outcome}
              </p>
              <small>
                {e.time.replace("T", " · ")} · {e.status}
              </small>
            </div>
          </div>
        ))
      ) : (
        <Empty>No recorded actions for this report.</Empty>
      )}
    </section>
  );
}
export function Scanner({ report }: { report: Report }) {
  const [message, setMessage] = useState("");
  return (
    <section className="panel">
      <Label>
        <ScanLine size={16} /> Evidence scanner
      </Label>
      <h2>Item evidence</h2>
      <Media image={report.image} name={report.name} />
      <p>
        Synthetic fixture evidence ·{" "}
        {report.stage === "failed"
          ? "extraction failed"
          : report.stage === "queued"
            ? "awaiting processing"
            : "recorded"}
      </p>
      <dl>
        <dt>Reported characteristics</dt>
        <dd>{report.attributes || "Unknown"}</dd>
        <dt>Material</dt>
        <dd>Unknown · insufficient evidence</dd>
      </dl>
      {report.stage === "failed" && (
        <>
          <button
            onClick={() =>
              setMessage(
                "Retry requires a connected evidence worker. The fixture remains failed.",
              )
            }
          >
            Retry extraction
          </button>
          <p role="status">{message}</p>
        </>
      )}
    </section>
  );
}
export function Media({ image, name }: { image?: string; name: string }) {
  return image ? (
    <img
      className="media"
      src={image}
      alt={"Synthetic reference illustration of " + name}
    />
  ) : (
    <div className="nomedia">
      <ImageOff size={21} /> No reference image
    </div>
  );
}
export function Rows({
  reports,
  list = "investigations",
}: {
  reports: Report[];
  list?: string;
}) {
  return (
    <div className="rows">
      {reports.map((r) => (
        <Link key={r.id} to={"/demo/" + list + "/" + r.id}>
          <div>
            <small>
              {r.id} · {r.kind}
            </small>
            <strong>{r.name}</strong>
          </div>
          <Status value={list === "reports" ? r.status : r.stage} />
          <ArrowUpRight size={17} />
        </Link>
      ))}
    </div>
  );
}
export function Overview() {
  const { data } = useWorkspace();
  const m = data.matches.find((m) => m.claim === "answering");
  return (
    <>
      <Head
        title="Investigation overview"
        note="Your reports, case activity and next steps."
      />
      <div className="stats">
        {[
          [
            "Active cases",
            data.reports.filter((r) => r.status === "open").length,
            "investigations",
          ],
          ["Potential matches", data.matches.length, "matches"],
          [
            "Unread updates",
            data.notices.filter((n) => !n.read).length,
            "notifications",
          ],
        ].map(([title, n, path]) => (
          <Link to={"/demo/" + path} key={title}>
            <Label>{title}</Label>
            <strong>{n}</strong>
          </Link>
        ))}
      </div>
      {m && (
        <section className="spotlight">
          <div>
            <Label>
              <Headphones size={16} /> Verification requested
            </Label>
            <h2>{data.reports.find((r) => r.id === m.report)?.name}</h2>
            <p>
              A found report at the library entrance shares several
              characteristics.
            </p>
            <ActionLink primary to={"/demo/matches/" + m.id}>
              Review comparison
            </ActionLink>
          </div>
          <img src="/campus.svg" alt="Library report locations" />
        </section>
      )}
      <div className="columns">
        <section className="panel">
          <h2>Recent cases</h2>
          <Rows reports={data.reports.slice(0, 4)} />
        </section>
        <section className="panel">
          <h2>Recovery progress</h2>
          {data.matches
            .filter((m) => m.pickup)
            .map((m) => (
              <p key={m.id}>
                <Link to={"/demo/recovery/" + m.id}>{m.name} ↗</Link>
                <br />
                <Status value={m.pickup!} />
              </p>
            ))}
          <h3>Recent notification</h3>
          <Link to={data.notices[0].target}>{data.notices[0].title} ↗</Link>
        </section>
      </div>
      <Timeline events={data.events.slice(0, 2)} />
    </>
  );
}
export function Listing() {
  const { data } = useWorkspace();
  const reports = useLocation().pathname.endsWith("reports");
  const [q, setQuery] = useState(""),
    [kind, setKind] = useState(""),
    [status, setStatus] = useState("");
  const rows = data.reports.filter(
    (r) =>
      (r.name + " " + r.id + " " + r.zone)
        .toLowerCase()
        .includes(q.toLowerCase()) &&
      (!kind || r.kind === kind) &&
      (!status || (reports ? r.status : r.stage) === status),
  );
  return (
    <>
      <Head
        title={reports ? "My reports" : "Investigations"}
        note={
          reports
            ? "Find a lost or found report."
            : "Follow evidence processing and candidate discovery."
        }
      />
      <div className="filters">
        <Field label="Search">
          <input
            value={q}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Item, case ID or location"
          />
        </Field>
        <Field label="Report type">
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="">All types</option>
            <option>lost</option>
            <option>found</option>
          </select>
        </Field>
        <Field label="Status">
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All states</option>
            {(reports ? ["open", "recovered"] : Object.keys(descriptions)).map(
              (s) => (
                <option key={s}>{s}</option>
              ),
            )}
          </select>
        </Field>
      </div>
      <section className="panel">
        {rows.length ? (
          <Rows reports={rows} list={reports ? "reports" : "investigations"} />
        ) : (
          <Empty>No reports match these filters.</Empty>
        )}
      </section>
    </>
  );
}
export function Dossier() {
  const saved = useLocation().state?.saved;
  const { id } = useParams(),
    { data } = useWorkspace();
  const r = data.reports.find((r) => r.id === id);
  if (!r) return <Empty>Case unavailable in this workspace.</Empty>;
  const matches = data.matches.filter((m) => m.report === id);
  return (
    <>
      {saved && (
        <p role="status">
          Demo report saved in this session. Photos and private details were
          discarded.
        </p>
      )}
      <Label>{r.id} / Case dossier</Label>
      <Head title={r.name} note={r.summary} />
      <div className="casebar">
        <span>
          <MapPin size={15} />
          {r.zone}
        </span>
        <span>
          {r.kind} report · {r.status}
        </span>
        <Status value={r.stage} />
      </div>
      <p>{descriptions[r.stage]}</p>
      <div className="columns">
        <Scanner report={r} />
        <section className="panel">
          <Label>Candidate evidence</Label>
          <h2>Potential matches</h2>
          {matches.length ? (
            matches.map((m) => (
              <div key={m.id}>
                <small>{m.id}</small>
                <h3>{m.name}</h3>
                <p>
                  Verification · {m.claim.replace("_", " ")}
                  <br />
                  Recovery · {m.pickup || "awaiting authorization"}
                </p>
                <ActionLink to={"/demo/matches/" + m.id}>
                  Compare reports
                </ActionLink>
              </div>
            ))
          ) : (
            <Empty>No candidates recorded.</Empty>
          )}
        </section>
      </div>
      <Timeline events={data.events.filter((e) => e.caseId === id)} />
    </>
  );
}
