import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type FormEvent,
} from "react";
import {
  Link,
  NavLink,
  Navigate,
  Outlet,
  useLocation,
  useNavigate,
  useParams,
} from "react-router-dom";
import type { Session } from "@supabase/supabase-js";
import {
  Activity,
  ArrowLeft,
  ArrowUpRight,
  Bell,
  FilePlus,
  Files,
  FolderSearch,
  GitMerge,
  ImageOff,
  ImagePlus,
  LayoutGrid,
  LockKeyhole,
  MapPin,
  Menu,
  PanelLeftClose,
  ScanLine,
  Settings as SettingsIcon,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  configured,
  hosted,
  hostedApi,
  HostedApiError,
  valid,
  type AdminClaimEvidence,
  type AdminClaimItem,
  type HostedClaim,
  type HostedHandover,
  type HostedInvestigation,
  type HostedMatchDetail,
  type HostedWorkspace,
  type Profile,
  type ReportSummary,
} from "../api/hosted";
import { ActionLink, Brand, Dialog, Empty, Field, Head, Label, Status } from "../components/ui";
import { factors, weights } from "../domain";
import { photoError } from "../features/Intake";

type HostedCtx = {
  token: string;
  profile: Profile;
  workspace?: HostedWorkspace;
  reports: ReportSummary[];
  fullBackendReady: boolean;
  refresh: () => Promise<void>;
  signOut: () => Promise<void>;
};

const Ctx = createContext<HostedCtx | null>(null);

function useHostedCtx() {
  const value = useContext(Ctx);
  if (!value) throw Error("Hosted workspace context required");
  return value;
}

function SignedPhoto({ photoId, alt }: { photoId?: string | null; alt: string }) {
  const { token } = useHostedCtx();
  const [url, setUrl] = useState<string>("");
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!photoId) {
      setUrl("");
      return;
    }
    const abort = new AbortController();
    setFailed(false);
    hostedApi
      .getPhotoAccess(token, photoId, abort.signal)
      .then((res) => {
        if (!abort.signal.aborted) setUrl(res.url);
      })
      .catch(() => {
        if (!abort.signal.aborted) setFailed(true);
      });
    return () => abort.abort();
  }, [photoId, token]);

  if (!photoId || failed) {
    return (
      <div className="nomedia">
        <ImageOff size={21} /> {failed ? "Protected image unavailable" : "No reference image"}
      </div>
    );
  }
  if (!url) return <div className="nomedia">Loading signed preview…</div>;
  return <img className="media" src={url} alt={alt} />;
}

const nav = [
  ["", "Overview", LayoutGrid],
  ["intake", "Report an item", FilePlus],
  ["reports", "My reports", Files],
  ["investigations", "Investigations", FolderSearch],
  ["matches", "Potential matches", GitMerge],
  ["notifications", "Notifications", Bell],
  ["settings", "Settings", SettingsIcon],
] as const;

export function HostedShell() {
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const [workspace, setWorkspace] = useState<HostedWorkspace>();
  const [profile, setProfile] = useState<Profile>();
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [fullBackendReady, setFullBackendReady] = useState(true);
  const [error, setError] = useState("");
  const [compact, setCompact] = useState(false);
  const [menu, setMenu] = useState(false);
  const location = useLocation();

  useEffect(() => {
    if (!valid) return;
    const { data } = hosted().auth.onAuthStateChange((_event, nextSession) => {
      setSession(nextSession);
    });
    return () => data.subscription.unsubscribe();
  }, []);

  const token = session?.access_token;

  const refresh = useCallback(async () => {
    if (!token) return;
    setError("");
    try {
      const ws = await hostedApi.getWorkspace(token);
      setWorkspace(ws);
      setProfile(ws.profile);
      setReports(ws.reports);
      setFullBackendReady(true);
    } catch (e) {
      if (e instanceof HostedApiError && e.status === 503) {
        // Fallback cleanly to Phase 3 read-only PostgREST endpoints when DATABASE_URL is not yet configured.
        try {
          const [prof, reps] = await Promise.all([
            hostedApi.getProfile(token),
            hostedApi.listReports(token),
          ]);
          setWorkspace(undefined);
          setProfile(prof);
          setReports(reps.items);
          setFullBackendReady(false);
        } catch (inner) {
          setError(inner instanceof Error ? inner.message : "Hosted data is unavailable.");
        }
      } else {
        setError(e instanceof Error ? e.message : "Hosted data is unavailable.");
      }
    }
  }, [token]);

  useEffect(() => {
    if (!token) return;
    void refresh();
  }, [token, refresh]);

  const signOut = useCallback(async () => {
    const result = await hosted().auth.signOut({ scope: "local" });
    if (result.error) throw result.error;
    setWorkspace(undefined);
    setProfile(undefined);
    setReports([]);
    setSession(null);
  }, []);

  if (!configured || !valid) {
    return (
      <main id="main" className="auth">
        <Brand />
        <Head
          title="Hosted configuration required"
          note="Set VITE_SUPABASE_URL, VITE_SUPABASE_PUBLISHABLE_KEY and VITE_API_BASE_URL in apps/web/.env."
        />
        <ActionLink to="/demo">Open synthetic demo</ActionLink>
      </main>
    );
  }

  if (session === null) return <Navigate to="/login" replace />;
  if (!token || (!profile && !error)) {
    return (
      <main id="main" className="auth">
        <Brand />
        <p role="status">Restoring workspace…</p>
      </main>
    );
  }
  if (error && !profile) {
    return (
      <main id="main" className="auth">
        <Brand />
        <p role="alert">
          {error}{" "}
          <button type="button" onClick={() => void refresh()}>
            Retry
          </button>
        </p>
        <button type="button" onClick={() => void signOut()}>
          Sign out
        </button>
      </main>
    );
  }

  const unread = workspace?.notices.filter((n) => !n.read).length ?? 0;

  const links = (
    <nav aria-label="Workspace navigation">
      {nav.map(([path, title, Icon]) => (
        <NavLink
          key={title}
          end={!path}
          to={"/app" + (path ? "/" + path : "")}
          onClick={() => setMenu(false)}
        >
          <Icon size={18} />
          <span>{title}</span>
        </NavLink>
      ))}
      {profile!.role === "admin" && (
        <NavLink to="/app/reviewer" onClick={() => setMenu(false)}>
          <ShieldCheck size={18} /> <span>Reviewer desk</span>
        </NavLink>
      )}
    </nav>
  );

  return (
    <Ctx.Provider
      value={{
        token,
        profile: profile!,
        workspace,
        reports,
        fullBackendReady,
        refresh,
        signOut,
      }}
    >
      <div className={"shell " + (compact ? "compact" : "")}>
        <aside>
          <Brand />
          {links}
          <button
            className="sidebar-toggle"
            type="button"
            onClick={() => setCompact(!compact)}
            aria-label="Toggle sidebar width"
          >
            <PanelLeftClose size={18} />
            <span>Collapse sidebar</span>
          </button>
        </aside>
        <div className="workspace">
          <header className="toolbar">
            <button
              className="mobilebutton"
              type="button"
              aria-label="Open navigation"
              onClick={() => setMenu(true)}
            >
              <Menu />
            </button>
            <span className="crumb">
              Live workspace / <b>{location.pathname.split("/")[2] || "Overview"}</b>
            </span>
            <div className="tools">
              <span className="label">
                <Sparkles size={14} />{" "}
                {workspace?.ai_mode === "gemini" ? "Live · Gemini" : "Live · Hosted"}
              </span>
              <Link aria-label={`Notifications, ${unread} unread`} to="/app/notifications">
                <Bell size={18} />
              </Link>
              <button type="button" onClick={() => void signOut()}>
                Sign out
              </button>
            </div>
          </header>
          <main id="main">
            <Outlet />
          </main>
        </div>
        {menu && (
          <Dialog title="Navigation" close={() => setMenu(false)}>
            {links}
          </Dialog>
        )}
      </div>
    </Ctx.Provider>
  );
}

export function Hosted() {
  const { profile, workspace, reports, fullBackendReady } = useHostedCtx();
  const nextMatch = workspace?.matches.find(
    (m) => m.is_lost_owner && (!m.claim_status || m.claim_status === "answering" || m.claim_status === "needs_evidence"),
  );

  return (
    <>
      <Label>Hosted workspace</Label>
      <Head
        title="My workspace"
        note="Persisted reports, autonomous agent investigations, verification and recovery."
      />
      {!fullBackendReady && (
        <section className="panel">
          <p role="status">
            Database write runtime is not configured in apps/api/.env yet; showing Phase 3 read-only profile and reports.
          </p>
        </section>
      )}

      <section className="panel">
        <Label>Verified profile</Label>
        <h2>{profile.display_name}</h2>
        <p>
          Campus role · {profile.role} · Locale {profile.locale}
        </p>
        <div className="buttons">
          <ActionLink primary to="/app/reports/lost/new">
            Report a lost item
          </ActionLink>
          <ActionLink to="/app/reports/found/new">Report a found item</ActionLink>
        </div>
      </section>

      {workspace && (
        <div className="stats">
          <Link to="/app/investigations">
            <Label>Active cases</Label>
            <strong>{workspace.reports.filter((r) => r.status === "open").length}</strong>
          </Link>
          <Link to="/app/matches">
            <Label>Potential matches</Label>
            <strong>{workspace.matches.length}</strong>
          </Link>
          <Link to="/app/notifications">
            <Label>Unread updates</Label>
            <strong>{workspace.notices.filter((n) => !n.read).length}</strong>
          </Link>
        </div>
      )}

      {nextMatch && (
        <section className="spotlight">
          <div>
            <Label>Potential match discovered</Label>
            <h2>{nextMatch.lost_name}</h2>
            <p>
              Matched with {nextMatch.found_name} ({nextMatch.score}/100) in {nextMatch.found_zone}.
            </p>
            <ActionLink primary to={`/app/matches/${nextMatch.id}`}>
              Review comparison
            </ActionLink>
          </div>
        </section>
      )}

      <section className="panel">
        <Label>Authorized reports</Label>
        <h3>My reports</h3>
        {reports.length ? (
          <div className="rows">
            {reports.map((r) => (
              <Link key={r.id} to={`/app/reports/${r.id}`}>
                <div>
                  <small>
                    {r.kind} · rev {r.revision}
                  </small>
                  <strong>{r.name}</strong>
                </div>
                <Status value={r.status} />
                <ArrowUpRight size={17} />
              </Link>
            ))}
          </div>
        ) : (
          <Empty>No reports yet. Submit a lost or found report to start an autonomous investigation.</Empty>
        )}
      </section>

      {workspace && workspace.events.length > 0 && (
        <section className="panel">
          <Label>
            <Activity size={15} /> Persisted agent activity
          </Label>
          {workspace.events.slice(0, 5).map((ev, i) => (
            <div className="event" key={`${ev.case_id}-${i}`}>
              <i />
              <div>
                <b>{ev.agent} Agent</b>
                <p>
                  {ev.summary} · {ev.outcome}
                </p>
                <small>{ev.time.slice(0, 16).replace("T", " · ")}</small>
              </div>
            </div>
          ))}
        </section>
      )}
    </>
  );
}

export function HostedIntakeChoice() {
  return (
    <>
      <Head title="Report an item" note="Submitted reports are investigated automatically by the backend agents." />
      <div className="columns">
        {(["lost", "found"] as const).map((k) => (
          <section className="panel" key={k}>
            <h2>{k === "lost" ? "I lost something" : "I found something"}</h2>
            <p>
              {k === "lost"
                ? "Describe where and when you lost the item. A photo is optional."
                : "Upload a private photo and record a private detail only the true owner would know."}
            </p>
            <ActionLink to={`/app/reports/${k}/new`}>Start {k} report</ActionLink>
          </section>
        ))}
      </div>
    </>
  );
}

export function HostedIntake() {
  const { kind } = useParams();
  const { token, refresh } = useHostedCtx();
  const navigate = useNavigate();
  const [step, setStep] = useState(0);
  const [error, setError] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  const [fields, setFields] = useState({
    name: "",
    category: "Electronics",
    summary: "",
    attributes: "",
    zone: "North Library",
    time: new Date().toISOString().slice(0, 16),
  });
  const [proof, setProof] = useState("");

  if (kind !== "lost" && kind !== "found") return <Empty>Unknown report type.</Empty>;

  function bind(key: keyof typeof fields) {
    return {
      value: fields[key],
      onChange: (e: { target: { value: string } }) => setFields({ ...fields, [key]: e.target.value }),
    };
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    if (step === 0 && (!fields.name.trim() || !fields.summary.trim())) {
      setError("Enter an item name and description.");
      return;
    }
    if (step === 1 && kind === "found" && !files.length) {
      setError("A found report needs at least one JPEG or PNG photo.");
      return;
    }
    if (step < 2) {
      setStep(step + 1);
      return;
    }
    setBusy(true);
    const reportKind = kind === "found" ? "found" : "lost";
    try {
      const created = await hostedApi.createReport(token, {
        kind: reportKind,
        name: fields.name,
        category: fields.category,
        zone: fields.zone,
        summary: fields.summary,
        attributes: fields.attributes,
        event_time: new Date(fields.time).toISOString(),
        private_detail: proof,
        submit: kind === "lost" && files.length === 0,
      });
      for (const file of files) {
        await hostedApi.uploadPhoto(token, created.id, file);
      }
      if (kind === "found" || files.length > 0) {
        await hostedApi.submitReport(token, created.id);
      }
      await refresh();
      navigate(`/app/investigations/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit report.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Label>Live submission</Label>
      <Head
        title={`Report a ${kind} item`}
        note="Private details and photos are stored securely and never shown publicly."
      />
      <div className="formlayout">
        <form className="panel" onSubmit={onSubmit}>
          <div className="stepnav">
            {["Item details", "Time & place", "Private evidence"].map((s, i) => (
              <span className={step === i ? "current" : ""} key={s}>
                {i + 1}. {s}
              </span>
            ))}
          </div>
          {step === 0 ? (
            <>
              <h2>Describe the item</h2>
              <Field label="Item name">
                <input required maxLength={100} {...bind("name")} />
              </Field>
              <Field label="Category">
                <select required {...bind("category")}>
                  {["Electronics", "Bags", "Drinkware", "Keys", "Other"].map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </Field>
              <Field label="Description">
                <textarea required maxLength={1500} {...bind("summary")} />
              </Field>
              <Field label="Brand, colour or material (optional)">
                <input maxLength={200} {...bind("attributes")} />
              </Field>
            </>
          ) : step === 1 ? (
            <>
              <h2>Time and location</h2>
              <Field label="Approximate local date and time">
                <input type="datetime-local" required {...bind("time")} />
              </Field>
              <Field label="Campus location">
                <select required {...bind("zone")}>
                  {["North Library", "Library entrance", "West Hall", "Sports complex"].map((z) => (
                    <option key={z}>{z}</option>
                  ))}
                </select>
              </Field>
              <Field label={`Reference photos ${kind === "lost" ? "(optional)" : "(required)"}`}>
                <input
                  type="file"
                  multiple
                  accept="image/png,image/jpeg"
                  onChange={(ev) => {
                    const picked = Array.from(ev.target.files || []);
                    const err = photoError(picked);
                    setError(err);
                    setFiles(err ? [] : picked);
                  }}
                />
              </Field>
              <p>
                <ImagePlus size={16} /> JPEG or PNG, EXIF/GPS stripped automatically before private storage.
              </p>
            </>
          ) : (
            <>
              <h2>Private distinguishing evidence</h2>
              <p>
                <LockKeyhole size={16} /> Used by the Verification Agent and human reviewer only.
              </p>
              <Field label="Private detail (hidden from public comparison)">
                <textarea value={proof} onChange={(e) => setProof(e.target.value)} maxLength={500} />
              </Field>
              <hr />
              <Label>Summary</Label>
              <h3>{fields.name}</h3>
              <p>{fields.summary}</p>
              <p>
                {fields.zone} · {files.length} photo(s)
              </p>
            </>
          )}
          {error && <p role="alert">{error}</p>}
          <div className="buttons">
            {step > 0 && (
              <button type="button" onClick={() => setStep(step - 1)}>
                Back
              </button>
            )}
            <button className="primary" disabled={busy}>
              {busy ? "Submitting…" : step === 2 ? "Submit report" : "Continue"}
            </button>
          </div>
        </form>
      </div>
    </>
  );
}

export function HostedListing() {
  const { workspace, reports } = useHostedCtx();
  const isReports = useLocation().pathname.endsWith("reports");
  const list = workspace?.reports ?? reports;
  return (
    <>
      <Head
        title={isReports ? "My reports" : "Investigations"}
        note="Real persisted records from hosted Supabase."
      />
      <section className="panel">
        {list.length ? (
          <div className="rows">
            {list.map((r) => (
              <Link key={r.id} to={`/app/${isReports ? "reports" : "investigations"}/${r.id}`}>
                <div>
                  <small>
                    {r.kind} · rev {r.revision}
                  </small>
                  <strong>{r.name}</strong>
                </div>
                <Status value={"stage" in r && !isReports ? String(r.stage) : r.status} />
                <ArrowUpRight size={17} />
              </Link>
            ))}
          </div>
        ) : (
          <Empty>No reports yet.</Empty>
        )}
      </section>
    </>
  );
}

export function HostedReportDetail() {
  const { id } = useParams();
  const { token, fullBackendReady } = useHostedCtx();
  const [report, setReport] = useState<ReportSummary>();
  const [inv, setInv] = useState<HostedInvestigation>();
  const [error, setError] = useState("");
  const [status, setStatus] = useState<number>();

  useEffect(() => {
    if (!id) return;
    const abort = new AbortController();
    setError("");
    if (fullBackendReady) {
      hostedApi
        .getInvestigation(token, id, abort.signal)
        .then((res) => {
          if (!abort.signal.aborted) {
            setInv(res);
            setReport(res.report);
          }
        })
        .catch((e: Error) => {
          if (!abort.signal.aborted) {
            setError(e.message);
            if (e instanceof HostedApiError) setStatus(e.status);
          }
        });
    } else {
      hostedApi
        .getReport(token, id, abort.signal)
        .then((res) => {
          if (!abort.signal.aborted) setReport(res);
        })
        .catch((e: Error) => {
          if (!abort.signal.aborted) {
            setError(e.message);
            if (e instanceof HostedApiError) setStatus(e.status);
          }
        });
    }
    return () => abort.abort();
  }, [id, token, fullBackendReady]);

  // Poll while worker is processing
  useEffect(() => {
    if (!id || !fullBackendReady || !inv) return;
    if (!["queued", "extracting", "retrieving", "evaluating"].includes(inv.report.stage)) return;
    const timer = setInterval(() => {
      hostedApi
        .getInvestigation(token, id)
        .then((res) => {
          setInv(res);
          setReport(res.report);
        })
        .catch(() => {});
    }, 2500);
    return () => clearInterval(timer);
  }, [id, token, fullBackendReady, inv]);

  return (
    <>
      <p>
        <Link className="quiet-link" to="/app">
          <ArrowLeft size={15} /> Back to workspace
        </Link>
      </p>
      {error ? (
        <section className="panel">
          <p role="alert">{error}</p>
          {status === 404 && <ActionLink to="/app">Return to workspace</ActionLink>}
        </section>
      ) : !report ? (
        <p role="status">Loading report…</p>
      ) : (
        <>
          <Label>Persisted case dossier</Label>
          <Head title={report.name} note={inv?.report.summary} />
          <div className="casebar">
            {inv && (
              <span>
                <MapPin size={15} /> {inv.report.zone}
              </span>
            )}
            <span>{report.kind} report</span>
            <span>Revision {report.revision}</span>
            <Status value={inv ? inv.report.stage : report.status} />
          </div>
          {inv && (
            <>
              <div className="columns">
                <section className="panel">
                  <Label>
                    <ScanLine size={16} /> Evidence scanner
                  </Label>
                  <h2>Item evidence</h2>
                  <SignedPhoto photoId={inv.photos[0]?.id} alt={report.name} />
                  {inv.observations.length ? (
                    <dl>
                      {inv.observations.map((o) => (
                        <div key={o.field}>
                          <dt>
                            {o.field.replace("_", " ")} ({o.provenance})
                          </dt>
                          <dd>{o.value}</dd>
                        </div>
                      ))}
                    </dl>
                  ) : (
                    <p>Intelligence extraction pending or no structured observations yet.</p>
                  )}
                </section>
                <section className="panel">
                  <Label>Candidate evidence</Label>
                  <h2>Potential matches</h2>
                  {inv.matches.length ? (
                    inv.matches.map((m) => (
                      <div className="notice" key={m.id}>
                        <div>
                          <strong>{m.name}</strong>
                          <p>
                            Score {m.score}/100 · Coverage {m.coverage}%
                          </p>
                        </div>
                        <ActionLink to={`/app/matches/${m.id}`}>Compare reports</ActionLink>
                      </div>
                    ))
                  ) : (
                    <Empty>
                      {inv.report.stage === "watching"
                        ? "Watching for matching opposite-kind reports."
                        : "No candidate matches recorded yet."}
                    </Empty>
                  )}
                </section>
              </div>
              <section className="panel">
                <Label>
                  <Activity size={15} /> Persisted agent timeline
                </Label>
                {inv.events.length ? (
                  inv.events.map((ev, i) => (
                    <div className="event" key={i}>
                      <i />
                      <div>
                        <b>{ev.agent} Agent</b>
                        <p>
                          {ev.summary} · {ev.outcome}
                        </p>
                        <small>{ev.time.slice(0, 16).replace("T", " · ")}</small>
                      </div>
                    </div>
                  ))
                ) : (
                  <Empty>No recorded actions yet.</Empty>
                )}
              </section>
            </>
          )}
        </>
      )}
    </>
  );
}

export function HostedMatches() {
  const { workspace } = useHostedCtx();
  const matches = workspace?.matches ?? [];
  return (
    <>
      <Head title="Potential matches" note="Ranked comparisons across your campus reports." />
      {matches.length ? (
        <div className="cards">
          {matches.map((m) => (
            <section className="panel" key={m.id}>
              <Label>{m.score} / 100</Label>
              <h2>{m.is_lost_owner ? m.found_name : m.lost_name}</h2>
              <p>
                {m.found_zone} · {m.found_time.slice(0, 16).replace("T", " ")}
              </p>
              <ActionLink to={`/app/matches/${m.id}`}>Compare reports</ActionLink>
            </section>
          ))}
        </div>
      ) : (
        <Empty>No potential matches yet. Detective automatically evaluates new opposite-kind reports.</Empty>
      )}
    </>
  );
}

export function HostedComparison() {
  const { id } = useParams();
  const { token } = useHostedCtx();
  const navigate = useNavigate();
  const [match, setMatch] = useState<HostedMatchDetail>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!id) return;
    const abort = new AbortController();
    hostedApi
      .getMatch(token, id, abort.signal)
      .then((res) => {
        if (!abort.signal.aborted) setMatch(res);
      })
      .catch((e: Error) => {
        if (!abort.signal.aborted) setError(e.message);
      });
    return () => abort.abort();
  }, [id, token]);

  if (error) return <p role="alert">{error}</p>;
  if (!match) return <p role="status">Loading comparison…</p>;

  async function startVerification() {
    if (!match) return;
    setBusy(true);
    setError("");
    try {
      const res = await hostedApi.startClaim(token, match.id);
      navigate(`/app/claims/${res.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start verification.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Label>Match comparison</Label>
      <Head
        title="Evidence comparison"
        note="Hybrid ranking combines descriptions, images, physical attributes, zone proximity and timestamps."
      />
      <div className="columns">
        {[
          { label: "Lost report", item: match.lost },
          { label: "Found candidate", item: match.found },
        ].map(({ label, item }) => (
          <section className="panel" key={label}>
            <Label>{label}</Label>
            <h2>{item.name}</h2>
            <SignedPhoto photoId={item.photo_id} alt={item.name} />
            <dl>
              <dt>Characteristics</dt>
              <dd>{item.attributes || "None specified"}</dd>
              <dt>Location</dt>
              <dd>{item.zone}</dd>
              <dt>Time</dt>
              <dd>{item.time.slice(0, 16).replace("T", " ")}</dd>
            </dl>
          </section>
        ))}
      </div>
      <section className="panel">
        <Label>Ranking breakdown</Label>
        <h2>{match.score} / 100</h2>
        <p>
          Coverage {match.coverage}%. {match.explanation}
        </p>
        {match.components.map((v, i) => (
          <div className="factor" key={factors[i]}>
            <span>
              {factors[i]} · {weights[i] * 100}% weight
            </span>
            <meter min="0" max="1" value={v ?? 0} aria-label={factors[i]} />
            <small>{v === null ? "Missing" : `${Math.round(v * 100)}/100`}</small>
          </div>
        ))}
        {match.contradiction && <p role="alert">Contradiction: {match.contradiction}</p>}
        {error && <p role="alert">{error}</p>}
        <div className="buttons">
          {match.claim_id ? (
            <ActionLink primary to={`/app/claims/${match.claim_id}`}>
              Open verification ({match.claim_status})
            </ActionLink>
          ) : (
            match.can_claim && (
              <button className="primary" type="button" disabled={busy} onClick={() => void startVerification()}>
                {busy ? "Preparing questions…" : "Verify ownership"}
              </button>
            )
          )}
        </div>
      </section>
    </>
  );
}

export function HostedVerification() {
  const { id } = useParams();
  const { token, refresh } = useHostedCtx();
  const [claim, setClaim] = useState<HostedClaim>();
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    try {
      const res = await hostedApi.getClaim(token, id);
      setClaim(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Claim unavailable.");
    }
  }, [id, token]);

  useEffect(() => {
    void load();
  }, [load]);

  if (error && !claim) return <p role="alert">{error}</p>;
  if (!claim) return <p role="status">Loading verification…</p>;

  const active = ["answering", "needs_evidence"].includes(claim.status);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!claim) return;
    setBusy(true);
    setError("");
    try {
      await hostedApi.submitAnswers(
        token,
        claim.id,
        claim.questions.map((q) => ({ question_id: q.id, text: answers[q.id] || "" })),
      );
      await load();
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit answers.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Label>Ownership verification</Label>
      <Head title={claim.item_name} note="Answer the Verification Agent's questions for human review." />
      <section className="panel narrow">
        <Status value={claim.status} />
        {active ? (
          <form onSubmit={onSubmit}>
            {claim.questions.map((q) => (
              <Field key={q.id} label={q.prompt}>
                <textarea
                  required
                  maxLength={500}
                  value={answers[q.id] || ""}
                  onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}
                />
              </Field>
            ))}
            {error && <p role="alert">{error}</p>}
            <button className="primary" disabled={busy}>
              {busy ? "Assessing…" : "Submit for reviewer decision"}
            </button>
          </form>
        ) : (
          <>
            <h2>
              {claim.status === "review"
                ? "Awaiting human review"
                : claim.status === "rejected"
                  ? "Claim was declined"
                  : "Ownership approved"}
            </h2>
            <p>{claim.decision_note || "A campus reviewer is assessing your evidence."}</p>
            {claim.handover_id && (
              <ActionLink primary to={`/app/recovery/${claim.handover_id}`}>
                Open collection instructions
              </ActionLink>
            )}
          </>
        )}
      </section>
    </>
  );
}

export function HostedRecovery() {
  const { id } = useParams();
  const { token } = useHostedCtx();
  const [handover, setHandover] = useState<HostedHandover>();
  const [pickupToken, setPickupToken] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!id) return;
    const abort = new AbortController();
    hostedApi
      .getHandover(token, id, abort.signal)
      .then((res) => {
        if (!abort.signal.aborted) setHandover(res);
      })
      .catch((e: Error) => {
        if (!abort.signal.aborted) setError(e.message);
      });
    return () => abort.abort();
  }, [id, token]);

  if (error && !handover) return <p role="alert">{error}</p>;
  if (!handover) return <p role="status">Loading recovery…</p>;

  async function reveal() {
    if (!handover) return;
    setBusy(true);
    setError("");
    try {
      const res = await hostedApi.revealHandoverToken(token, handover.id);
      setPickupToken(res.token);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not generate token.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Label>Recovery handover</Label>
      <Head title={handover.status === "confirmed" ? "Collection confirmed" : "Collection arrangements"} />
      <section className="panel narrow">
        <Status value={handover.status} />
        <h2>{handover.item_name}</h2>
        <dl>
          <dt>Designated point</dt>
          <dd>{handover.collection_point}</dd>
          <dt>Collection window</dt>
          <dd>{handover.pickup_window}</dd>
          {handover.receipt_id && (
            <>
              <dt>Recovery receipt ID</dt>
              <dd>{handover.receipt_id}</dd>
            </>
          )}
        </dl>
        {handover.can_reveal_token && (
          <>
            <button className="primary" type="button" disabled={busy} onClick={() => void reveal()}>
              {busy ? "Generating…" : pickupToken ? "Rotate one-time pickup token" : "Reveal one-time pickup token"}
            </button>
            {pickupToken && (
              <p role="status">
                Present this one-time token at the counter: <code>{pickupToken}</code>
              </p>
            )}
          </>
        )}
        {error && <p role="alert">{error}</p>}
      </section>
    </>
  );
}

export function HostedInbox() {
  const { token, workspace, refresh } = useHostedCtx();
  const notices = workspace?.notices ?? [];
  return (
    <>
      <Head title="Notifications" note="Match invitations, claim decisions and recovery updates." />
      <section className="panel">
        {notices.length ? (
          notices.map((n) => (
            <div className="notice" key={n.id}>
              <div>
                <Label>{n.read ? "Read" : "Unread"}</Label>
                <Link to={n.target}>{n.title} ↗</Link>
              </div>
              {!n.read && (
                <button
                  type="button"
                  onClick={async () => {
                    await hostedApi.markNotificationRead(token, n.id);
                    await refresh();
                  }}
                >
                  Mark as read
                </button>
              )}
            </div>
          ))
        ) : (
          <Empty>No notifications yet.</Empty>
        )}
      </section>
    </>
  );
}

export function HostedSettings() {
  const { profile, workspace, signOut } = useHostedCtx();
  return (
    <>
      <Head title="Workspace settings" />
      <section className="panel narrow">
        <Label>Authenticated account</Label>
        <h2>{profile.display_name}</h2>
        <p>
          Role: {profile.role} · AI mode: {workspace?.ai_mode ?? "hosted"}
        </p>
        <div className="buttons">
          <button className="primary" type="button" onClick={() => void signOut()}>
            Sign out
          </button>
          <ActionLink to="/demo">Open synthetic demo fallback</ActionLink>
        </div>
      </section>
    </>
  );
}

export function HostedReviewer() {
  const { token, profile } = useHostedCtx();
  const [claims, setClaims] = useState<AdminClaimItem[]>([]);
  const [selected, setSelected] = useState<AdminClaimEvidence>();
  const [reason, setReason] = useState("Corroborated private detail matches finder report.");
  const [point, setPoint] = useState("North Library service counter");
  const [pickupToken, setPickupToken] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    if (profile.role !== "admin") return;
    try {
      const res = await hostedApi.listAdminClaims(token);
      setClaims(res.items);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load reviewer queue.");
    }
  }, [profile.role, token]);

  useEffect(() => {
    void load();
  }, [load]);

  if (profile.role !== "admin") {
    return <Empty>Campus staff authorization is required for the reviewer desk.</Empty>;
  }

  async function inspect(claimId: string) {
    setError("");
    try {
      setSelected(await hostedApi.getAdminClaimEvidence(token, claimId));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Evidence unavailable.");
    }
  }

  async function decide(claimId: string, decision: "approve" | "reject" | "request_proof") {
    setError("");
    setMsg("");
    try {
      await hostedApi.decideClaim(token, claimId, {
        decision,
        reason,
        collection_point: point,
        pickup_window: "Next 24 hours · 09:00-18:00 campus time",
      });
      setMsg(`Recorded decision: ${decision}.`);
      setSelected(undefined);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Decision failed.");
    }
  }

  async function confirm(handoverId: string) {
    setError("");
    setMsg("");
    try {
      const res = await hostedApi.confirmHandover(token, handoverId, pickupToken[handoverId] || "");
      setMsg(`Confirmed handover. Receipt: ${res.receipt_id}`);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Token confirmation failed.");
    }
  }

  return (
    <>
      <Label>Staff authorization</Label>
      <Head title="Reviewer desk" note="Assess protected evidence and confirm campus handovers." />
      {msg && <p role="status">{msg}</p>}
      {error && <p role="alert">{error}</p>}
      <section className="panel">
        <h2>Claims queue</h2>
        {claims.length ? (
          claims.map((c) => (
            <div className="notice" key={c.id}>
              <div>
                <strong>{c.item_name}</strong>
                <p>
                  {c.assessment?.recommendation ? `AI recommendation: ${c.assessment.recommendation}` : "Awaiting evidence"}
                </p>
                {c.receipt_id && <small>Receipt: {c.receipt_id}</small>}
              </div>
              <Status value={c.status} />
              <div className="buttons">
                <button type="button" onClick={() => void inspect(c.id)}>
                  Inspect evidence
                </button>
                {c.handover_id && c.handover_status === "scheduled" && (
                  <>
                    <input
                      aria-label={`Pickup token for ${c.item_name}`}
                      placeholder="Pickup token"
                      value={pickupToken[c.handover_id] || ""}
                      onChange={(e) => setPickupToken({ ...pickupToken, [c.handover_id!]: e.target.value })}
                    />
                    <button className="primary" type="button" onClick={() => void confirm(c.handover_id!)}>
                      Confirm pickup
                    </button>
                  </>
                )}
              </div>
            </div>
          ))
        ) : (
          <Empty>No claims in the reviewer queue.</Empty>
        )}
      </section>

      {selected && (
        <section className="panel">
          <Label>Protected case evidence</Label>
          <h2>
            {selected.lost_item} ↔ {selected.found_item} ({selected.match_score}/100)
          </h2>
          <p>{selected.match_explanation}</p>
          <dl>
            <dt>Withheld finder details</dt>
            <dd>{selected.found_private_details.join("; ") || "None"}</dd>
            <dt>Withheld owner details</dt>
            <dd>{selected.lost_private_details.join("; ") || "None"}</dd>
            <dt>Claimant answers</dt>
            <dd>{selected.answers.map((a) => a.text).join(" | ") || "None"}</dd>
            <dt>AI assessment</dt>
            <dd>
              {selected.assessment?.recommendation} — {selected.assessment?.summary}
            </dd>
          </dl>
          <Field label="Decision reason">
            <input value={reason} onChange={(e) => setReason(e.target.value)} />
          </Field>
          <Field label="Collection point">
            <input value={point} onChange={(e) => setPoint(e.target.value)} />
          </Field>
          <div className="buttons">
            <button className="primary" type="button" onClick={() => void decide(selected.id, "approve")}>
              Approve &amp; schedule pickup
            </button>
            <button type="button" onClick={() => void decide(selected.id, "request_proof")}>
              Request more proof
            </button>
            <button type="button" onClick={() => void decide(selected.id, "reject")}>
              Reject claim
            </button>
          </div>
        </section>
      )}
    </>
  );
}
