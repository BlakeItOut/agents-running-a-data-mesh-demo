# Detroit Opportunity Scan UI (scaffold)

One-screen UI for Streamhouse Builders Day 2026 — **BACKLOG #6 / PLAN C6**.

## Zones

1. **Prompt bar** — plain-language question → scan (scaffold records the prompt; live agent path later).
2. **Live map** — placeholder Detroit map with layered pins: buses, schools, 311, demolition-pipeline parcels.
3. **Current-state board** — one row per corridor / school cluster with an opportunity score.
4. **Ranked opportunity feed** — agent cards with evidence and approve / dismiss.
5. **Lineage / Trust** — placeholder Stream Lineage panel (toggle in the prompt bar).

All panels are labeled **MOCK DATA** until streams land.

## Run locally (one command)

From the repo root:

```bash
./ui/serve.sh
```

Then open [http://127.0.0.1:8080/](http://127.0.0.1:8080/).

Optional port:

```bash
PORT=9090 ./ui/serve.sh
```

Requires Python 3 (stdlib `http.server` only — no npm install).

## Stack

Plain HTML / CSS / ES modules. No framework (none existed in the repo). Driven by JSON files under [`data/`](data/).

## Mock → live swap

Schemas mirror the DDOT poller, portal dimension loader, and Open311 outputs. See [`data/README.md`](data/README.md). Replacing a mock file with a live export (same field names) is the intended upgrade path — not a UI rewrite.

## Verify smoke

With the server running:

```bash
curl -sf http://127.0.0.1:8080/index.html | head
curl -sf http://127.0.0.1:8080/data/vehicles.json | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["source"]=="mock" and d["records"]'
```
