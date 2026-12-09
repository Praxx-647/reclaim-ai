import {
  createContext,
  useContext,
  useEffect,
  useState,
  useCallback,
  type ReactNode,
} from "react";
import { workspace } from "../api/workspace";
import type { Snapshot, WorkspaceService } from "../domain";
type State = {
  data: Snapshot;
  service: WorkspaceService;
  refresh: () => Promise<void>;
  reviewer: boolean;
  setReviewer: (v: boolean) => void;
};
const Context = createContext<State | null>(null);
export function Provider({
  children,
  service = workspace,
}: {
  children: ReactNode;
  service?: WorkspaceService;
}) {
  const [data, setData] = useState<Snapshot>();
  const [error, setError] = useState(false);
  const [reviewer, setReviewer] = useState(false);
  const refresh = useCallback(async () => {
    setError(false);
    try {
      setData(await service.read());
    } catch {
      setError(true);
    }
  }, [service]);
  useEffect(() => {
    void refresh();
  }, [refresh]);
  if (error)
    return (
      <main role="alert">
        <h1>Workspace unavailable</h1>
        <button onClick={refresh}>Retry</button>
      </main>
    );
  if (!data) return <main role="status">Loading synthetic workspace…</main>;
  return (
    <Context.Provider value={{ data, service, refresh, reviewer, setReviewer }}>
      {children}
    </Context.Provider>
  );
}
export function useWorkspace() {
  const value = useContext(Context);
  if (!value) throw Error("Workspace provider required");
  return value;
}
