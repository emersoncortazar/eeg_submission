# Where everything stands

Written December 12, 2026, about 12:45pm New York time. Update the date when you change this.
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
- The server can start a built-in training task on a machine and free the machine when it ends. Nothing can run it yet (see below).

## What does not work yet

| Missing | Who | Blocks |
|---|---|---|
| **Working out the options** (`POST /match` answers "not built") | Tin | The whole partner path. No options, so no Register button, so no deal from the screen. |
| The match form sending which model to run | Emerson, after the matcher | Approve-to-run from the screen |
| "Try it" button on My deals | Emerson | Showing a real answer in the demo |
| The training task on the agent and in the browser, with start and stop on the Desk | Emerson, in progress | Showing machines go busy and free |
| Reading pasted text with a language model | Team decision on a provider, then Emerson | The paste box |
| A hosted server | Sacha (see his list) | Not depending on one laptop |
| Deploy on push to Netlify | Emerson | The site updating by itself |
| Board layout on a narrow screen | Emerson | Phones |

## Who is doing what next

- **Tin:** the matcher. See `docs/updates/for-tin.md`. Tin's laptop is on the board from a browser only; it needs Ollama and the one-line command to run jobs.
- **Sacha:** `docs/updates/for-sacha.md`, the list at the top.
- **Emerson:** training task end to end, then "Try it" and the model on a deal, then Monica's recording at 3:00pm.

## Where to read more

| File | What it is |
|---|---|
| `docs/api.md` | Every request. The top lists each difference from the plan. |
| `docs/machines.md` | How to put a laptop on the board. |
| `docs/hosting.md` | Where things run and how to redeploy the site. |
| `docs/honest.md` | Where every number comes from, and what is not built. |
| `docs/measurements.md` | How speeds are measured, and the first real results. |
| `docs/demo.md`, `docs/demo-script.md` | How the demo runs with nothing invented, and the three-minute script. |
| `docs/updates/` | One note per teammate, newest at the top. |
