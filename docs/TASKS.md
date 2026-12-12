# Everything left to do, and who does it

Written Saturday, December 12, 2026, 5:45pm. For Tin, Sacha and Emerson. This replaces the task lists in
`docs/updates/` for work from now on. The reasons behind the recommender tasks are in `docs/recommender-plan.md`;
read that once, then work from this file.

## Where we are

- The site is live at https://vitals-eeg.netlify.app and the server is on Render. Nothing depends on a laptop.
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
3. **A demo that cannot fall over.** Hosted, rehearsed, three laptops joined, a recorded video as the fallback.

## How the work is split

| Person | Owns | In one line |
|---|---|---|
| **Sacha** | The evidence and the server | Type in the published numbers with their sources. Keep the hosted server safe and awake. |
| **Tin** | The math | Use Sacha's numbers in the matcher. Turn people into requests properly. |
| **Emerson** | The screen and the story | The chat's questions, the answer card, deploys, Monica, the video and the submission. |

Sacha goes first on the recommender: Tin's main task needs Sacha's data file. Emerson builds the card against the
agreed shapes below, so nobody waits.

## Rules while we work

- One branch for each task, named `<you>/<task id>`, for example `tin/T1`. Open a pull request. **Emerson merges.**
- **Only Emerson deploys.** A deploy on Render wipes the database. Do not press Deploy and do not ask an agent to.
- Before a pull request: `OPEN_VIEW= OPEN_RENT= STRING_API_KEY="" LLM_API_KEY="" python -m pytest api/tests`
  and, for web changes, `cd web && npx tsc -b`.
- Nothing invented. A number is measured, published with a link, or calculated and says so. If you cannot find a
  number, leave it out and say so. Read every published number on its own page; never copy one from our docs.
- When a task is done, change its Status in this file in the same pull request.
- Stuck for more than 20 minutes: say so in the team chat and take the next task.

## Shapes we agree on now, so all three can work at once

**`data/benchmarks.json`** (Sacha writes, Tin reads). One row for each line of a published table:

```
{ "model_id": "llama-3.3-70b", "gpu": "H200", "gpu_count": 2, "bits": 8,
  "input_tokens": 1000, "output_tokens": 1000, "at_once": 100,
  "first_token_ms": 332.18, "ms_per_token": 30.22, "tokens_per_s": 3273.32,
  "kind": "load_test",            // or "upper_limit" for a no-speed-limit maximum
  "source": "NVIDIA NIM 1.8.0", "source_url": "https://...", "date_read": "2026-12-12" }
```

**`POST /match`, added to the form** (Emerson sends, Tin reads). All optional; today's four fields still work alone:

```
"daily_users": 2000,              // people who use it in a day
"requests_per_user_per_day": 10,  // empty means the default, with its source
"hours_per_day": 8, "months": 12, // how long it runs
"work": "serve"                   // serve | batch | finetune | other
```

**`POST /match`, added to the answer** (Tin sends, Emerson shows):

```
"traffic": { "people", "seconds_between_requests", "spare_percent", "requests_per_hour", "from": "at_once" | "daily" }
on each option:
"rests_on": { "kind": "published" | "scaled" | "calculated" | "measured",
              "note": "NVIDIA's test of Llama 3.3 70B on 2 H200", "source_url": "https://..." }
"range": { "low": 2, "high": 4 }                 // GPUs; only when the answer is scaled or calculated
"terms": { "busy_percent": 24, "buy": "on_demand" | "reserved" | "interruptible", "why": "one sentence" }
```

If a field is not built yet, leave it out. The screen shows what it gets.

---

## Sacha: the evidence and the server

| ID | Task | Done when | Size | Needs | Status |
|---|---|---|---|---|---|
| **S1** | **Do first.** `data/benchmarks.json` from NVIDIA's NIM tables, version 1.8.0: every row for Llama 3.1 8B (1 H100, 1 H200, 1 L40S) and Llama 3.3 70B (2 H100, 2 H200, 4 H100, 8 A100), all request sizes, 8-bit and 16-bit. Page: https://docs.nvidia.com/nim/benchmarking/llm/1.0.0/performance.html | A test loads the file; every row has a link and a date; spot check: 70B, 2 H200, 1,000/1,000, 100 at once is 332.18 ms, 30.22 ms, 3,273.32 | 60 min | nothing | to do |
| S2 | Put your laptop on the new server: one line from the site. No code needed | It shows on the EEG Demo tab and answers a rented question | 5 min | nothing | to do |
| **S3** | Protect `POST /read`. Today anyone can spend the Claude credit. Add a limit for each visitor's address (10 a minute) and a total for the day (a setting, default 2,000), with a plain refusal | Tests for both limits; the chat falls back to its fixed rules when refused | 40 min | nothing | to do |
| **S4** | Read the public prices when the server starts, in the background, so a deploy does not leave the price table empty until someone presses a button | After a restart `GET /prices` has rows within a minute, with no request | 30 min | nothing | to do |
| S5 | Keep the free Render server awake: a small scheduled job (a GitHub Action every 10 minutes is enough) that opens `/health` | The server answers in under 2 seconds after 30 idle minutes | 20 min | nothing | to do |
| S6 | Upper limits: add TensorRT-LLM's published maximum throughput rows (`kind: "upper_limit"`) for H100, H200 and B200. https://nvidia.github.io/TensorRT-LLM/0.19.0/performance/perf-overview.html | Rows in the same file, tagged, with the link | 30 min | S1 | to do |
| S7 | `data/terms.json`: what is published about buying. Lightning's "up to 80% off" for interruptible, with its link. The rule that reserving pays above about 55% to 75% busy on a one-year term, with its link. No reserved price unless Monica gives one | Each line has a link. Nothing typed in from memory | 30 min | nothing | to do |
| S8 | Run your breaking and load tests against the hosted server, not a laptop. Put the timings in `docs/judges.md` | The timings table says "on Render" and the date | 30 min | E5 deploy | to do |
| S9 | Your design pull request (#27): bring it up to date with the chat, which replaced the form in `Recommend.tsx`. Keep it to looks only | Emerson can review it in 10 minutes; no behaviour changes | 45 min | nothing | to do |
| S10 | If time: `data/finetune_memory.json` from Lenovo's sizing guide (memory for full, LoRA and QLoRA at 7B, 13B, 30B, 70B). https://lenovopress.lenovo.com/lp2130-lenovo-llm-sizing-guide | Rows with the link | 20 min | nothing | to do |
| S11 | If time: a third model size to test Tin's scaling rule. IBM's LLM-Pilot published load tests of many models: https://github.com/IBM/LLM-performance-prediction . Find one model between 8B and 70B on an H100 or A100 and write down how far the rule is off | One paragraph in `docs/honest.md` with the error | 60 min | T2 | to do |

## Tin: the math

Already done this evening: the continuous-batching estimate (22 down to 5), `traffic` on both fleets, Qwen 2.5 14B.

| ID | Task | Done when | Size | Needs | Status |
|---|---|---|---|---|---|
| **T1** | **The main one.** In `api/matcher/throughput.py`, when a benchmark row matches the model, GPU and precision, a GPU setup's capacity is the most requests a second whose first-token and per-token times are within the customer's limits. Pick the nearest request size at or above the customer's. Formula only when nothing matches | Llama 3.3 70B, 8-bit, 200 at once, Normal gives 2 to 4 H200. Llama 3.1 8B, 20 people gives one GPU. `rests_on.kind` is `published` | 90 min | S1 | to do |
| **T2** | A model with no benchmark: scale the nearest measured model by size, `(measured size / this size) ^ 0.9`, and give the range from 0.86 to 0.96. Memory is still checked by the formula. The rule and its limits are in `docs/recommender-plan.md` | Mistral 7B, Qwen 14B, Qwen 32B and Qwen 72B answers have `rests_on.kind: "scaled"` and a `range` | 60 min | T1 | to do |
| **T3** | One request for each person every (reply time + 93 seconds), not every 30. Source: the ShareChat study, https://arxiv.org/abs/2512.17843 . One setting | `traffic.seconds_between_requests` changes; `docs/honest.md` names the study | 20 min | nothing | to do |
| **T4** | Room to spare: run at 85% of measured capacity (Vidur) in place of adding 30% to the traffic | One setting; one line in "Show the math"; `traffic.spare_percent` is true | 20 min | nothing | to do |
| **T5** | Send `rests_on` on every option and `range` when the answer is not from a measurement | In `docs/api.md` section 8.1, with a test | 30 min | nothing | to do |
| T6 | Two, four or eight GPUs working together for one model, so a 16-bit 70B model gets an answer instead of a refusal. The handoff calls this "shape" (section 6.4) | 70B at 16-bit answers; the option says how many work together | 60 min | T1 | to do |
| T7 | Accept people in a day as well as people at the same moment. Requests a second at the busy hour = daily users x requests each / working seconds x 1.7 (the busy-hour factor for chat in Azure's 2024 trace, https://arxiv.org/abs/2408.00741). Default requests each: leave empty and ask, unless Monica gives one | Both ways in give the same GPUs for the same traffic; `traffic.from` says which | 45 min | T3 | to do |
| T8 | How long it runs. From `hours_per_day` and `months`: busy share = hours x days / all hours. Under about 55% say on demand; above 75% say reserve; restartable batch work says interruptible. Read the lines from Sacha's `data/terms.json`. No reserved price is shown unless one is published | `terms` on the answer, with the sentence and the link | 45 min | S7 | to do |
| T9 | A table of standard answers in a test and in `docs/honest.md`: 8B, 14B, 32B and 70B, at 20, 200 and 2,000 people, saying what each rests on | The table is in the doc and the test pins it | 30 min | T1, T2 | to do |
| T10 | If time: batch work (`work: "batch"`). GPU-hours = total tokens / tokens a second from the upper-limit rows. No speed limit applies | An answer in GPU-hours and dollars for "50 million documents by Friday" | 60 min | S6 | to do |
| T11 | If time: fine-tuning (`work: "finetune"`). Memory fit only, from Sacha's table. Say plainly that we do not estimate how long it takes | An answer that names the smallest GPU that fits, and what we cannot say | 45 min | S10 | to do |
| T12 | If time: B200 in machines of 8 (8, 16, ...) instead of leaving it out | Tell Emerson what the card should say | 30 min | nothing | to do |

## Emerson: the screen and the story

| ID | Task | Done when | Size | Needs | Status |
|---|---|---|---|---|---|
| **E1** | The answer card shows, without opening anything: "Sized for about N requests an hour", what the speed rests on with its link, and the range when there is one | Visible on the live site for a published answer and a scaled one | 45 min | shapes above | to do |
| **E2** | Send Monica the four questions in `docs/recommender-plan.md` (reserved prices, sites, running inside a customer's cloud, who sizes today) | Sent; her answers pasted into `docs/updates/for-emerson.md` | 10 min | nothing | to do |
| **E3** | "Team sign-in" no longer signs anyone in. Rename it, and check every screen behind it still makes sense with no passcode | No screen mentions a passcode or a code | 30 min | nothing | to do |
| **E4** | Deploys. After each batch of merges: Render "Deploy latest commit", wait, open the site, send one chat message, check the price table filled itself (S4) and the laptops came back | A short checklist at the top of `docs/hosting.md`, followed each time | 15 min each | merges | ongoing |
| E5 | The chat asks "how many people will use it in a day" when the person does not know how many at once, and sends `daily_users` | Either answer reaches a recommendation | 45 min | T7 | to do |
| E6 | The chat asks how many hours a day and for how many months, and the card says on demand, reserve or interruptible and why | Shown on the live site | 45 min | T8 | to do |
| E7 | The chat's first question becomes the kind of work: serving, a batch job, fine-tuning, something else. For a kind we cannot size, it says so and lists what the seller should ask the customer | No dead end; nothing invented | 45 min | nothing | to do |
| E8 | The chat notes the customer's other cloud and where the GPUs must be, and prints them on the card as "to confirm with Lightning". No math on them yet | The two notes appear on the card | 30 min | nothing | to do |
| **E9** | The demo script for what exists now: the chat, the evidence line, a job on a real laptop, the hosted server. Three minutes | `docs/demo-script.md` rewritten; read aloud once against the live site | 45 min | E1 | to do |
| **E10** | Rehearse on the hosted setup with all three laptops joined. Then freeze: no merges after it | One clean run, timed | 30 min | S2, T1 | to do |
| **E11** | Record the video and submit | Submitted | 60 min | E10 | to do |
| E12 | Keep `docs/STATUS.md`, `docs/honest.md`, `docs/CATCH_UP.md` and `README.md` true. They still describe the form, the passcode and the laptop server in places | A teammate's agent reading them would not undo today's work | 30 min | nothing | to do |
| E13 | Review Sacha's design pull request (#27) once S9 is done | Merged or sent back with reasons | 20 min | S9 | to do |

---

## The order

**Tonight, first pass (start now).** Nothing here waits on anyone.
- Sacha: S1, then S2, S3.
- Tin: T3, T4, T5.
- Emerson: E2, E1, E3.

**Tonight, second pass.**
- Sacha: S4, S5, S6, S7.
- Tin: T1 (as soon as S1 is merged), then T2, T9.
- Emerson: merge and deploy (E4), E7, E12.

**Sunday morning.**
- Tin: T6, T7, T8.
- Sacha: S8, S9, then S10, S11.
- Emerson: E5, E6, E8, E9.

**Three hours before the deadline: stop building.** E10 rehearsal, E11 video and submission. Anything not merged
by then waits.

**If we run short, these seven are the whole point:** S1, T1, T3, T5, E1, E10, E11. They turn the 22 into a 2 with
a link under it, and get it submitted.

## What waits until after

- Training from scratch, image and speech models, other computing.
- Real reserved prices, sites and regions: needs Monica.
- Moving data from another cloud, as a cost on the card.
- Vidur, Microsoft's simulator, to fill the table for GPUs with no published test.
- A load test of our own on a rented H200.

## To give to your AI agent

```
Read CLAUDE.md, docs/CATCH_UP.md, docs/recommender-plan.md and docs/TASKS.md in this repo.
I am <Tin | Sacha | Emerson>. Do my next task marked "to do" in docs/TASKS.md, in the order the section
"The order" gives, on a branch named <me>/<task id> cut from scaffold/first-hour.
Follow "Rules while we work" and the shapes in "Shapes we agree on now" exactly.
Any published number: open its page and read it there. Do not copy numbers from our docs. Do not fill a gap
with an estimate; leave it out and say so.
Run the test command from the rules. Change the task's Status in docs/TASKS.md. Open a pull request and stop.
Report what you ran, what you did not, and anything in another person's files that you had to touch.
Do not deploy. Do not push to scaffold/first-hour.
```
