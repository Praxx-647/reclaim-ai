# RECLAIM engineering instructions

Work in this repository on main. Preserve LICENSE and existing work. Use no additional branches or worktrees. Obtain explicit approval before committing or pushing. Keep changes within the requested phase and repository. Phase 1 delivers specifications only.

Read [product requirements](docs/PRODUCT_REQUIREMENTS.md), [decisions](docs/DECISIONS.md) and the [roadmap](docs/IMPLEMENTATION_ROADMAP.md) before changing scope. [System architecture](docs/SYSTEM_ARCHITECTURE.md) owns boundaries and matching. [Agent workflow](docs/AGENT_WORKFLOW.md) owns transitions. [Database schema](docs/DATABASE_SCHEMA.md) owns persistence. [API specification](docs/API_SPECIFICATION.md) owns external contracts. Update affected contracts together.

Enforce [security rules](docs/SECURITY.md) on the server and in storage. Never put credentials, real student data, protected answers or private photos in Git, logs, client bundles or fixtures. Keep mode explicit. Emit activity only from committed workflow events. Human authorization precedes handover.

Follow the [design system](docs/DESIGN_SYSTEM.md). Keep frontend and backend separate. Use typed boundaries, SQL migrations, lockfiles and a placeholder-only environment example when implementation begins. Exercise the [test plan](docs/TESTING_STRATEGY.md) at each milestone. Use [the rehearsal](docs/DEMO_SCENARIO.md) for acceptance. Report precisely which checks ran and which require credentials.
