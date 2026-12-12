# Where everything stands

Updated December 12, 2026. The matcher changes below are local until deployed.
Core is due at 6:00pm. Real machines are due at 9:00pm.

## Addresses

| What | Where |
|---|---|
| The site | https://vitals-eeg.netlify.app |
| Team screens | `/desk`, `/board`, `/plan` on the site. The passcode is in the team chat. |
| Join page | `/join` on the site. The join code is in the team chat. |
| The server | Emerson's laptop behind a public tunnel. Address in the team chat. **If that laptop sleeps, everything stops.** |
| Repo and branch | `emersoncortazar/eeg_submission`, branch `scaffold/first-hour`. There is no `main` yet. |

## What works today

- A laptop joins in a few seconds from a browser, or fully with one line. Three team laptops have joined.
- A full machine tests its own speed and reports it.
- A partner is added on the desk and gets a link. A deal is registered, held, approved, declined or released.
- Approving a deal that names a model loads that model on the laptop. "Try it" returns a real answer. Release unloads it.
- The Board shows every machine, period by period. The Plan shows what is expected to be free.
- From the join page, one click downloads a small model into the browser so the laptop can run real jobs with nothing installed. Checked in one browser on Emerson's laptop: download, speed test, a deal approved, "Try it" answered, release.
- The Desk can load an operator's own spreadsheet (inventory, commitments, arrivals, deals, partners), all or nothing, with each bad row named. Checked with test files only; no real sheet has been loaded.
- **Send a job** (`/jobs`): questions and training runs are sent to the data center, which places each on the right free machine, queues when all are busy, and retries on another machine when one cannot run it. Checked for real: three questions sent, all answered.
- One command runs everything from one address: `./serve.sh` (or `serve.ps1` on Windows) installs what is missing, builds the web app, makes `.env` with a new passcode and join code on first run, and starts the server. `start.sh` is still the development runner.
- `POST /events` records arrivals, contracts starting and ending, and machines going down or coming back; `GET /events` is the feed. Holds expire on a one-minute timer as well as on read. Checked by tests only; no screen shows the feed yet.
- The Desk starts and stops a built-in training task on any connected machine, a full one or a browser tab. The Board shows it as Training and free again the moment it ends.

- The Board shows what each connected machine is (graphics chip, processor, memory, cores) and how it is doing now: its speed, its progress, and how busy it is. Needs the current agent; an older one shows its name and chip only.

- Joining from a browser is one click: name, "Agree and join", and the laptop joins, gets the model and tests its speed. Nothing is installed.

- Send a job shows every connected machine, its specs, and why it is or is not recommended. A browser laptop trains on its graphics chip.

- If a laptop leaves in the middle of a sent job, the job moves to another laptop. The browser asks before a joined tab is closed.

- A laptop can also join by pasting one short line, which asks for a name and then runs in its own window with the browser closed (no Ollama, no account; run on one Windows laptop, not yet on a real Mac). See `docs/machines.md`.

- **Rent a computer** (`/rent`): say what to run, and the best free laptop is picked, rented for up to 10 minutes, and runs it. Off for visitors unless `OPEN_RENT=1`.

- **Two tabs.** EEG Demo (`/`): rent a computer, the laptops right now, add yours. Lightning AI viewer (`/lightning`): GPU prices and specs, and the operator's fleet, empty until a spreadsheet is loaded. Tin's recommendation is at its top (`web/src/components/Recommend.tsx`): what the customer needs goes in; the GPUs, monthly cost and reason come out. The Desk, Plan and Send a job are under "Team sign-in".
- **Fleet** (`/board`): share of GPUs in use, a table by GPU type, and a map with one square for each machine, filled by how much of it is in use. Select one for its detail. Checked with five laptops and with 4,500 test servers. Laptops gone for ten minutes are left out of the counts.

- The Lightning tab's specs and Azure prices are read from public sources with their links. The desk presses "Check prices now". Lightning's own prices are still typed in.

## What does not work yet

| Missing | Who | Blocks |
|---|---|---|
| Verify pasted requests with a live provider | Tin and Emerson | Both fleets accept validated extractions. Local tests use sample JSON. The partner page returns to the five questions when information is missing. |
| Confirm the Match registration on the live site | Tin and Emerson | Local registration sends the selected model. The API tests use test agents. |
| "Try it" button on My deals | Emerson | Showing a real answer in the demo |
| Connect the partner paste box | Emerson | The public Lightning page has its own four-field reader. The partner form needs 14 fields. |
| A hosted server | Sacha (see his list) | Not depending on one laptop |
| Deploy on push to Netlify | Emerson | The site updating by itself |
| Board layout on a narrow screen | Emerson | Phones |

## Who is doing what next

- **Tin:** the matcher. See `docs/updates/for-tin.md`. Tin's laptop is on the board from a browser only; it needs Ollama and the one-line command to run jobs.
- **Sacha:** `docs/updates/for-sacha.md`, the list at the top.
- **Emerson:** "Try it" and the model on a deal, then Monica's recording at 3:00pm.

## Where to read more

Start with `docs/CATCH_UP.md`: how the project changed and what is true now.


| File | What it is |
|---|---|
| `docs/api.md` | Every request. The top lists each difference from the plan. |
| `docs/machines.md` | How to put a laptop on the board. |
| `docs/hosting.md` | Where things run and how to redeploy the site. |
| `docs/honest.md` | Where every number comes from, and what is not built. |
| `docs/measurements.md` | How speeds are measured, and the first real results. |
| `docs/demo.md`, `docs/demo-script.md` | How the demo runs with nothing invented, and the three-minute script. |
| `docs/updates/` | One note per teammate, newest at the top. |
