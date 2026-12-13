# For Sacha

## December 13. Desk preview links

Desk → Machines opens `/rent` for a question and `/rent?task=train` when no model tests are available.
Both links open a preview. The visitor must still choose to rent. No changes to access, rates or the server.

## December 12. Desk access and machine setup

The Machines tab shows saved rates alongside the model list from a read-only question quote.
The table labels older measurements as tests on file. On a locked Desk the browser checks a candidate
passcode against the existing protected events feed before remembering it for this tab.
No API, permissions, rates or database changes. Test with an open Desk and a locked Desk with public viewing.

## December 12, 5:45pm: your tasks are now in `docs/TASKS.md`

One file for all three of us: what is left, who does it, in what order, and the shapes we agreed so nobody waits. Your section is "Sacha:". **As of 6pm the work is split between you and Emerson only, and you have the capacity math** (using the published numbers in the matcher), which was Tin's. Start with the first pass under "The order". Older lists below are history.

## December 12, about 2:30pm: your pull requests 2 and 4 are merged, and jobs can now be sent to the data center

- **Merged, all 72 tests pass.** Three small conflicts, resolved: the late-task sweep in `jobs.py` (it now covers `answer` jobs too), the new columns in `db.py` (yours and the dispatcher's), and the type list in `web/src/api.ts`.
- **Restart your agent, please.** Your machine is running the old file, so every job sent to it is refused and retried on Emerson's. Stop it with Ctrl-C and run the one-line command again.
- **New: `api/agents/dispatch.py`.** `POST /jobs` sends a question or a training run; the dispatcher chooses the machine, queues, and retries elsewhere on a failure. It adds a job status `waiting` (no machine yet) and three columns on `jobs`: `target_ms`, `reason`, `tried`. `GET /agents/jobs/next` and the job status route now call `dispatch.place()`. Please look it over; it sits on your queue.
- **A fifth job kind, `answer`.** See the top of `docs/api.md`.

## December 12: choosing a machine now uses all its specs

`choose()` in `api/agents/dispatch.py` now also checks free memory, processor load, and whether the model runs on the graphics chip (those come first). `recommend()` beside it explains every machine, and `GET /recommend` serves it. **`POST /match` for our machines can reuse both**; partner allocation, the time window and the option cards are still the matcher's. Guests now join with one click and nothing to install.

## December 12: machines now report specs and live performance. Restart your agent.

- The Board has a card for each connected machine: specs, speed now against its own tested speed, and how busy it is. Fields are in `docs/api.md` under register, heartbeat and `GET /machines`.
- **Fixed in the agent:** it paused training every second to ask the server whether to stop, so a slow reply slowed the task (76 steps a second instead of 5,055 in one run). It now asks in the background. Training speeds recorded before this may be too low.

**Read `docs/CATCH_UP.md` first** (five minutes). It says how the project changed today and what is true now. Your agent loads `CLAUDE.md` at the repo root by itself once you pull.

## December 12, about 12:45pm: what to do next, in order

Your PR is merged and it works on a real model. Thank you. Your own must-have list is done, so by the team rule
the next thing is to help whoever is still blocked. Pull `scaffold/first-hour` first; it has moved since your PR.

**1. Help get the matcher working for our machines.** This is the biggest blocker on the whole project.
`POST /match` still answers "not built", so a partner sees no options and cannot register a deal from the screen.
Agree the split with Tin before starting. The suggestion: you take `fleet: "ours"`, Tin takes `fleet: "lightning_list"`.
Matching on our machines (plan section 6.13) is mostly your data:
- each connected machine is its own type; skip `via = 'browser'` machines, they cannot serve;
- it fits if the model's memory is within the machine's usable memory (`api/matcher/memory.py`; 70% of system memory on a machine);
- its speed comes only from its own rows in `measurements`; a machine with none for that model is "not yet tested" and never recommended;
- among machines that fit, are fast enough and are free for the window (`offer()` in your routes), pick the **slowest**, so stronger ones stay free;
- options: Recommended, Faster, and a greyed one for a better machine that is busy, with when it frees up.
The response shape the Match screen expects is in `docs/updates/for-tin.md`. Each `gpus` entry needs `chip_id` (like `m3`).
Please also return the model, so the screen can send `model_id` with the deal and approval starts it.

**2. Move the server off Emerson's machine.** It runs there behind a tunnel. If that machine sleeps or drops off the Wi-Fi,
every machine leaves the board and the site stops working. `render.yaml` is in the repo but untried.
What it needs: a host that runs Python, `DESK_PASSCODE`, `JOIN_CODE` and `ALLOWED_ORIGINS` (must include
`https://vitals-eeg.netlify.app`) set there, and the site redeployed with the new address (`docs/hosting.md`).
The database file is wiped on each deploy on free hosts, so do not redeploy during the demo.
Tell Emerson before switching, because every agent has to be restarted with the new address.

**For the matcher: a browser machine can now serve.** Skip a `via = 'browser'` machine only when it has no model. `can_serve(m)` in `api/capacity/routes.py` is the rule. Its model is `qwen2.5:0.5b` (4-bit, in the tab), and its measurements arrive like any other machine's.

**Restart your agent to get the training task.** Your machine is running the older agent, which refuses a `train` job. Stop it with Ctrl-C and run the one-line command again (it fetches the current file).

**3. Review what was added to your job queue.** A built-in training task was added in `api/agents/jobs.py`,
`api/agents/routes.py` and `api/capacity/routes.py`, with tests in `api/tests/test_training.py`:
- `POST /machines/{id}/train` `{ "seconds": 30 }` and `POST /machines/{id}/stop` (desk);
- a job of kind `train` with only `seconds`; it has no deal; it takes the machine with a placement of kind `task`;
- `stop` now also stops a `train` job; `/capacity` cells carry a new `task` count;
- `placed()` no longer counts something that has already ended, so a machine shows free the moment its task or deal is over;
- every query that joins `placements` to `deals` now skips `kind = 'task'`. Check none was missed.

**4. Fix a stale job after an agent restarts.** If an agent restarts while its serve job is `running`, the server still shows
it running but nothing is loaded, and "Try it" fails. On re-register, mark that machine's open jobs `failed`
("machine restarted") or queue the serve again.

**5. Let a machine report "did not fit".** The speed test has nowhere to say a model failed to load.
Allow `ms_per_token: null` on `POST /measurements` with `source_note: "did not fit"`, and keep it out of speed lookups.

**6. Own the Desk screen.** It is a first version. Still missing from your list: editing what a partner may sell
(the route exists, the screen has no edit), registering a deal as a seller (C22), extend hold and sign buttons (C26),
the quick deal check form (C30), and showing two conflicting deals side by side.

**7. If time:** spreadsheet import, `POST /events`, shapes above one machine, the fragmented count,
and the two pitch pieces on your list (C36, C37).

**Keep your machine awake and plugged in.** It is one of the two machines that can run jobs.

## December 12, about 12:10pm: your PR is merged, plus two changes on top

- **Merged.** Checked on a real model on Emerson's machine: approve loaded it, "Try it" answered at 73.4 tokens a second, release unloaded it.
- **Your tests needed the join code.** `test_jobs.py` registered machines without it, so the branch went red after the merge. Fixed: `join()` there now sends `join_code`.
- **New: a machine can join from a browser** (`via: "browser"` on register). It is on the board but `free()` returns 0 for it, so it is never offered or held, and the plan skips it. `migrate()` got the new `via` column. See the top of `docs/api.md`.
- **New: the server serves the built web app** when `web/dist` exists, so one public address carries everything.
- **Still open from your PR:** the match form does not send `model_id` yet. That is waiting on Tin's matcher.
- **One thing to look at:** if an agent restarts while its job is `running`, the server still shows the job running but nothing is loaded, and "Try it" fails. Stopping the job on re-register would fix it.

## December 12, about 11:40am: machines now need a join code

`POST /agents/register` takes `join_code` and refuses a wrong one with `403 bad_join_code` (setting `JOIN_CODE`). The agent takes `--code`. The server is now reachable from any network; the address and code are in the team chat, not in the repo.

## December 12, about 11:20am: reply to your two points

1. **No buffer on machines: agreed.** The branch has one global setting, `BUFFER_PERCENT`, defaulting to 0. Your rule (zero for machines, on for an imported fleet) is better. Replace mine with it.
2. **Your additions to the request formats: not checked yet.** Your `api.md` is not on GitHub; only `scaffold/first-hour` is. Please push your branch. The agent is already written and tested against these shapes, so they need to match or one side changes:
   - Stop: `{ "job": { "id": 7, "kind": "stop" } }`, where `id` is the serve job being stopped. The agent answers `status: "stopped"` on that job.
   - Serve: `model_id` on the job, one of the names in the agent's fixed list, for example `llama3.2:1b`.
   - Try: `{ "id": 8, "kind": "try", "prompt": "..." }`. One reply with `status: "stopped"`, `reply` and `tokens_per_s`.
   - Per-machine counts: the agent does not use them. The Board reads `machine_id`, `up`, `running` and `periods` on each `/capacity` row.
3. **Did you start from `scaffold/first-hour`?** It already has first versions of your routes (see below). If you built from the handoff alone, there are now two servers. Push yours or pull this one before either of us writes more.

## December 12: put your machine on the board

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

**To run it:** `pip install -r requirements.txt`, then `python -m uvicorn api.main:app --port 8000`, and `python -m pytest api/tests`. To add your machine: `python tools/agent.py --server <address> --name "Sacha's machine"`.

## December 12: renting a computer sits on your placements

`api/agents/rent.py` holds a machine with a placement of kind `rental`, counted as sold in `placed()`. Jobs carry `rental_id`, and `dispatch.retry()` leaves those alone because the rental moves itself. Please look it over.

Tin's catalog change refreshes older built-in chips at startup and preserves Desk entries.
