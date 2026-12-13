# Catch up: how the project has changed

Written Saturday, December 12, 2026, about 1:45pm New York time. Read this once, top to bottom, before you or your
agent write anything. It takes five minutes. If something here disagrees with an older plan or handoff file, this page
and the code in the repo win.

## The product in one paragraph

Vitals is a live board of real machines. A machine joins in a few seconds. A partner says what their customer needs,
is shown the right machine for it from what is free and theirs to sell, and registers a deal, which holds the machine.
The desk approves it, and the job then runs on that machine for real. The plan shows what will be free ahead.
This weekend the machines are machines in the room. At Lightning they would be Lightning's fleet, loaded through the
same routes. Monica's two asks are unchanged: share what is available across sellers and partners, and match a
customer to the GPU they need.

## What changed, in order

| When | What changed | Why |
|---|---|---|
| Friday night, plan v1 | A generated 36,000-GPU fleet, invented partners and deals, a "sample data" banner, a simulator | The first idea of a demo |
| Saturday morning, handoff v2 | **Nothing invented.** The database starts empty. The fleet is our own machines, each running an agent. Approving a deal runs a real job. Periods are ten minutes and holds are five, so a whole deal can be watched. The String track was dropped. | A fake thing working on a fake thing impresses nobody |
| Saturday late morning | The server got a **public address** and a **join code** | The venue Wi-Fi blocks machines from talking to each other, and real fleets do not connect that way anyway: each machine dials out to one fixed address |
| Saturday midday | **Join from a browser** in a few seconds, by link or QR code. A public home page at vitals-eeg.netlify.app. | So anyone at the hackathon can add a machine without installing anything |
| Saturday midday | Sacha's **job queue** was merged: approve loads a model, "Try it" answers, release unloads | The demo's "real jobs" step |
| Saturday early afternoon | A **training task** that any machine can run, started and stopped from the Desk | To show machines going busy and free |
| Saturday early afternoon | **One click runs a real model inside the browser tab**, with nothing installed | So a machine does real work without anyone typing a command |
| Saturday afternoon | **Send a job to the data center.** A dispatcher chooses the machine, queues when all are busy, and retries elsewhere when a machine cannot run it. Sacha's second and third pull requests were merged (agent restart, "did not fit", desk additions, spreadsheet import). | We could say which machine was right for a job but could not actually send it one |

## What is true now that was not in the plan

Check your assumptions against this list.

1. **There are two kinds of machine.** One runs the agent (`tools/agent.py`) and serves models through Ollama. The
   other is a browser tab on the join page, which serves one small model through WebLLM on the graphics chip.
   Both register, heartbeat, take jobs and report measurements through the same routes. A machine's `via` is
   `agent` or `browser`.
2. **A browser machine with no model can train but cannot be sold.** Once it has a model it is offered like any other.
   `can_serve(m)` in `api/capacity/routes.py` is the rule. Use it; do not test `via` yourself.
3. **Each machine is its own type.** Its chip id is `m<machine id>`, such as `m3`. That id goes in `chip` on deals
   and allocations and in `chip_id` on measurements.
4. **Jobs come in five kinds:** `serve`, `try`, `stop`, `train` and `answer`. `answer` and `train` can be sent to the dispatcher (`POST /jobs`), which picks the machine; until then the job is `waiting` with no machine. A `train` job has no deal; it takes the machine
   with a placement of kind `task`. Every query that joins `placements` to `deals` must skip `kind = 'task'`.
5. **A machine shows free the moment its task or deal ends,** even inside the current period.
6. **A machine never runs anything the server sends.** A job can only load, question or unload a model from a fixed
   list, or run the built-in training task for a number of seconds. This is the safety rule that lets strangers join.
   Do not add a job kind that carries code, a command or a download address.
7. **Registering needs the join code** (`JOIN_CODE`), and the desk needs the passcode (`DESK_PASSCODE`). Both are in
   the team chat and in the server's `.env`, never in the repo.
8. **The server serves the built web app** from its own address when `web/dist` exists. A GET that asks for
   `text/html` gets the app; anything else gets data. So `/plan` is both a page and a request.
9. **Stub responses are for development only.** They live in `web/src/stubs/`, are off by default, are not included in
   a build, and a build with them switched on fails.
10. **Speeds are not all comparable.** Agent machines measure `llama3.2:1b` at 8-bit in Ollama. Browser machines
    measure `qwen2.5:0.5b` at 4-bit in WebLLM. Training steps a second are plain Python on an agent and JavaScript
    in a browser, about sixty times apart on the same machine. Compare like with like. `docs/honest.md` has the detail.

## What works today

- Joining: by browser link or QR in seconds, or with one line for the full agent. Three team machines have joined.
- Speed tests: each serving machine measures itself and reports it.
- Partners and deals: add a partner, register a deal with a hold, approve, decline, release, conflicts, expiry.
- Real jobs: approving a deal that names a model loads it; "Try it" returns a real answer; release unloads it.
  Checked on an agent machine and on a browser tab.
- Training: start and stop from the Desk on any connected machine; the Board shows it.
- Sending a job: the "Send a job" screen sends questions or training runs to the data center. Each is placed on the right free machine, waits in line when all are busy, and shows its answer and measured speed. Checked with real questions on a real model.
- Board and Plan, from the real machines and the real deals.

## What does not work yet

| Missing | Owner | Effect |
|---|---|---|
| **The matcher, `POST /match`** | Tin, with Sacha's help on our machines | A partner sees no options, so no deal can be registered from the screen. This blocks the core path. |
| The match form sending the model with the deal | Emerson, after the matcher | Approve-to-run from the screen |
| "Try it" button on My deals | Emerson | The route works; the screen has no button |
| Reading pasted text with a language model | Team picks a provider, then Emerson | The paste box says to use the five questions |
| A hosted server | Sacha | The server is on Emerson's machine behind a tunnel. If it sleeps, everything stops. |
| Deploy on push | Emerson | The Netlify site is deployed by hand |

## Where to look

| You want | Read |
|---|---|
| Your next tasks | The shared checklist (link in the team chat) and your note in `docs/updates/` |
| Every request and each difference from the plan | `docs/api.md`, the list at the top |
| Addresses, what runs where, how to redeploy | `docs/STATUS.md`, `docs/hosting.md` |
| How to add a machine | `docs/machines.md` |
| Where every number comes from, and what is not built | `docs/honest.md` |
| Measurements so far | `docs/measurements.md` |
| The demo | `docs/demo.md`, `docs/demo-script.md` |

## Working together

- **Pull before you start, and again before you push.** The branch is `scaffold/first-hour`. There is no `main`.
- **Open a pull request** for anything that touches another person's area, and say so in the team chat.
- **Run the tests before you push:** `python -m pytest api/tests`. They must all pass. When you add a route, add a test.
- **If you change a request or a response, change `docs/api.md` in the same commit.**
- **Write a note** in `docs/updates/for-<name>.md` when your change affects someone else's work.
- **Never commit `.env`, a database file, a key, the join code or the passcode.**
- **Keep `docs/honest.md` current.** Judges will ask where a number came from.
