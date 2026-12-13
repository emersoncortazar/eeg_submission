# Everything left to do, and who does it

Written Saturday, December 12, 2026, 5:45pm; split between Sacha and Emerson at 6pm. This replaces the task lists in
`docs/updates/` for work from now on. The reasons behind the recommender tasks are in `docs/recommender-plan.md`;
read that once, then work from this file.

## Where we are

- The site is live at https://vitals-eeg.netlify.app and the server is on Render. Nothing depends on a machine.
- The recommendation is a chat. Claude fills four fields; the server works out the GPUs and the price.
- **The estimate is still wrong.** Tin's fix this evening took Llama 3.3 70B for 200 people from 22 H200 to 5.
  NVIDIA's published test says 2. The remaining gap is that we still calculate from spec sheets where a
  published measurement exists, and we still assume a message every 30 seconds.
- **It answers one kind of question.** Serving a chat model. It does not ask how long they will run it, what other
  cloud they use, where the GPUs must be, or handle any other kind of work.
- Monica has seen it. No answer yet.

## What "done" means for the deadline

1. **A number a GPU seller would believe.** The big answers rest on published measurements, and the card says which.
2. **A recommendation, not only a count.** It says how the traffic was worked out, whether to buy on demand or
   reserve, and what it could not size.
3. **A demo that cannot fall over.** Hosted, rehearsed, three machines joined, a recorded video as the fallback.

## How the work is split

Two people: **Sacha and Emerson.** Tin's matcher work is shared out between them below. If Tin has time, he takes
tasks from Sacha's list, starting with S3, and says so in the team chat first.

| Person | Owns | In one line |
|---|---|---|
| **Sacha** | The evidence and the capacity math | Type in the published numbers with their sources, then make the matcher use them. Keep the Claude route and the price table safe on the hosted server. |
| **Emerson** | The traffic math, the screen and the story | How people become requests and how long they run it. The chat's questions, the answer card, deploys, Monica, the video and the submission. |

The line between them: **Sacha answers "what can one GPU setup carry?" Emerson answers "how much is being asked
of it, and how should they buy it?"** Those meet at one function call, so the two can work at the same time.
Sacha's files: `data/benchmarks.json`, `api/matcher/throughput.py`, `speed.py`, `lightning.py`, `reader.py`,
`api/market/`. Emerson's files: `api/matcher/traffic.py`, `workload.py`, a new `api/matcher/terms.py`, `web/`, `docs/`.

## Rules while we work

- One branch for each task, named `<you>/<task id>`, for example `sacha/S3`. Open a pull request. **Emerson merges.**
- **Only Emerson deploys.** A deploy on Render wipes the database. Do not press Deploy and do not ask an agent to.
- Before a pull request: `OPEN_VIEW= OPEN_RENT= STRING_API_KEY="" LLM_API_KEY="" python -m pytest api/tests`
  and, for web changes, `cd web && npx tsc -b`.
- Nothing invented. A number is measured, published with a link, or calculated and says so. If you cannot find a
  number, leave it out and say so. Read every published number on its own page; never copy one from our docs.
- When a task is done, change its Status in this file in the same pull request.
- Stuck for more than 20 minutes: say so in the team chat and take the next task.

## Shapes we agree on now, so all three can work at once

**`data/benchmarks.json`** (Sacha writes and reads). One row for each line of a published table:

```
{ "model_id": "llama-3.3-70b", "gpu": "H200", "gpu_count": 2, "bits": 8,
  "input_tokens": 1000, "output_tokens": 1000, "at_once": 100,
  "first_token_ms": 332.18, "ms_per_token": 30.22, "tokens_per_s": 3273.32,
  "kind": "load_test",            // or "upper_limit" for a no-speed-limit maximum
  "source": "NVIDIA NIM 1.8.0", "source_url": "https://...", "date_read": "2026-12-12" }
```

**`POST /match`, added to the form** (Emerson, both ends). All optional; today's four fields still work alone:

```
"daily_users": 2000,              // people who use it in a day
"requests_per_user_per_day": 10,  // empty means the default, with its source
"hours_per_day": 8, "months": 12, // how long it runs
"work": "serve"                   // serve | batch | finetune | other
```

**`POST /match`, added to the answer** (`traffic` and `terms` from Emerson, `evidence` and `range` from Sacha; Emerson shows all four):

```
"traffic": { "people", "seconds_between_requests", "spare_percent", "requests_per_hour", "from": "at_once" | "daily" }
on each option:
"evidence": { "kind": "published" | "scaled" | "calculated" | "measured",   // not "rests_on": that name is already a sentence on each option
              "note": "NVIDIA's test of Llama 3.3 70B on 2 H200", "source_url": "https://..." }
"range": { "low": 2, "high": 4 }                 // GPUs; only when the answer is scaled or calculated
"terms": { "busy_percent": 24, "buy": "on_demand" | "reserved" | "interruptible", "why": "one sentence" }
```

If a field is not built yet, leave it out. The screen shows what it gets.

---

## Sacha: the evidence and the capacity math

| ID | Task | Done when | Size | Needs | Status |
|---|---|---|---|---|---|
| **S1** | **Do first.** `data/benchmarks.json` from NVIDIA's NIM tables, version 1.8.0: every row for Llama 3.1 8B (1 H100, 1 H200, 1 L40S) and Llama 3.3 70B (2 H100, 2 H200, 4 H100, 8 A100), all request sizes, 8-bit and 16-bit. Page: https://docs.nvidia.com/nim/benchmarking/llm/1.0.0/performance.html | A test loads the file; every row has a link and a date; spot check: 70B, 2 H200, 1,000/1,000, 100 at once is 332.18 ms, 30.22 ms, 3,273.32 | 60 min | nothing | to do |
| S2 | Put your machine on the new server: one line from the site. No code needed | It shows on the EEG Demo tab and answers a rented question | 5 min | nothing | to do |
| **S3** | **The main one.** In `api/matcher/throughput.py`, when a benchmark row matches the model, GPU and precision, a GPU setup's capacity is the most requests a second whose first-token and per-token times are within the customer's limits. Pick the nearest request size at or above the customer's. Tin's formula stays for when nothing matches | Llama 3.3 70B, 8-bit, 200 at once, Normal still gives 2 to 4 H200 (it gives 2 since E2 and E3), and now says it rests on the published test. Llama 3.1 8B, 20 people gives one GPU | 90 min | S1 | to do |
| **S4** | Send `evidence` on every option, and `range` when the answer is not from a measurement (shapes above) | In `docs/api.md` section 8.1, with a test | 30 min | S3 | to do |
| **S5** | A model with no benchmark: scale the nearest measured model by size, `(measured size / this size) ^ 0.9`, and give the range from 0.86 to 0.96. Memory is still checked by the formula. The rule and its limits are in `docs/recommender-plan.md` | Mistral 7B, Qwen 14B, Qwen 32B and Qwen 72B answers have `evidence.kind: "scaled"` and a `range` | 60 min | S3 | to do |
| **S6** | Protect `POST /read`. Today anyone can spend the Claude credit. Add a limit for each visitor's address (10 a minute) and a total for the day (a setting, default 2,000), with a plain refusal | Tests for both limits; the chat falls back to its fixed rules when refused | 40 min | nothing | to do |
| **S7** | Read the public prices when the server starts, in the background, so a deploy does not leave the price table empty until someone presses a button | After a restart `GET /prices` has rows within a minute, with no request | 30 min | nothing | to do |
| S8 | A table of standard answers in a test and in `docs/honest.md`: 8B, 14B, 32B and 70B, at 20, 200 and 2,000 people, saying what each rests on | The table is in the doc and the test pins it | 30 min | S3, S5 | to do |
| S9 | Two, four or eight GPUs working together for one model, so a 16-bit 70B model gets an answer instead of a refusal. The handoff calls this "shape" (section 6.4) | 70B at 16-bit answers; the option says how many work together | 60 min | S3 | to do |
| S10 | Upper limits: TensorRT-LLM's published maximum throughput rows (`kind: "upper_limit"`) for H100, H200 and B200. https://nvidia.github.io/TensorRT-LLM/0.19.0/performance/perf-overview.html | Rows in the same file, tagged, with the link | 30 min | S1 | to do |
| S11 | Your design pull request (#27): bring it up to date with the chat, which replaced the form in `Recommend.tsx`. Looks only | Emerson can review it in 10 minutes; no behaviour changes | 45 min | nothing | to do |
| S12 | If time: run your breaking and load tests against the hosted server and put the timings in `docs/judges.md` | The timings table says "on Render" and the date | 30 min | a deploy | to do |
| S13 | If time: a third model size to test the scaling rule, from IBM's LLM-Pilot data: https://github.com/IBM/LLM-performance-prediction | One paragraph in `docs/honest.md` with how far the rule is off | 60 min | S5 | to do |

## Emerson: the traffic math, the screen and the story

| ID | Task | Done when | Size | Needs | Status |
|---|---|---|---|---|---|
| **E1** | Send Monica the four questions in `docs/recommender-plan.md` (reserved prices, sites, running inside a customer's cloud, who sizes today) | Sent; her answers pasted into `docs/updates/for-emerson.md` | 10 min | nothing | to do |
| **E2** | One request for each person every (reply time + 93 seconds), not every 30. Source: the ShareChat study, https://arxiv.org/abs/2512.17843 . One setting, in `traffic.py` | `traffic.seconds_between_requests` changes; `docs/honest.md` names the study; tests updated | 30 min | nothing | done: 100 seconds |
| **E3** | Room to spare: run at 85% of capacity (Vidur) in place of adding 30% to the traffic | One setting; one line in "Show the math"; `traffic.spare_percent` is true | 30 min | nothing | done: 85% |
| **E4** | The answer card shows, without opening anything: "Sized for about N requests an hour", what the speed rests on with its link, and the range when there is one | Visible on the live site for a published answer and a scaled one | 45 min | shapes above | done; shows "calculated" until S4 sends `evidence` |
| **E5** | "Team sign-in" no longer signs anyone in. Rename it, and check every screen behind it still makes sense with no passcode | No screen mentions a passcode or a code | 30 min | nothing | to do |
| **E6** | Deploys. After each batch of merges: Render "Deploy latest commit", wait, open the site, send one chat message, check the price table and the machines came back | A short checklist at the top of `docs/hosting.md`, followed each time | 15 min each | merges | ongoing |
| E7 | People in a day as well as people at the same moment. Requests a second at the busy hour = daily users x requests each / working seconds x 1.7 (the busy-hour factor for chat in Azure's 2024 trace, https://arxiv.org/abs/2408.00741). The chat asks whichever the person knows | Both ways in give the same GPUs for the same traffic; `traffic.from` says which | 75 min | E2 | to do |
| E8 | How long it runs. New `api/matcher/terms.py` and `data/terms.json` (each line with a link: Lightning's "up to 80% off" for interruptible; reserving pays above about 55% to 75% busy on a one-year term). From hours a day and months: under about 55% busy say on demand, above 75% say reserve, restartable batch work says interruptible. No reserved price unless Monica gives one. The chat asks; the card says which and why | `terms` on the answer; shown on the live site | 90 min | nothing | to do |
| E9 | The chat's first question becomes the kind of work: serving, a batch job, fine-tuning, something else. For a kind we cannot size, it says so and lists what the seller should ask the customer | No dead end; nothing invented | 45 min | nothing | to do |
| E10 | The chat notes the customer's other cloud and where the GPUs must be, and prints them on the card as "to confirm with Lightning". No math on them | The two notes appear on the card | 30 min | nothing | to do |
| E11 | Keep the free Render server awake: a GitHub Action every 10 minutes that opens `/health` | The server answers in under 2 seconds after 30 idle minutes | 20 min | nothing | to do |
| **E12** | The demo script for what exists now: the chat, the evidence line, a job on a real machine, the hosted server. Three minutes | `docs/demo-script.md` rewritten; read aloud once against the live site | 45 min | E4 | to do |
| **E13** | Rehearse on the hosted setup with the machines joined. Then freeze: no merges after it | One clean run, timed | 30 min | S2, S3 | to do |
| **E14** | Record the video and submit | Submitted | 60 min | E13 | to do |
| E15 | Keep `docs/STATUS.md`, `docs/honest.md`, `docs/CATCH_UP.md` and `README.md` true. They still describe the form, the passcode and the machine server in places | A teammate's agent reading them would not undo today's work | 30 min | nothing | to do |
| E16 | Review Sacha's design pull request (#27) once S11 is done | Merged or sent back with reasons | 20 min | S11 | to do |

---

## The order

**Tonight, first pass (start now).** Nothing here waits on anyone.
- Sacha: S1, S2, then S6.
- Emerson: E1, E2, E3, E4.

**Tonight, second pass.**
- Sacha: S3 (the main one), S4, S5.
- Emerson: merge and deploy (E6), E5, E9, E15.

**Sunday morning.**
- Sacha: S7, S8, S9, S10, S11.
- Emerson: E7, E8, E10, E11, E12.

**Three hours before the deadline: stop building.** E13 rehearsal, E14 video and submission. Anything not merged
by then waits.

**If we run short, these seven are the whole point:** S1, S3, S4, E2, E4, E13, E14. They turn the 5 into a 2 with a
link under it, cut the traffic to what is measured, and get it submitted.

**Dropped from the two-person list:** batch jobs and fine-tuning as full kinds of work with their own math, and
B200 in machines of 8. The chat still names those kinds and says what we cannot size (E9).

## What waits until after

- Training from scratch, image and speech models, other computing.
- Real reserved prices, sites and regions: needs Monica.
- Moving data from another cloud, as a cost on the card.
- Vidur, Microsoft's simulator, to fill the table for GPUs with no published test.
- A load test of our own on a rented H200.

## To give to your AI agent

```
Read CLAUDE.md, docs/CATCH_UP.md, docs/recommender-plan.md and docs/TASKS.md in this repo.
I am <Sacha | Emerson>. Do my next task marked "to do" in docs/TASKS.md, in the order the section
"The order" gives, on a branch named <me>/<task id> cut from scaffold/first-hour.
Follow "Rules while we work" and the shapes in "Shapes we agree on now" exactly.
Any published number: open its page and read it there. Do not copy numbers from our docs. Do not fill a gap
with an estimate; leave it out and say so.
Run the test command from the rules. Change the task's Status in docs/TASKS.md. Open a pull request and stop.
Report what you ran, what you did not, and anything in another person's files that you had to touch.
Do not deploy. Do not push to scaffold/first-hour.
```
