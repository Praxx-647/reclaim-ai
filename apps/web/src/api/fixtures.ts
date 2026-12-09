import type { Candidate, Claim, Report, Snapshot } from "../domain";
const cases: [string, string, Report["stage"], Claim?, Candidate["pickup"]?][] =
  [
    ["Wireless earbuds", "Electronics", "matched", "answering"],
    ["Canvas backpack", "Bags", "watching"],
    ["Steel water bottle", "Drinkware", "matched", "approved", "scheduled"],
    ["Library keyring", "Keys", "closed", "fulfilled", "confirmed"],
    ["Wireless earbuds · second set", "Electronics", "matched", "rejected"],
    ["Pocket camera", "Electronics", "failed"],
    ["Grey pencil case", "Other", "matched", "review"],
    ["Sketchbook", "Other", "matched", "needs_evidence"],
  ];
const details = [
  "White shell, oval case",
  "Olive canvas",
  "Brushed steel",
  "Blue key ring",
  "White shell, round case",
  "Silver body",
  "Grey fabric",
  "Black cover",
];
const reports: Report[] = cases.map(([name, category, stage], i) => ({
  id: "RC-" + (1048 - i),
  name,
  category,
  stage,
  kind: i === 5 ? "found" : "lost",
  zone: i % 2 ? "West Hall" : "North Library",
  time: "2026-11-12T12:00",
  summary: [
    "Last seen on a reading desk on the library ground floor.",
    "Reported near the west entrance after afternoon classes.",
  ][i % 2],
  attributes: details[i],
  status: stage === "closed" ? "recovered" : "open",
  image: i === 5 ? "/camera.svg" : undefined,
}));
const matches: Candidate[] = cases.flatMap(([name, , , claim, pickup], i) =>
  claim
    ? [
        {
          id: "MT-" + (240 - i),
          report: reports[i].id,
          name: i === 0 ? "White earbuds in case" : name,
          zone: "Library entrance",
          time: "2026-11-12T12:40",
          attributes: i === 4 ? "White shell, oval case" : details[i],
          image: i === 0 || i === 4 ? "/earbuds.svg" : undefined,
          claim,
          pickup,
          components: [0.92, null, 0.9, 0.7, 1],
          ranking: {
            score: i === 4 ? 69 : 89,
            coverage: 70,
            explanation:
              i === 4
                ? "The find follows the loss in a nearby zone, but the case shapes differ. This is a historical declined claim."
                : "The descriptions and physical features overlap. The locations are nearby and the find follows the reported loss.",
          },
          contradiction:
            i === 4 ? "The reported case shape differs." : undefined,
        },
      ]
    : [],
);
export const initial: Snapshot = {
  reports,
  matches,
  events: reports.flatMap((r, i) => [
    {
      caseId: r.id,
      agent: "Intelligence" as const,
      summary:
        i === 5 ? "Image extraction interrupted" : "Public attributes recorded",
      time: "2026-11-12T12:41",
      status: i === 5 ? ("failed" as const) : ("done" as const),
      outcome: i === 5 ? "Fixture provider timeout" : "Item type indexed",
    },
    ...(i === 5
      ? []
      : [
          {
            caseId: r.id,
            agent: "Detective" as const,
            summary:
              r.stage === "watching"
                ? "Candidate search completed"
                : "Candidate comparison recorded",
            time: "2026-11-12T12:42",
            status: "done" as const,
            outcome:
              r.stage === "watching"
                ? "Watching for new reports"
                : "Comparison available",
          },
        ]),
    ...(i === 2 || i === 3
      ? [
          {
            caseId: r.id,
            agent: "Verification" as const,
            summary: "Staff decision recorded",
            time: "2026-11-12T13:12",
            status: "done" as const,
            outcome: "Claim approved",
          },
          {
            caseId: r.id,
            agent: "Recovery" as const,
            summary: i === 3 ? "Collection confirmed" : "Collection scheduled",
            time: "2026-11-12T13:30",
            status: "done" as const,
            outcome: i === 3 ? "Case closed" : "Counter pickup available",
          },
        ]
      : []),
  ]),
  notices: [
    {
      id: "N1",
      title: "Review the earbuds comparison",
      target: "/demo/matches/MT-240",
      read: false,
    },
    {
      id: "N2",
      title: "Water bottle ready for collection",
      target: "/demo/recovery/MT-238",
      read: false,
    },
  ],
};
