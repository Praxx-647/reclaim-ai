import { useState } from "react";
import { useParams } from "react-router-dom";
import { useWorkspace } from "../app/state";
import {
  ActionLink,
  Empty,
  Field,
  Head,
  Label,
  Status,
} from "../components/ui";
import { factors, weights } from "../domain";
import { Media } from "./Cases";
function usePair() {
  const { id } = useParams();
  const ws = useWorkspace();
  const m = ws.data.matches.find((x) => x.id === id);
  return { ...ws, m, r: ws.data.reports.find((r) => r.id === m?.report) };
}
export function Matches() {
  const { data } = useWorkspace();
  return (
    <>
      <Head
        title="Potential matches"
        note="Explore the evidence behind each candidate ranking."
      />
      <div className="cards">
        {data.matches.map((m) => (
          <section className="panel" key={m.id}>
            <Label>
              {m.id} / {m.report}
            </Label>
            <h2>{m.name}</h2>
            <p>
              {m.zone} · {m.time.replace("T", " ")}
            </p>
            <ActionLink to={"/demo/matches/" + m.id}>
              Compare reports
            </ActionLink>
          </section>
        ))}
      </div>
    </>
  );
}
export function Comparison() {
  const { m, r } = usePair();
  if (!m || !r) return <Empty>Comparison unavailable.</Empty>;
  const ranked = m.ranking;
  return (
    <>
      <Label>{m.id} / Comparison</Label>
      <Head
        title="Evidence comparison"
        note="This synthetic ranking helps prioritize investigation. Ownership requires separate verification."
      />
      <div className="columns">
        {[r, m].map((item, i) => (
          <section className="panel" key={i}>
            <Label>{i ? "Found candidate" : "Lost report"}</Label>
            <h2>{item.name}</h2>
            <Media image={item.image} name={item.name} />
            <dl>
              <dt>Characteristics</dt>
              <dd>{item.attributes}</dd>
              <dt>Location</dt>
              <dd>{item.zone}</dd>
              <dt>Local time</dt>
              <dd>{item.time.replace("T", " ")}</dd>
            </dl>
          </section>
        ))}
      </div>
      <section className="panel">
        <Label>Ranking breakdown</Label>
        <h2>{ranked.score} / 100</h2>
        <p>
          Available evidence covers {ranked.coverage}% of the configured
          weights. {ranked.explanation}
        </p>
        {m.components.map((v, i) => (
          <div className="factor" key={i}>
            <span>
              {factors[i]} · {weights[i] * 100}% weight
            </span>
            <meter min="0" max="1" value={v ?? 0} aria-label={factors[i]} />
            <small>
              {v === null ? "Missing" : Math.round(v * 100) + "/100"}
            </small>
          </div>
        ))}
        <p>
          {m.contradiction
            ? "Contradiction (−20 points): " + m.contradiction
            : "No recorded contradictions."}
        </p>
        <ActionLink primary to={"/demo/claims/" + m.id}>
          View verification
        </ActionLink>
      </section>
    </>
  );
}
export function Verification() {
  const { m, service, refresh } = usePair();
  const [err, setError] = useState("");
  if (!m) return <Empty>Verification unavailable.</Empty>;
  const active = ["answering", "needs_evidence"].includes(m.claim);
  return (
    <>
      <Label>{m.id} / Ownership</Label>
      <Head
        title="Ownership verification"
        note="Use fictional information only. Answers stay in this form and are discarded on submission."
      />
      <section className="panel narrow">
        <Status value={m.claim} />
        {active ? (
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                const form = new FormData(e.currentTarget);
                await service.submitAnswers(m.id, {
                  answer: String(form.get("answer") ?? ""),
                  additionalContext: String(form.get("context") ?? ""),
                });
                await refresh();
              } catch {
                setError("Session unavailable. Reopen the claim.");
              }
            }}
          >
            <h2>
              {m.claim === "needs_evidence"
                ? "Additional evidence requested"
                : "Describe a private detail"}
            </h2>
            <Field label="What identifying detail can you describe that was absent from the report?">
              <textarea name="answer" required maxLength={500} />
            </Field>
            <Field label="Additional context (optional)">
              <textarea name="context" maxLength={500} />
            </Field>
            <button className="primary">Submit for demo review</button>
            {err && <p role="alert">{err}</p>}
          </form>
        ) : (
          <>
            <h2>
              {m.claim === "review"
                ? "Awaiting human review"
                : m.claim === "rejected"
                  ? "Claim was declined"
                  : "Staff approval recorded"}
            </h2>
            <p>
              {m.claim === "rejected"
                ? "The available evidence did not establish ownership."
                : m.claim === "review"
                  ? "A reviewer must assess the evidence before collection."
                  : "View the recorded collection arrangements."}
            </p>
            {m.pickup && (
              <ActionLink to={"/demo/recovery/" + m.id}>
                Open recovery
              </ActionLink>
            )}
          </>
        )}
      </section>
    </>
  );
}
export function Recovery() {
  const { m } = usePair();
  if (!m?.pickup) return <Empty>No authorized collection for this case.</Empty>;
  return (
    <>
      <Label>{m.id} / Recovery</Label>
      <Head
        title={
          m.pickup === "confirmed"
            ? "Collection complete"
            : "Collection arrangements"
        }
      />
      <section className="panel">
        <Status value={m.pickup} />
        <h2>{m.name}</h2>
        <dl>
          <dt>Human authorization</dt>
          <dd>Approved by synthetic campus reviewer</dd>
          <dt>Designated point</dt>
          <dd>North Library service counter</dd>
          <dt>Collection window</dt>
          <dd>12 November · 14:00–17:00 campus time</dd>
        </dl>
        <p>
          {m.pickup === "confirmed"
            ? "Fixture receipt recorded. This case is closed."
            : "Bring the approved claim to the staffed counter. Pickup credentials are unavailable in the frontend demo."}
        </p>
      </section>
    </>
  );
}
