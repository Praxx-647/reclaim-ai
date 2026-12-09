import { useEffect, useState, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { LockKeyhole, ImagePlus } from "lucide-react";
import { ActionLink, Field, Head, Label, Empty } from "../components/ui";
import { useWorkspace } from "../app/state";
export function IntakeChoice() {
  return (
    <>
      <Head
        title="Report an item"
        note="Choose the report that describes your situation."
      />
      <div className="columns">
        {(["lost", "found"] as const).map((k) => (
          <section className="panel" key={k}>
            <h2>{k === "lost" ? "I lost something" : "I found something"}</h2>
            <p>
              {k === "lost"
                ? "Start with what you remember. A photo is optional."
                : "Record where you found the item and add a synthetic reference image."}
            </p>
            <ActionLink to={"/demo/reports/" + k + "/new"}>
              Start {k} report
            </ActionLink>
          </section>
        ))}
      </div>
    </>
  );
}
export function photoError(files: File[]) {
  if (files.length > 3) return "Choose up to three photos.";
  if (files.some((f) => !["image/jpeg", "image/png"].includes(f.type)))
    return "Choose a JPEG or PNG image.";
  if (files.some((f) => f.size > 8 * 1024 * 1024))
    return "Each image must be 8 MiB or smaller.";
  return "";
}
function Preview({ file }: { file: File }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    const u = URL.createObjectURL(file);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);
  return url ? (
    <img className="thumb" src={url} alt={"Local preview of " + file.name} />
  ) : null;
}
export function Intake() {
  const { kind } = useParams();
  const { service, refresh } = useWorkspace();
  const navigate = useNavigate();
  const [step, setStep] = useState(0),
    [error, setError] = useState(""),
    [files, setFiles] = useState<File[]>([]),
    [busy, setBusy] = useState(false);
  const [fields, setFields] = useState({
    name: "",
    category: "",
    summary: "",
    attributes: "",
    zone: "",
    time: "",
  });
  const [proof, setProof] = useState("");
  function value(key: keyof typeof fields) {
    return {
      value: fields[key],
      onChange: (e: { target: { value: string } }) =>
        setFields({ ...fields, [key]: e.target.value }),
    };
  }
  if (kind !== "lost" && kind !== "found")
    return <Empty>Unknown report type.</Empty>;
  async function next(e: FormEvent) {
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
    try {
      const id = await service.create(
        {
          ...fields,
          kind: kind === "found" ? "found" : "lost",
        },
        { photos: files, privateDetail: proof },
      );
      await refresh();
      navigate("/demo/reports/" + id, { state: { saved: true } });
    } catch {
      setError("The session report could not be saved. Try again.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Label>Synthetic intake</Label>
      <Head
        title={"Report a " + kind + " item"}
        note="Use fictional details. Reports last for this page session only."
      />
      <div className="formlayout">
        <form className="panel" onSubmit={next}>
          <div className="stepnav">
            {["Item details", "Time & place", "Private evidence"].map(
              (s, i) => (
                <span className={step === i ? "current" : ""} key={s}>
                  {i + 1}. {s}
                </span>
              ),
            )}
          </div>
          {step === 0 ? (
            <>
              <h2>Describe the item</h2>
              <Field label="Item name">
                <input required maxLength={100} {...value("name")} />
              </Field>
              <Field label="Category">
                <select required {...value("category")}>
                  <option value="">Select category</option>
                  {["Electronics", "Bags", "Drinkware", "Keys", "Other"].map(
                    (s) => (
                      <option key={s}>{s}</option>
                    ),
                  )}
                </select>
              </Field>
              <Field label="Description">
                <textarea required maxLength={1500} {...value("summary")} />
              </Field>
              <Field label="Brand, colour or material (optional)">
                <input maxLength={200} {...value("attributes")} />
              </Field>
            </>
          ) : step === 1 ? (
            <>
              <h2>Time and location</h2>
              <Field label="Approximate local date and time">
                <input type="datetime-local" required {...value("time")} />
              </Field>
              <Field label="Campus location">
                <select required {...value("zone")}>
                  <option value="">Select location</option>
                  {[
                    "North Library",
                    "West Hall",
                    "Library entrance",
                    "Sports complex",
                  ].map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </select>
              </Field>
              <Field
                label={
                  "Reference photos " +
                  (kind === "lost" ? "(optional)" : "(required)")
                }
              >
                <input
                  type="file"
                  multiple
                  accept="image/png,image/jpeg"
                  onChange={(e) => {
                    const f = Array.from(e.target.files || []);
                    const err = photoError(f);
                    setError(err);
                    setFiles(err ? [] : f);
                    if (err) e.target.value = "";
                  }}
                />
              </Field>
              <p>
                <ImagePlus size={16} /> JPEG or PNG, up to 3 files, 8 MiB each.
                Preview only.
              </p>
              <div>
                {files.map((f, i) => (
                  <Preview file={f} key={i + f.name} />
                ))}
              </div>
            </>
          ) : (
            <>
              <h2>Private distinguishing evidence</h2>
              <p>
                <LockKeyhole size={16} /> Use a fictional mark or accessory.
                This demo discards this field on submission.
              </p>
              <Field label="Private detail (optional)">
                <textarea
                  value={proof}
                  onChange={(e) => setProof(e.target.value)}
                  maxLength={500}
                />
              </Field>
              <hr />
              <Label>Report summary</Label>
              <h3>{fields.name}</h3>
              <p>{fields.summary}</p>
              <p>
                {fields.zone} · {fields.time.replace("T", " ")} · {files.length}{" "}
                photo(s)
              </p>
            </>
          )}
          {error && <p role="alert">{error}</p>}
          <div className="buttons">
            {step > 0 && (
              <button
                type="button"
                onClick={() => {
                  setStep(step - 1);
                  setError("");
                }}
              >
                Back
              </button>
            )}
            <button className="primary" disabled={busy}>
              {step === 2 ? "Save demo report" : "Continue"}
            </button>
          </div>
        </form>
        <section className="formnote">
          <Label>Report visibility</Label>
          <h3>Keep the proof private.</h3>
          <p>
            Put general characteristics in the description. Reserve identifying
            marks for the private evidence step.
          </p>
          <p>
            No photos are uploaded and no live investigation runs in this demo.
          </p>
        </section>
      </div>
    </>
  );
}
