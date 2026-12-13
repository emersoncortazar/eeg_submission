# For Tin

## December 12, 5:45pm: your tasks are now in `docs/TASKS.md`

One file for all three of us: what is left, who does it, in what order, and the shapes we agreed so nobody waits. Your section is "Tin:". Start with the first pass under "The order". Older lists below are history.

## December 12, late evening: read `docs/recommender-plan.md` first. It replaces the targets in the note below

We went back to the research in the handoff and to NVIDIA's published load tests. Two things change:

- **The right answer for Llama 3.3 70B, 200 people, Normal is 2 to 4 H200, not the "4 to 8" the note below asks for.**
  NVIDIA measured 2 H200 serving 100 requests at once at 30 ms a token. My 5-to-7 estimate came from the spec sheet,
  like the matcher's, and was also too high. Emerson's agent got that wrong; the plan corrects it.
- **Do not only repair the formula. Use published measurements where they exist** and keep the formula for the gaps.
  The task list is the table "Before the deadline" in `docs/recommender-plan.md`, tasks 1 to 7. Tasks 1, 2 and 4
  fix the number; do those first.

The formula flaw described below is real and is in the handoff itself (section 6.5), so it was built as written.
Task 6 in the plan is that repair. Everything else below still stands: rejoin your machine, do not deploy, open a
pull request, and the same test command.

**For your AI agent, in place of the block at the bottom of the older note:**

```
Read CLAUDE.md, docs/CATCH_UP.md, docs/recommender-plan.md and the top two sections of docs/updates/for-tin.md.
On a new branch tin/benchmarks cut from scaffold/first-hour, do tasks 1, 2 and 4 from the "Before the deadline"
table in docs/recommender-plan.md, in that order, then 2b (scale by model size for models with no benchmark), then 3, 5, 6 and 7 if time allows.

Task 1: open https://docs.nvidia.com/nim/benchmarking/llm/1.0.0/performance.html and read the tables for NIM
version 1.8.0 yourself. Type each number from the page into data/benchmarks.json with the model, GPU type and
count, precision, input and output tokens, requests at once, first-token ms, per-token ms, tokens a second, the
link and today's date. Do not copy numbers from docs/recommender-plan.md and do not fill a gap with an estimate.
Task 2: in api/matcher/throughput.py, when a benchmark matches the model, GPU and precision, capacity is the
highest requests a second whose first-token and per-token times are within the customer's limits, times 0.85.
Otherwise fall back to the formula and mark the answer as calculated.
Task 4: one request for each person every (reply time + 93 seconds), with the ShareChat study as the source in
docs/honest.md.

Run: OPEN_VIEW= OPEN_RENT= STRING_API_KEY="" LLM_API_KEY="" python -m pytest api/tests
Report the GPU count before and after for: Llama 3.3 70B, 8-bit, 200 people, chat, Normal; Llama 3.1 8B, 20 people;
Mistral 7B, 20 people. Say which answers rest on a benchmark and which on the formula. Say plainly what you did not run.

Do not: deploy anything, push to scaffold/first-hour directly, edit web/, api/matcher/reader.py, render.yaml or
api/agents/, or change a price. Open a pull request and stop.
```

## December 12, evening: the GPU counts are too high. Four tasks, in order

Emerson showed the Lightning tab to Monica and is waiting to hear back. The number most likely to be questioned is the
GPU count: **Llama 3.3 70B, 200 people at the same moment, Normal speed gives 22 x H200, $71,280 a month.** A rough
estimate from the same published specs is 5 to 7. Task 2 is the one that matters; do it first if time is short.

**What changed today that touches your work** (all on `scaffold/first-hour`, pull first):

- The form at the top of the Lightning tab is now a chat (`web/src/components/Recommend.tsx`, `web/src/ask.ts`). It
  fills the same four fields and calls `POST /match` exactly as before. `POST /read` (`api/matcher/reader.py`) has
  Claude fill the fields from a typed message. Neither changes your math.
- **The server is on Render now:** https://vitals-api-o9uq.onrender.com. Emerson's machine no longer runs it.
  **Do not deploy it and do not ask anyone to: a deploy wipes the database.** Emerson deploys by hand.
- One line was added to `api/matcher/lightning.py`: a GPU with `"sold_in": 8` in `data/chips.json` is priced in the
  table but left out of sizing. That is the B200, $9.86 an hour for each GPU, listed only in machines of 8.
- Azure is gone from the screen. The price table shows Lightning's prices only.

### Task 1. Put your machine on the new server (5 minutes)

Open https://vitals-eeg.netlify.app, copy the one line under "Add your machine", and run it. There is no join code
and no passcode now. Your old agent points at an address that no longer serves the site; stop it first.
Done when your machine shows on the EEG Demo tab.

### Task 2. Fix why each GPU is sized so low (the main task)

**Where the 22 comes from.** In `api/matcher/speed.py`:

```
compute_s = 2 * params * batch / (tflops * 1e12 * EFF_COMPUTE)
first_s   = input_tokens * compute_s
```

`first_s` grows with the batch, as if every request in the batch had to wait for all the others' prompts. For one
H200 and Llama 3.3 70B at 8-bit that is 0.357 seconds for each request in the batch, with a 1,000-token prompt. The
2-second first-token limit in `throughput.py` then stops the batch at 4, although memory has room for 32. At a batch
of 4 one request takes about 8.0 seconds (1.43 to read the prompt, then 250 tokens at 26 ms), so one H200 serves
0.5 requests a second. The traffic is 200 / 30 x 1.3 = 8.67 requests a second. With the mix of prompt sizes: 22.

**What is wrong with that.** Serving software does not run a fixed batch that starts and ends together. A new request
joins while others are already answering (continuous batching), so reading one prompt does not get 4 or 32 times
slower. The GPU is limited by three things, and the smallest wins:

1. **Calculating.** Every token, read or written, costs about `2 * params` operations.
   Requests a second = `tflops * 1e12 * EFF_COMPUTE / (2 * params * (input_tokens + output_tokens))`.
   H200, 70B, 1,000 in and 250 out: about 2.2.
2. **Reading memory while answering.** With `B` requests answering at once, one step takes
   `(weights_gb + cache_gb(B)) / (bandwidth * EFF_MEM)` seconds and produces `B` tokens.
   H200 at B = 32: 39 ms a step, about 820 tokens a second, about 3.3 requests a second.
3. **Memory.** `B` cannot be more than fits, as `throughput.py` already checks.

The speed limits still apply, to one request: its own prompt read in time
(`input_tokens * 2 * params / (tflops * 1e12 * EFF_COMPUTE)`, 0.36 s here), and the step time at the chosen `B` within
`ms_per_token`.

**Do this.** Change `speed()` and `max_throughput()` so `requests_per_s` is the smallest of the three limits above,
and the first-token check uses one request's own prompt. Keep `EFF_MEM` and `EFF_COMPUTE` as they are; they are
labelled assumptions and that is honest. Do not add a new efficiency number without a source (rule 7).

**Done when:**

- Llama 3.3 70B, 8-bit, 200 people, chat, Normal comes out between 4 and 8 H200. If it does not, say what it gives and why.
- The small cases do not move: `test_catalog` (one T4, $396) and `test_it_says_why_the_cheaper_ones_were_not_picked`
  (Llama 3.1 8B, 20 people, one A100) still pass, or you say why the new answer is right.
- A new test pins the 70B case, and one checks that doubling the people roughly doubles the GPUs.
- `docs/honest.md` says in one row how a GPU's capacity is estimated and that it is not measured.
- All tests pass with: `OPEN_VIEW= OPEN_RENT= STRING_API_KEY="" LLM_API_KEY="" python -m pytest api/tests`
  (without the blanks, a machine's own `.env` makes a few tests fail).

### Task 3. Send the traffic assumption with the answer (20 minutes)

The answer card should say what the count is sized for, in plain sight. Add to the `POST /match` response, for both fleets:

```
"traffic": { "people": 200, "seconds_between_requests": 30, "spare_percent": 30, "requests_per_hour": 31200 }
```

from `settings.SECONDS_BETWEEN_REQUESTS` and `settings.PEAK_HEADROOM`. Add it to `docs/api.md` section 8.1 and a test.
Emerson puts it on the card.

### Task 4. Decide what to do with the B200 (10 minutes, only if 2 and 3 are done)

It is left out of sizing because it is sold only in machines of 8. Either leave it, or size it in steps of 8
(8, 16, ...) and say "one machine of 8" on the card. Tell Emerson which. Do not size it one at a time.

### How to hand it in

Branch from `scaffold/first-hour` (for example `tin/serving-model`), open a pull request, and write what you changed
and what you did not check at the top of `docs/updates/for-emerson.md`. Do not touch `web/`, `api/matcher/reader.py`,
`render.yaml` or anything under `api/agents/`.

### To give to your AI agent, as is

```
Read CLAUDE.md, docs/CATCH_UP.md and the top section of docs/updates/for-tin.md in this repo, then do Tasks 2 and 3
from that section, in that order, on a new branch tin/serving-model cut from scaffold/first-hour.

Task 2: in api/matcher/speed.py and api/matcher/throughput.py, replace the fixed-batch estimate with the smallest of
the three limits the note describes (calculating, reading memory while answering, memory), and make the first-token
check use one request's own prompt. Keep EFF_MEM and EFF_COMPUTE. Add no number without a published source.
Task 3: add the "traffic" object to the POST /match response for both fleets, with a test and a line in docs/api.md.

Run: OPEN_VIEW= OPEN_RENT= STRING_API_KEY="" LLM_API_KEY="" python -m pytest api/tests
Report the GPU count for Llama 3.3 70B, 8-bit, 200 people, chat, Normal before and after, and for Llama 3.1 8B with
20 people. Say plainly anything you did not run.

Do not: deploy anything, push to scaffold/first-hour directly, edit web/, api/matcher/reader.py, render.yaml or
api/agents/, or change a price or a hardware number. Open a pull request and stop.
```

## December 12, about 2:30pm: the placement rule exists now, in one place

`choose()` in `api/agents/dispatch.py` picks a machine for a job: of the free machines that have a tested model, the slowest one that meets the speed limit, so faster ones stay free. That is the rule in the plan's section 6.13. It is used for jobs sent from the "Send a job" screen. **`POST /match` for our machines should call it, not repeat it.** What `/match` still needs on top: the memory check, the partner's allocation, the deal's time window, and the option cards.

## December 12: choosing a machine now uses all its specs

`choose()` in `api/agents/dispatch.py` now also checks free memory, processor load, and whether the model runs on the graphics chip (those come first). `recommend()` beside it explains every machine, and `GET /recommend` serves it. **`POST /match` for our machines can reuse both**; partner allocation, the time window and the option cards are still the matcher's. Guests now join with one click and nothing to install.

## December 12: machines now report specs and live performance. Restart your agent.

- The Board has a card for each connected machine: specs, speed now against its own tested speed, and how busy it is. Fields are in `docs/api.md` under register, heartbeat and `GET /machines`.
- **Fixed in the agent:** it paused training every second to ask the server whether to stop, so a slow reply slowed the task (76 steps a second instead of 5,055 in one run). It now asks in the background. Training speeds recorded before this may be too low.

## December 12: your recommendation goes at the top of the Lightning AI viewer tab

The site now has two tabs. Yours is `web/src/pages/Lightning.tsx`, at the comment with your name, above the prices. It is public, so `POST /match` with `fleet: "lightning_list"` should not need a partner token.

## December 12, about 4pm: your matcher is connected to the Lightning tab. Great work

- Added to your files: `GET /models`, five real models in `data/models.json` with sources, sizing without a partner token, `READY`, and `api/matcher/why.py`, which says why the cheaper GPUs were not picked. `pulp` is pinned to 3.3.2 with the `cbcbox` solver: 4 removed names you use.
- **Please check the speeds. They look too cautious for big models.** One H200 serving Llama 3.3 70B at 8-bit comes out at about 125 answer tokens a second, so 50 people need 6 of them. Serving software is usually reported at several times that. A likely cause: `speed()` makes every prompt in a batch finish before any answer starts, so the 2 second limit keeps batches very small.
- A model that does not fit on one GPU is refused, so 70B works only at 8-bit. Splitting it over 2, 4 or 8 GPUs (plan section 6.4, "shape") would fix that, if there is time.

## December 12, about 3:40pm: the screen for your recommendation is ready. Three steps to turn it on

It is `web/src/components/Recommend.tsx`, at the top of the Lightning tab, and it stays hidden until you do this in `api/matcher/routes.py`:

1. Make `POST /match` answer `fleet: "lightning_list"` **without a partner token**. The tab is public and sends an empty one.
2. Return the shape in `docs/api.md` under POST /match. The first `options` entry with `available: true` is shown large. `chip` should be a chip id or name from `GET /chips`, so the screen can show Azure's price beside it. Answer `by_habit: null` and `questions: []` if you have none.
3. Add the line `READY = True` at the top level of that file. The screen then appears.

It sends a `form` with `model_id` as typed or picked: "Llama 3.1 8B", "Llama 3.3 70B", "Mistral 7B", "Qwen 2.5 32B", "Qwen 2.5 72B", or any other text. Refuse one you do not know in plain words with a 400; the message is shown as it is. Specs you need are in `GET /prices`.

**Read `docs/CATCH_UP.md` first** (five minutes). It says how the project changed today and what is true now. Your agent loads `CLAUDE.md` at the repo root by itself once you pull.

## December 12, about 12:45pm: the matcher is now the one thing blocking everything

Read `docs/STATUS.md` first. The rest of the path works on real machines: join, speed test, register, hold, approve,
the model loads, "Try it" answers. What is missing is the step that produces options, `POST /match`.

- **Suggested split, to agree with Sacha:** Sacha takes `fleet: "ours"` (it is mostly capacity and measurements, which are his),
  you take `fleet: "lightning_list"` (published chips, list prices, the optimizer). Say in the team chat if you would rather keep both.
- **Two measured machines exist now** (Emerson's and Sacha's machines, `llama3.2:1b`), so matching on our machines can be tested for real.
- **Please return the model in each option** for our machines, so the screen can send `model_id` with the deal.
- **A browser tab can now serve a model** (`qwen2.5:0.5b`, 4-bit, WebLLM). On the join page press "Let this machine run real jobs" (about 400 MB, once). No install. So your MacBook can do real jobs without Ollama.
- **Your machine is on the board from a browser only.** For it to run jobs: install Ollama, `ollama pull llama3.2:1b`, then the
  one line on the join page. Steps in `docs/machines.md`.
- **Still yours:** `data/models.json`, the agent's model list (T45), and the source links in `data/chips.json`.

## December 12: put your machine on the board

Steps are in `docs/machines.md`. About ten minutes. Emerson will send the server's address in the team chat.

## December 12, afternoon

The repo is `emersoncortazar/eeg_submission`, branch `scaffold/first-hour`. It follows handoff version 2. `docs/api.md` opens with every difference from the plan.

**What is waiting on you:**
- **`POST /match` answers "not built yet".** The Match screen is ready for it and shows that message until it works. The route is in `api/matcher/routes.py`. The memory math is already in `api/matcher/memory.py` with the six tests passing.
- **`data/models.json` does not exist.** The Match form takes the model as typed text until it does.
- **The agent's list of models** (`MODELS` in `tools/agent.py`) is a starting guess at Ollama names. Task T45 is yours: confirm the list, and keep it the same list the matcher offers.
- **Chip source links.** Every row in `data/chips.json` is marked `needs_source`. Memory speed and calculating speed are empty.

**What the Match screen expects from a `/match` response:**
- For our machines, each entry in `gpus` needs `chip_id` (the machine's id, like `m3`) next to `chip` (its name). `chip_id` is what gets registered as a deal.
- `per_hour`, `per_month` and `for_term` may be null. The card then says "No price set".
- `ms_per_token` may be null. The card then shows no speed.
- For `lightning_list` the screen shows "Availability not connected" and no Register button.

**Measurements are arriving in this shape** from each machine's speed test, through `POST /measurements`:
- `chip_id` is the machine's id, `source` is `measured`, `batch` is 1.
- `input_tokens` and `output_tokens` are the counts the serving software reported, not round numbers.
- `first_token_s` is the time to read the prompt once the model is loaded. `requests_per_s` is one request after another, with no batching.
- Each machine sends two rows per model: a short request and a long one. Each is the median of three runs.

**Not settled between us:**
- Relaxed, normal and fast are 1.5, 1 and 0.5 times the preset's time targets. That was a guess. Change it in `web/src/pages/Match.tsx` to match the server.
- `/match` has no field for answers to follow-up questions. The screen sends them as `answers`.
- An option that mixes two GPU types cannot be registered as one deal. See the note in `for-sacha.md`.
