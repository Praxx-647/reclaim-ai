import {configured,valid,hosted} from "../api/hosted";
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  ArrowUpRight,
  MapPin,
  ScanLine,
  GitMerge,
  ShieldCheck,
  PackageCheck,
  Eye,
  EyeOff,
  LocateFixed,
} from "lucide-react";
import { Brand, Field, Label, ActionLink } from "../components/ui";
const steps = [
  [
    ScanLine,
    "Report",
    "Describe the item and where it was last seen. Add a photo if you have one.",
  ],
  [
    GitMerge,
    "Investigate",
    "Compare descriptions, images, locations and timing across reports.",
  ],
  [
    ShieldCheck,
    "Verify",
    "Answer private questions so a reviewer can assess your claim.",
  ],
  [
    PackageCheck,
    "Recover",
    "Collect an approved item at a designated campus point.",
  ],
] as const;
export function Landing() {
  return (
    <div className="landing">
      <header className="publicnav">
        <Brand />
        <nav>
          <a href="#workflow">How it works</a>
          <Link to="/demo">Demo workspace</Link>
        </nav>
        <Link className="signin" to="/login">
          Sign in <ArrowUpRight size={15} />
        </Link>
      </header>
      <main id="main">
        <section className="hero">
          <div className="hero-copy">
            <Label>
              <span className="line" />
              Campus lost &amp; found
            </Label>
            <h1>
              Lost doesn’t
              <br />
              mean <em>gone.</em>
            </h1>
            <p>
              Connect the clues between lost and found reports, verify
              ownership, and find a safe way back to the belongings that matter.
            </p>
            <div className="buttons">
              <ActionLink primary to="/demo/reports/lost/new">
                Report a lost item
              </ActionLink>
              <ActionLink to="/demo/reports/found/new">
                Report a found item
              </ActionLink>
            </div>
            <Link className="quiet-link" to="/demo">
              Explore the synthetic demo <ArrowRight size={15} />
            </Link>
          </div>
          <figure className="mapcard">
            <div className="maphead">
              <span>
                <LocateFixed size={16} /> Investigation preview
              </span>
              <small>SYNTHETIC CASE</small>
            </div>
            <div className="map">
              <img
                src="/campus.svg"
                alt="Illustrated campus map linking a library lost report with a found report"
              />
              <span className="compass">↑ N</span>
            </div>
            <figcaption>
              <div>
                <Label>RC-1048</Label>
                <h3>Wireless earbuds</h3>
                <span>
                  <MapPin size={13} /> North Library
                </span>
              </div>
              <Link
                to="/demo/investigations/RC-1048"
                aria-label="Open wireless earbuds case"
              >
                <ArrowUpRight />
              </Link>
            </figcaption>
          </figure>
        </section>
        <section id="workflow">
          <Label>
            <span className="line" />
            The recovery workflow
          </Label>
          <h2>From report to reunion.</h2>
          <div className="steps">
            {steps.map(([Icon, title, body]) => (
              <article key={title}>
                <Icon />
                <h3>{title}</h3>
                <p>{body}</p>
              </article>
            ))}
          </div>
        </section>
      </main>
      <footer>
        <Brand />
        <span>Report. Investigate. Verify. Recover.</span>
        <Link to="/demo">Open demo ↗</Link>
      </footer>
    </div>
  );
}
export function Auth() {
  const navigate=useNavigate();
  const reg = useLocation().pathname === "/register";
  const [show, setShow] = useState(false);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <main id="main" className="auth">
      <Brand />
      <section className="panel">
        <Label>Account access</Label>
        <h1>{reg ? "Create an account" : "Welcome back"}</h1>
        <p>
          {configured ? "Hosted development uses synthetic accounts on the designated campus project." : "Hosted authentication is unconfigured. Use the synthetic workspace to explore."}
        </p>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if(!configured){setMsg("Live authentication is unavailable. No credentials were sent.");return}
            if(!valid){setMsg("Hosted development configuration is incomplete.");return}
            const fields=new FormData(e.currentTarget);
            const credentials={email:String(fields.get("email")),password:String(fields.get("password"))};
            setBusy(true);setMsg("");
            try{
             const result=reg?await hosted().auth.signUp(credentials):await hosted().auth.signInWithPassword(credentials);
             if(result.error)throw result.error;
             if(result.data.session)navigate("/app",{replace:true});
             else setMsg("If registration is available, check your email to confirm your account.");
            }catch{setMsg(reg?"Registration could not be completed. Check email delivery settings with the operator.":"Sign-in failed. Check your credentials or try again later.")}finally{setBusy(false)}
          }}
        >
          <Field label="Email">
            <input name="email" required type="email" autoComplete="email" />
          </Field>
          <Field label="Password">
            <span className="inputrow">
              <input
                required
                name="password" minLength={reg ? 8 : 1}
                type={show ? "text" : "password"}
                autoComplete={reg ? "new-password" : "current-password"}
              />
              <button
                type="button"
                aria-label={show ? "Hide password" : "Show password"}
                onClick={() => setShow(!show)}
              >
                {show ? <EyeOff /> : <Eye />}
              </button>
            </span>
          </Field>
          <button className="primary" disabled={busy}>
            {busy ? "Checking availability…" : reg ? "Register" : "Sign in"}
          </button>
          <p role="status">{msg}</p>
        </form>
        <Link to={reg ? "/login" : "/register"}>
          {reg ? "Already registered? Sign in" : "Create an account"}
        </Link>
        <hr />
        <ActionLink to="/demo">Enter synthetic demo</ActionLink>
      </section>
    </main>
  );
}
