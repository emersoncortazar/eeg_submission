# For Emerson

## Machine comparisons in the demo

EEG Demo stays focused on the board and joining. Open `/rent?task=train` with two or more idle, priced machines. Change the duration and check the estimates.
The first row is the recommendation. The other rates are comparisons only. If the suggested machine
becomes busy before booking, review the new offer. Question uses a machine with a current model test.
If no text task fits and training is available, the preview button switches tasks without starting a rental.

This change only needs the web build. Leave Render running so it keeps the machine rates and tests.

## December 12. Desk access and rejoining

The web build includes the updated agent. A Netlify rebuild is enough for these changes.
Once a machine is idle and free of holds, its owner can stop the previous agent and use the join instructions
with the same name. Wait for “Speed test done.” A fresh registration now schedules another test when idle.
The open Desk allows public edits. If the team wants restricted editing, coordinate the server configuration
separately because redeploying Render resets the demo data.

## December 12, evening. GPU sizing and traffic

The old first-token check made each request wait for every prompt in the batch. The new estimate
times one prompt and caps total throughput by compute, memory reads and the batches that fit.
For normal chat with Llama 3.3 70B at 8 bits, the estimate went from 22 to 5 H200s for 200 people
and from 43 to 10 for 400. Llama 3.1 8B at 16 bits for 20 people still needs one A100 in this estimate.

Both fleets now return `traffic` on a successful `POST /match`. For 200 people sending one request
every 30 seconds, `requests_per_hour` is 31,200. That already includes 30% spare capacity.
See section 8.1 of `docs/api.md` for the fields to display. B200 stays in the price list only
because it is sold in groups of eight.

Checked with offline API tests. No live H200 benchmark or deployed site check.

## December 12, night: a big-screen page at /screen (from Sacha, NS5)

- **New file `web/src/pages/Screen.tsx`**: full screen, no navigation. A QR code to the site's own address and the live machine count from `GET /status`, read every 5 seconds. If the server can't be reached it says so.
- **Small edits in your files:** one route line in `main.tsx` (outside `Layout`), a `screen` block in `words.ts`, and `.big-*` styles at the end of `styles.css`. Move or restyle anything you like.
- Checked in headless Chrome against a local server: the count showed 1 machine and there were no console errors.

## December 12, partner request parser

The Match page expects the Netlify function to return the 14 fields in `api/matcher/parse.py` directly. The browser sends only that object and the booking defaults to `/match` with the selected fleet. When the server returns `need_form`, the page keeps the valid fields and asks the partner to finish the five questions. Follow-up questions are prompts to edit the form. The separate Lightning reader accepts team size as peak users. The partner prompt asks for simultaneous users instead. Please confirm which rule to use before connecting the partner paste box.

The local Register dialog now sends the selected option's model_id with its machine id. Please review it before deployment.

Tin's Match update uses null for unknown Lightning stock. Please review the card guard and the calculated price tag.

**Read `docs/CATCH_UP.md` first** (five minutes). It says how the project changed today and what is true now. Your agent loads `CLAUDE.md` at the repo root by itself once you pull.

## December 12, evening: hardening (PR from `sacha/hardening`)

- **`api/main.py`:** two more exception handlers, so a request the server cannot read and an unknown address answer `{ error, code }` like everything else. Screens that read `detail` would now read `error`.
- **`serve.sh` / `serve.ps1`** at the repo root run everything from one address. Your `start.sh` is unchanged.
- A double click on Register returns the same deal with `duplicate: true`. Pressing a desk button twice is harmless.
- **Live site not checked from here:** this machine's network cannot reach vitals-eeg.netlify.app. I checked the web app's code and built bundle instead. Nothing invented showed up as data. Two small things you may want to look at: the join placeholder "For example: Maya's machine" is an invented name, and `DOWNLOAD_MB = 400` is a rough size (it says "about").

## December 12, later afternoon: update feed for E52, timer, pools (PR from `sacha/events`)

- **`GET /events?since=<id>`** (desk) returns `{ latest, events }`. For E52, poll it every few seconds and reload the Board and Match options when `latest` moves. Joined machines going quiet or coming back are written to the feed by a one-minute sweep. `POST /events` takes arrivals, contracts and machine down/up for spreadsheet machines.
- **`api/main.py`** now has a `lifespan` that starts the one-minute sweep (`EXPIRY_SWEEP_S`, 0 turns it off). Tests do not start it.
- **`/allocable?shape=`** and `/check` with `shape` count whole groups on one machine. `/capacity` cells now carry a real `fragmented` number.
- **Pools** are off unless `PARTNER_POOL_PERCENT` is set.
- **Two small fixes in your dispatcher area:** `free_machines()` in `dispatch.py` now skips machines with no agent (spreadsheet machines), which would otherwise be handed a train job no one runs; and an agent restart now frees the placement of an `answer` job as well as a `train` one.

## December 12, afternoon: spreadsheet import, template, price box (PR from `sacha/import`)

- **Import works** (C6, C29): Desk, Requests tab, "Load a spreadsheet". Template at `GET /template.xlsx` and `data/template.xlsx` (made by `tools/make_template.py` from `api/columns.py`).
- **Imported machines are 8-GPU machines at named sites**, so `/capacity` and `/plan` get one row per machine. 36,000 GPUs is 4,500 rows: `/capacity` took 1.5 s and `/plan` 1.0 s on this container. The Board may need to group rows by site if a big sheet is ever loaded. Nothing is loaded unless someone uploads a file.
- **Placements now join deals only when `kind = 'hold'`**, since commitments are placements too (`kind = 'commitment'`, counted as sold). I changed the joins in `jobs.py` and `plan/routes.py` from `!= 'task'` to `= 'hold'`.
- **Price per hour** box on the Machines tab (C44). The training button is hidden for imported machines, which have no agent.

## December 12, after the training task: Sacha's items 3 to 6 (PR from `sacha/desk-and-fixes`)

- **3. Training task reviewed.** Every query joining `placements` to deals skips `kind = 'task'`. One fix: a task that never reported back was failed only after twice `TRAIN_GRACE_S`, because the placement's end already includes the grace. It now fails once that end passes.
- **4. Agent restart.** Re-register fails the machine's open jobs ("machine restarted") and queues the serve again for deals still running, so "Try it" works again after a restart without pressing anything.
- **5. "Did not fit".** `POST /measurements` takes `ms_per_token: null` with `source_note: "did not fit"`. Kept out of counts. The agent still needs to send it (`tools/agent.py`, where a model fails to load in the self-test).
- **6. Desk.** New, in `web/src/components/desk/`: register a deal for a seller (C22), extend hold and mark signed buttons (C26), quick check (C30), edit what a partner may sell, and two conflicting deals side by side. The Machines tab was left alone, since you are adding training start and stop there.

## December 12, late afternoon: Sacha's server part is merged into this branch's structure (PR from `sacha/capacity-api`)

Nothing of yours was replaced. Your routes, shapes and tests stay; the additions sit inside them. All 26 of your tests still pass, plus 11 new ones.

**What the agent gets now** (matches `tools/agent.py` as written; checked by driving the real `Agent` class against a live server, with a stand-in for Ollama):
- Approving a deal that names a `model_id` and sits on an agent machine queues `{ "id", "kind": "serve", "model_id" }`.
- "Try it" queues `{ "id", "kind": "try", "model_id", "prompt" }` and waits for the one `stopped` reply.
- Decline, release, or the deal's time ending hands out `{ "id": <serve job id>, "kind": "stop" }` once.
- Every job is handed out once. A machine silent for 20 seconds fails its open jobs ("machine went offline").

**Things on your side that this needs:**
- **The match form should send `model_id` on `POST /deals`** (for a machine, one of the machine's `models_available`). Without it a deal is approved with no job, as before. `DealRequest` in `web/src/types.ts` has the optional field now.
- **"Server error when the agent registers":** a likely cause is a `vitals.db` made before `has_nvidia`, `models_available`, `agent_status` and `tokens_per_s` were added to `machines`. `CREATE TABLE IF NOT EXISTS` does not add columns to an existing table, so the insert fails. `db.init()` now adds missing columns on startup and keeps the rows. Not checked against your actual file: restart the server on this branch and try again, or look at the traceback in the server window.
- **Desk:** a Release button on approved and signed deals, and the model's state under each deal's status. Small edits to `Desk.tsx`, `api.ts`, `types.ts`, `words.ts`.

**Buffer:** your global `BUFFER_PERCENT` is now only used for machines that did not join through the agent (none yet). Agent machines always have 0.

**Still not built:** spreadsheet import, `POST /events`, shapes above one machine, the fragmented count.

## December 13: Send a job and About restyled (from Sacha's thread)

Sacha asked for `/desk`, `/jobs` and `/about` to match the EEG Demo and Lightning tabs. `Jobs.tsx` and `About.tsx` are yours,
so here is what changed, display only:
- Both pages now use the same frame as the other tabs: `hig page`, a title with a lead line, white cards, grouped tables
  (rows become cards on a phone through `useCellLabels`). Shared styles are in the new `web/src/pages/pages.css`.
- Send a job: "What to run" is a two-option picker instead of radio buttons; the counts above the list are small cards.
  Same requests, same fields.
- About: four cards that explain measured, published, calculated and entered, then the same table. New words under `W.about`.
- Desk: "Register a deal for a seller" picks a registered partner from a list (capped at what it may sell, through the new
  optional `partner_id` on `POST /deals`), or "Another seller" with a typed name. Length is in minutes, hours or days
  (weeks on a cloud period), turned into periods by `web/src/duration.ts`. Quick check uses the same length field.
- Later on December 13 Sacha asked for the team links (Desk, Send a job, Plan, About) to move into the top header, next to
  EEG Demo and Lightning, on every page except a partner's link and joining. The grey second row and the footer links
  are gone, and Sign out sits at the right of the header. The changes are in `Layout.tsx` and `styles.css`.
- Later still (Sacha): the header now has two views, **Client view** (EEG Demo, Lightning AI viewer) and **Sales desk view**
  (Desk, GPUs = /board, Send a job, Plan). Which one is lit comes from the page you are on; /about keeps the last one.
  "Add a machine or a GPU" (the paste line, now "Mac or Linux" for rented GPU servers, the browser join and "What it can
  see and do") moved from the EEG Demo page into a footer on every page, opened by /#add. The Board's machine cards show
  the whole name on two lines, so 15 machines called "Rented GPU 1..15" can be told apart.
- Sacha, still later on December 13: the **EEG Demo tab is gone**. The client view is now a single tab, **Get GPUs** (`/`, and
  `/lightning` shows the same page), written for Lightning AI's own clients: the recommendation chat ("What do you want to
  run?"), then the live GPU board with its bars and In use, On hold, Free and Offline labels, a "Reserve a GPU now" button
  that opens the existing `/rent` flow, and the price table. `Home.tsx` is deleted. The calculator, Recommend, Prices and
  the rent code are untouched; only the page around them and some words changed.
- Sacha: each Board tile (when 30 or fewer machines are shown) now carries the panel's key facts: state, hourly rate,
  GPU or processor use and memory use as small bars, and graphics chip · memory · system. Clicking a tile still opens the
  full panel. The tiles come from a new `MachineTile` in `MachinesNow.tsx`, which reads the same machine fields as `MachineCard`. Display only.
  It also fixes the Get GPUs page running wider than a phone screen (a grid item without `min-width: 0`).

## GPU cards show the two busiest bars (Sacha, Dec 13)
Each card on the board now shows the two busiest of GPU, GPU memory, processor and memory (`web/src/tileMeters.ts`,
`pickMeters`), in a fixed order, and keeps its bars until a hidden one is 5 points higher, so cards do not flicker.
An idle GPU machine still shows GPU first. Presentation only; tests in `web/tests/tile-meters.test.mjs`.

## Plan tab out of the header (Sacha, Dec 13)
Sacha asked to remove the "What will be free" (Plan) tab. It is gone from the sales desk header in `Layout.tsx`.
The `/plan` page and route are kept, so a saved link still works and still counts as the sales desk view.
