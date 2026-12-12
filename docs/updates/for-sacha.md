# For Sacha

## December 12, about 12:10pm: your PR is merged, plus two changes on top

- **Merged.** Checked on a real model on Emerson's laptop: approve loaded it, "Try it" answered at 73.4 tokens a second, release unloaded it.
- **Your tests needed the join code.** `test_jobs.py` registered machines without it, so the branch went red after the merge. Fixed: `join()` there now sends `join_code`.
- **New: a machine can join from a browser** (`via: "browser"` on register). It is on the board but `free()` returns 0 for it, so it is never offered or held, and the plan skips it. `migrate()` got the new `via` column. See the top of `docs/api.md`.
- **New: the server serves the built web app** when `web/dist` exists, so one public address carries everything.
- **Still open from your PR:** the match form does not send `model_id` yet. That is waiting on Tin's matcher.
- **One thing to look at:** if an agent restarts while its job is `running`, the server still shows the job running but nothing is loaded, and "Try it" fails. Stopping the job on re-register would fix it.

## December 12, about 11:40am: machines now need a join code

`POST /agents/register` takes `join_code` and refuses a wrong one with `403 bad_join_code` (setting `JOIN_CODE`). The agent takes `--code`. The server is now reachable from any network; the address and code are in the team chat, not in the repo.

## December 12, about 11:20am: reply to your two points

1. **No buffer on laptops: agreed.** The branch has one global setting, `BUFFER_PERCENT`, defaulting to 0. Your rule (zero for laptops, on for an imported fleet) is better. Replace mine with it.
2. **Your additions to the request formats: not checked yet.** Your `api.md` is not on GitHub; only `scaffold/first-hour` is. Please push your branch. The agent is already written and tested against these shapes, so they need to match or one side changes:
   - Stop: `{ "job": { "id": 7, "kind": "stop" } }`, where `id` is the serve job being stopped. The agent answers `status: "stopped"` on that job.
   - Serve: `model_id` on the job, one of the names in the agent's fixed list, for example `llama3.2:1b`.
   - Try: `{ "id": 8, "kind": "try", "prompt": "..." }`. One reply with `status: "stopped"`, `reply` and `tokens_per_s`.
   - Per-laptop counts: the agent does not use them. The Board reads `machine_id`, `up`, `running` and `periods` on each `/capacity` row.
3. **Did you start from `scaffold/first-hour`?** It already has first versions of your routes (see below). If you built from the handoff alone, there are now two servers. Push yours or pull this one before either of us writes more.

## December 12: put your laptop on the board

Steps are in `docs/machines.md`. About ten minutes. Emerson will send the server's address in the team chat.

## December 12, afternoon: what the agent now expects from the job queue

The agent (`tools/agent.py`) now runs jobs. It is written against section 8.2b of the plan, plus one thing the plan leaves out. Please build the server side to match, or say what to change.

- **`GET /agents/jobs/next`** should hand a job to its machine once, then not again.
  - `{ "job": { "id": 7, "kind": "serve", "model_id": "<name>" } }` when a deal on that machine is approved.
  - `{ "job": { "id": 8, "kind": "try", "model_id": "<name>", "prompt": "<one line>" } }` for "Try it".
  - **New, not in the plan:** `{ "job": { "id": 7, "kind": "stop" } }` when the deal is declined, released or ends. The plan says the agent unloads the model then, but gives no way to tell it. `id` is the serve job to stop.
- **`POST /agents/jobs/{id}/status`** receives:
  - serve: `loading`, then `running`, later `stopped`. `failed` with a `note` if the model is not on the agent's list or not downloaded.
  - try: one call with `status: "stopped"`, the `reply` and `tokens_per_s`. `failed` with a `note` if nothing is being served.
- **The heartbeat** carries `status` (`idle`, `testing`, `loading`, `running`), `job_id` and the latest `tokens_per_s`.
- **Which model does a deal run?** A job needs a `model_id`, but a deal has no model column. It has to come from the match form when the deal is registered. This needs a field on `POST /deals` and a column on `deals`.
- **"Did not fit".** When a model fails to load in the speed test, the agent has nowhere to report it. `POST /measurements` requires a time per token. Suggest allowing `ms_per_token: null` with `source_note: "did not fit"`.

## December 12, midday: your routes have a first version on the branch

To get the first-hour skeleton running, first versions of your routes were written. They are minimal and real, and they are yours to keep, change or replace. `docs/api.md` opens with every place they differ from the plan.

**Already there, in `api/capacity/routes.py` and `api/agents/`:**
- Machines: register, heartbeat, down after 20 seconds of silence, `GET /machines`.
- Partners: add, list, set what each may sell.
- Deals: register with a hold in one transaction, list, approve, decline, extend, sign, hold expiry, and the same-customer conflict flag.
- `GET /capacity`, `GET /allocable`, `POST /check`, and a working Desk with Requests, Partners and Machines tabs.

**Still yours to build:**
- ~~The job queue~~ done on `sacha/capacity-api`.
- The race test: two registrations at once, 50 runs. Only a one-after-the-other test exists.
- Shapes above one machine, the buffer (set to 0), the fragmented count, and an alternative on refusals and on `/check`.
- Spreadsheet import and `POST /events`, which answer "not built".
- The privacy tests in section 7.6. Only "a partner sees their own deals" is tested.

**Decisions made that you should check:**
- Each machine that joins is its own type with an id like `m3`. That id goes in `chip` on deals and allocations.
- Four columns were added to `machines`: `has_nvidia`, `models_available`, `agent_status`, `tokens_per_s`.
- A new open route, `GET /status`, feeds the "what is connected" line.
- Holds expire when a route is read, not on a one-minute timer.
- If `DESK_PASSCODE` is not set, the desk is open.
- Period and hold length are settings: 10 minutes and 5 minutes.

**To run it:** `pip install -r requirements.txt`, then `python -m uvicorn api.main:app --port 8000`, and `python -m pytest api/tests`. To add your laptop: `python tools/agent.py --server <address> --name "Sacha's laptop"`.
