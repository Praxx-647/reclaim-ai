import { useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import {
  LayoutGrid,
  FilePlus,
  Files,
  FolderSearch,
  GitMerge,
  Bell,
  Settings,
  PanelLeftClose,
  Menu,
  ShieldCheck,
  ChevronDown,
  FlaskConical,
} from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { Brand, Dialog } from "../components/ui";
import { useWorkspace } from "./state";
const nav = [
  ["", "Overview", LayoutGrid],
  ["intake", "Report an item", FilePlus],
  ["reports", "My reports", Files],
  ["investigations", "Investigations", FolderSearch],
  ["matches", "Potential matches", GitMerge],
  ["notifications", "Notifications", Bell],
  ["settings", "Settings", Settings],
] as const;
export function Shell() {
  const [compact, setCompact] = useState(false);
  const [menu, setMenu] = useState(false);
  const [profile, setProfile] = useState(false);
  const { reviewer, setReviewer, data } = useWorkspace();
  const location = useLocation();
  const reduced = useReducedMotion();
  const links = (
    <nav aria-label="Workspace navigation">
      {nav.map(([path, title, Icon]) => (
        <NavLink
          key={title}
          className={({ isActive }) =>
            location.pathname.endsWith("/new")
              ? path === "intake"
                ? "active"
                : ""
              : isActive
                ? "active"
                : ""
          }
          end={!path}
          to={"/demo" + (path ? "/" + path : "")}
          onClick={() => setMenu(false)}
          aria-label={title}
          title={title}
        >
          <Icon size={18} />
          <span>{title}</span>
        </NavLink>
      ))}
      {reviewer && (
        <NavLink to="/demo/reviewer" onClick={() => setMenu(false)}>
          <ShieldCheck size={18} /> Reviewer desk
        </NavLink>
      )}
    </nav>
  );
  return (
    <div className={"shell " + (compact ? "compact" : "")}>
      <aside>
        <Brand />
        {links}
        <button
          className="sidebar-toggle"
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
            aria-label="Open navigation"
            onClick={() => setMenu(true)}
          >
            <Menu />
          </button>
          <span className="crumb">
            Workspace / <b>{location.pathname.split("/")[2] || "Overview"}</b>
          </span>
          <div className="tools">
            <span className="demotag">
              <FlaskConical size={14} /> Synthetic demo
            </span>
            <Link
              aria-label={
                "Notifications, " +
                data.notices.filter((n) => !n.read).length +
                " unread"
              }
              to="/demo/notifications"
            >
              <Bell size={18} />
            </Link>
            <button
              onClick={() => setProfile(true)}
              aria-label="Workspace profile"
            >
              <span className="avatar">{reviewer ? "R" : "S"}</span>
              <ChevronDown size={14} />
            </button>
          </div>
        </header>
        <motion.main
          id="main"
          key={location.pathname}
          initial={reduced ? false : { opacity: 0.7 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.14 }}
        >
          <Outlet />
        </motion.main>
      </div>
      {menu && (
        <Dialog title="Navigation" close={() => setMenu(false)}>
          {links}
        </Dialog>
      )}
      {profile && (
        <Dialog
          title="Synthetic workspace profile"
          close={() => setProfile(false)}
        >
          <p>
            Choose a fixture perspective. This changes the demo presentation
            only.
          </p>
          <button
            onClick={() => {
              setReviewer(!reviewer);
              setProfile(false);
            }}
          >
            Switch to {reviewer ? "student" : "reviewer"} demo
          </button>
        </Dialog>
      )}
    </div>
  );
}
