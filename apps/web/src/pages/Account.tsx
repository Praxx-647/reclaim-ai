import { Link } from "react-router-dom";
import { useWorkspace } from "../app/state";
import { ActionLink, Head, Label, Status } from "../components/ui";
export function Inbox() {
  const { data, service, refresh } = useWorkspace();
  return (
    <>
      <Head
        title="Notifications"
        note="Updates from your synthetic investigations."
      />
      <section className="panel">
        {data.notices.map((n) => (
          <div className="notice" key={n.id}>
            <div>
              <Label>{n.read ? "Read" : "Unread"}</Label>
              <Link to={n.target}>{n.title} ↗</Link>
            </div>
            {!n.read && (
              <button
                onClick={async () => {
                  await service.markRead(n.id);
                  await refresh();
                }}
              >
                Mark as read
              </button>
            )}
          </div>
        ))}
      </section>
    </>
  );
}
export function Settings() {
  const { reviewer, setReviewer } = useWorkspace();
  return (
    <>
      <Head title="Workspace settings" />
      <section className="panel narrow">
        <Label>Synthetic persona</Label>
        <h2>{reviewer ? "Campus reviewer" : "Student reporter"}</h2>
        <p>
          Switch perspectives to explore the staff review queue. Both
          perspectives use public, fictional examples.
        </p>
        <button onClick={() => setReviewer(!reviewer)}>
          Switch to {reviewer ? "student" : "reviewer"} demo
        </button>
        {reviewer && (
          <p>
            <Link to="/demo/reviewer">Open reviewer desk ↗</Link>
          </p>
        )}
      </section>
    </>
  );
}
export function Reviewer() {
  const { reviewer, data } = useWorkspace();
  if (!reviewer)
    return (
      <>
        <Head title="Reviewer demo" />
        <ActionLink to="/demo/settings">
          Choose the reviewer perspective
        </ActionLink>
      </>
    );
  return (
    <>
      <Label>Synthetic staff perspective</Label>
      <Head
        title="Reviewer desk"
        note="Review summaries of fictional cases. Production decisions require backend authorization."
      />
      <section className="panel">
        <h2>Pending claims</h2>
        {data.matches
          .filter((m) => ["review", "needs_evidence"].includes(m.claim))
          .map((m) => (
            <div className="notice" key={m.id}>
              <div>
                <small>{m.id}</small>
                <h3>{m.name}</h3>
                <p>
                  {m.claim === "needs_evidence"
                    ? "Escalation · corroboration requested"
                    : "Awaiting staff assessment"}{" "}
                  · Public comparison available
                </p>
                <Link to={"/demo/matches/" + m.id}>
                  Inspect case evidence ↗
                </Link>
              </div>
              <Status value={m.claim} />
            </div>
          ))}
      </section>
      <section className="panel">
        <h2>Example review history</h2>
        {data.matches
          .filter((m) =>
            ["approved", "fulfilled", "rejected"].includes(m.claim),
          )
          .map((m) => (
            <div className="notice" key={m.id}>
              <span>{m.name}</span>
              <Status value={m.claim} />
            </div>
          ))}
      </section>
    </>
  );
}
