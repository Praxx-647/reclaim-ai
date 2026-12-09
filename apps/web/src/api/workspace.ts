import { initial } from "./fixtures";
import type { WorkspaceService } from "../domain";
const state = structuredClone(initial);
export const workspace: WorkspaceService = {
  async read() {
    return structuredClone(state);
  },
  async create(input) {
    const id = "RC-" + crypto.randomUUID().slice(0, 8);
    state.reports.unshift({ ...input, id, status: "open", stage: "queued" });
    return id;
  },
  async markRead(id) {
    const n = state.notices.find((n) => n.id === id);
    if (n) n.read = true;
  },
  async submitAnswers(id) {
    const m = state.matches.find((m) => m.id === id);
    if (!m || !["answering", "needs_evidence"].includes(m.claim))
      throw Error("This session is closed.");
    m.claim = "review";
  },
};
