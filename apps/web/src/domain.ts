export type Kind = "lost" | "found";
export type Stage = "watching" | "matched" | "failed" | "closed" | "queued";
export type Claim =
  | "answering"
  | "review"
  | "needs_evidence"
  | "rejected"
  | "approved"
  | "fulfilled";
export type Report = {
  id: string;
  name: string;
  kind: Kind;
  category: string;
  zone: string;
  time: string;
  summary: string;
  attributes: string;
  status: "open" | "recovered";
  stage: Stage;
  image?: string;
};
export type Candidate = {
  id: string;
  report: string;
  name: string;
  zone: string;
  time: string;
  image?: string;
  attributes: string;
  claim: Claim;
  components: [
    number | null,
    number | null,
    number | null,
    number | null,
    number | null,
  ];
  ranking: { score: number; coverage: number; explanation: string };
  contradiction?: string;
  pickup?: "scheduled" | "confirmed";
};
export type Action = {
  caseId: string;
  agent: "Intelligence" | "Detective" | "Verification" | "Recovery";
  summary: string;
  time: string;
  status: "done" | "failed";
  outcome: string;
};
export type Notice = {
  id: string;
  title: string;
  target: string;
  read: boolean;
};
export type Snapshot = {
  reports: Report[];
  matches: Candidate[];
  events: Action[];
  notices: Notice[];
};
export type Intake = Pick<
  Report,
  "name" | "kind" | "category" | "zone" | "time" | "summary" | "attributes"
>;
export interface WorkspaceService {
  read(): Promise<Snapshot>;
  create(
    input: Intake,
    attachments: { photos: File[]; privateDetail: string },
  ): Promise<string>;
  markRead(id: string): Promise<void>;
  submitAnswers(
    id: string,
    response: { answer: string; additionalContext: string },
  ): Promise<void>;
}
export const weights = [0.3, 0.3, 0.2, 0.1, 0.1];
export const factors = [
  "Description",
  "Image",
  "Physical features",
  "Location",
  "Time",
];
