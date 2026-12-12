# For Emerson

**Read `docs/CATCH_UP.md` first** (five minutes). It says how the project changed today and what is true now. Your agent loads `CLAUDE.md` at the repo root by itself once you pull.

## December 12, late afternoon: Sacha's server part is merged into this branch's structure (PR from `sacha/capacity-api`)

Nothing of yours was replaced. Your routes, shapes and tests stay; the additions sit inside them. All 26 of your tests still pass, plus 11 new ones.

**What the agent gets now** (matches `tools/agent.py` as written; checked by driving the real `Agent` class against a live server, with a stand-in for Ollama):
- Approving a deal that names a `model_id` and sits on an agent machine queues `{ "id", "kind": "serve", "model_id" }`.
- "Try it" queues `{ "id", "kind": "try", "model_id", "prompt" }` and waits for the one `stopped` reply.
- Decline, release, or the deal's time ending hands out `{ "id": <serve job id>, "kind": "stop" }` once.
- Every job is handed out once. A machine silent for 20 seconds fails its open jobs ("machine went offline").

**Things on your side that this needs:**
- **The match form should send `model_id` on `POST /deals`** (for a laptop, one of the machine's `models_available`). Without it a deal is approved with no job, as before. `DealRequest` in `web/src/types.ts` has the optional field now.
- **"Server error when the agent registers":** a likely cause is a `vitals.db` made before `has_nvidia`, `models_available`, `agent_status` and `tokens_per_s` were added to `machines`. `CREATE TABLE IF NOT EXISTS` does not add columns to an existing table, so the insert fails. `db.init()` now adds missing columns on startup and keeps the rows. Not checked against your actual file: restart the server on this branch and try again, or look at the traceback in the server window.
- **Desk:** a Release button on approved and signed deals, and the model's state under each deal's status. Small edits to `Desk.tsx`, `api.ts`, `types.ts`, `words.ts`.

**Buffer:** your global `BUFFER_PERCENT` is now only used for machines that did not join through the agent (none yet). Agent machines always have 0.

**Still not built:** spreadsheet import, `POST /events`, shapes above one machine, the fragmented count.
