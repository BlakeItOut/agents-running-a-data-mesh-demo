# Vendored pstack skills

These skill folders (everything under `.cursor/skills/` except the project-local
`confluent-*`, `flink-sql`, `verify-confluent`, and `verify-mesh-telemetry`
skills) are vendored from
[Lauren Tan (poteto)](https://github.com/poteto)'s **pstack**, published by Cursor
in [`cursor/plugins` → `pstack/`](https://github.com/cursor/plugins/tree/main/pstack)
(MIT). A standalone mirror lives at [backnotprop/pstack](https://github.com/backnotprop/pstack).

The MIT license text is in [`pstack-LICENSE`](./pstack-LICENSE). Copyright (c) 2026 Lauren Tan.

Do not strip this notice or the license file when updating the vendor copy.

## Load path convention (Grok Build / Cursor Cloud Agents)

**Choice:** vendor pstack into **`.cursor/skills/<skill-name>/`** (and the
`poteto-agent` delegate into **`.cursor/agents/poteto-agent.md`**).

**Why this path:** Grok Build cloud agents for this repo discover project skills
from `.cursor/skills/` (see the session skill catalog root). That matches
pstack's Cursor harness mapping (project skills = `.cursor/skills/`). Claude
Code would use `.claude/skills/`; Codex/OpenCode would use `.agents/skills/`.
This repo's agent setup is Cursor / Grok Build, so `.cursor/skills/` is the
directory agents actually load.

**Not used:** installing pstack only as a user plugin under `~/.cursor/plugins/`
— cloud agents on this repo would not reliably see that. Project-vendored
skills travel with the checkout and PR.

**Sync pin:** backnotprop/pstack `@94ebba6275c36a116d99b2057deb94ae8123bcd4`
(2026-12-12). Re-copy `skills/` from that mirror (or `cursor/plugins` `pstack/skills/`)
into `.cursor/skills/`, keep project-local verify/confluent/flink skills, and
refresh `pstack-LICENSE` + this notice.
