# Where everything stands

Updated December 12, 2026. The matcher changes below are local until deployed.
Core is due at 6:00pm. Real machines are due at 9:00pm.

## Addresses

| What | Where |
|---|---|
| The site | https://vitals-eeg.netlify.app |
| Team screens | `/desk`, `/board`, `/plan` on the site. No passcode. |
| Join page | `/join` on the site. No join code. |
| The server | Render: https://vitals-api-o9uq.onrender.com. A deploy wipes its database; see `docs/hosting.md`. |
| Repo and branch | `emersoncortazar/eeg_submission`, branch `scaffold/first-hour`. There is no `main` yet. |

## What works today

- Lightning sizing uses our measured L4 and A100 80 GB tests and published NVIDIA NIM group tests where supported and flags estimates from larger requests or GPU specifications. The tests are offline. They do not establish live capacity.

- A machine joins in a few seconds from a browser, or fully with one line. Three team machines have joined.
- A full machine tests its own speed and reports it. The updated agent also schedules a test after a fresh registration on reconnect, once idle. Machines running the previous download need to restart with the updated agent.
- A partner is added on the desk and gets a link. A deal is registered, held, approved, declined or released.
- Approving a deal that names a model loads that model on the machine. "Try it" returns a real answer. Release unloads it.
- The Board shows every machine, period by period. The Plan shows what is expected to be free.
- From the join page, one click downloads a small model into the browser so the machine can run real jobs with nothing installed. Checked in one browser on Emerson's machine: download, speed test, a deal approved, "Try it" answered, release.
- The Desk can load an operator's own spreadsheet (inventory, commitments, arrivals, deals, partners), all or nothing, with each bad row named. Checked with test files only; no real sheet has been loaded.
- **Send a job** (`/jobs`): questions and training runs are sent to the data center, which places each on the right free machine, queues when all are busy, and retries on another machine when one cannot run it. Checked for real: three questions sent, all answered.
- One command runs everything from one address: `./serve.sh` (or `serve.ps1` on Windows) installs what is missing, builds the web app, makes `.env` with a new passcode and join code on first run, and starts the server. `start.sh` is still the development runner.
- `POST /events` records arrivals, contracts starting and ending, and machines going down or coming back; `GET /events` is the feed. Holds expire on a one-minute timer as well as on read. Checked by tests only; no screen shows the feed yet.
- The Desk starts and stops a built-in training task on any connected machine, a full one or a browser tab. The Board shows it as Training and free again the moment it ends.

- The Board shows what each connected machine is (graphics chip, processor, memory, cores) and how it is doing now: its speed, its progress, and how busy it is. Needs the current agent; an older one shows its name and chip only.

- Joining from a browser is one click: name, "Agree and join", and the machine joins, gets the model and tests its speed. Nothing is installed.

- Send a job shows every connected machine, its specs, and why it is or is not recommended. A browser machine trains on its graphics chip.

- If a machine leaves in the middle of a sent job, the job moves to another machine. The browser asks before a joined tab is closed.

- A machine can also join by pasting one short line, which asks for a name and then runs in its own window with the browser closed (no Ollama, no account; run on one Windows machine, not yet on a real Mac). See `docs/machines.md`.

- **Machine comparison** on `/rent` shows up to four eligible rates for the same duration. When no text offer fits, visitors can preview training if available. Previewing sends no prompt and starts no rental.

- **Machine quotes** on `/rent`. Set a rate at `/desk?tab=machines`. Preview training at `/rent?task=train` without starting a job. Text tasks need a current speed test. The cheapest eligible machine wins. An approved substitute must fit at the same or lower rate before the task starts. The receipt uses time held. No payments. Tested with isolated clients and browser fixtures. A live machine rehearsal is still needed.
- **Desk access and retesting**. Open Desk in the top bar. Only a locked Desk asks for a passcode. An open Desk allows visitors to edit rates. The Machines tab separates saved rates and current model tests from historical records. This change needs only a rebuilt site with its updated agent download. No Render redeploy or price changes are required to install it.
- **Deployment order for the demo**. Coordinate the API deploy first because Render's temporary database resets. Rebuild the web app against that API. Rejoin and retest machines, then set rates again. Keep `DESK_PASSCODE` configured to restrict rate edits and enable `OPEN_RENT=1` for public rentals. The new client requires the quote endpoint.

- **Screens.** EEG Demo (`/`) shows the board and joining instructions. Desk → Machines links to the rental preview. Lightning AI viewer (`/lightning`) covers GPU sizing, prices and the operator's fleet. The top bar links to team screens.
- **Fleet** (`/board`): share of GPUs in use, a table by GPU type, and a map with one square for each machine, filled by how much of it is in use. Select one for its detail. Checked with five machines and with 4,500 test servers. Machines gone for ten minutes are left out of the counts.

- The Lightning table displays the dated catalog with links to hardware sources and identifies Studio rates. A secondary source failure leaves the catalog usable. Refreshing external sources does not update the manually entered Lightning rates.

## What does not work yet

| Missing | Who | Blocks |
|---|---|---|
| Verify pasted requests with a live provider | Tin and Emerson | Both fleets accept validated extractions. Local tests use sample JSON. The partner page returns to the five questions when information is missing. |
| Confirm the Match registration on the live site | Tin and Emerson | Local registration sends the selected model. The API tests use test agents. |
| "Try it" button on My deals | Emerson | Showing a real answer in the demo |
| Connect the partner paste box | Emerson | The public Lightning page has its own four-field reader. The partner form needs 14 fields. |
| Deploy on push to Netlify | Emerson | The site updating by itself |
| Board layout on a narrow screen | Emerson | Phones |

## Who is doing what next

Everything left, with owners and order, is in `docs/TASKS.md`. The reasons behind the recommender tasks are in `docs/recommender-plan.md`.

## Where to read more

Start with `docs/CATCH_UP.md`: how the project changed and what is true now.


| File | What it is |
|---|---|
| `docs/api.md` | Every request. The top lists each difference from the plan. |
| `docs/machines.md` | How to put a machine on the board. |
| `docs/hosting.md` | Where things run and how to redeploy the site. |
| `docs/honest.md` | Where every number comes from, and what is not built. |
| `docs/measurements.md` | How speeds are measured, and the first real results. |
| `docs/demo.md`, `docs/demo-script.md` | How the demo runs with nothing invented, and the three-minute script. |
| `docs/updates/` | One note per teammate, newest at the top. |
