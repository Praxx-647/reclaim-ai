import { useEffect, useRef, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, Inbox, X } from "lucide-react";
export function Brand() {
  return (
    <Link className="brand" to="/" aria-label="Reclaim home">
      <img src="/mark.svg" alt="" />
      RECLAIM
    </Link>
  );
}
export function Label({ children }: { children: ReactNode }) {
  return <div className="label">{children}</div>;
}
export function Status({ value }: { value: string }) {
  return (
    <span className={"status s-" + value}>{value.replaceAll("_", " ")}</span>
  );
}
export function ActionLink({
  to,
  children,
  primary = false,
}: {
  to: string;
  children: ReactNode;
  primary?: boolean;
}) {
  return (
    <Link className={"button " + (primary ? "primary" : "")} to={to}>
      {children}
      <ArrowUpRight size={16} />
    </Link>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="empty">
      <Inbox size={23} />
      <p>{children}</p>
    </div>
  );
}
export function Head({ title, note }: { title: string; note?: string }) {
  return (
    <header className="pagehead">
      <h1>{title}</h1>
      {note && <p>{note}</p>}
    </header>
  );
}
export function Field({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
    </label>
  );
}
export function Dialog({
  title,
  children,
  close,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    d?.showModal();
    return () => d?.close();
  }, []);
  return (
    <dialog ref={ref} aria-label={title} onCancel={close}>
      <div className="between">
        <h2>{title}</h2>
        <button aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
