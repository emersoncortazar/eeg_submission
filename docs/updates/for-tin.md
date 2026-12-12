# For Tin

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
- **Two measured machines exist now** (Emerson's and Sacha's laptops, `llama3.2:1b`), so matching on our machines can be tested for real.
- **Please return the model in each option** for our machines, so the screen can send `model_id` with the deal.
- **A browser tab can now serve a model** (`qwen2.5:0.5b`, 4-bit, WebLLM). On the join page press "Let this laptop run real jobs" (about 400 MB, once). No install. So your MacBook can do real jobs without Ollama.
- **Your laptop is on the board from a browser only.** For it to run jobs: install Ollama, `ollama pull llama3.2:1b`, then the
  one line on the join page. Steps in `docs/machines.md`.
- **Still yours:** `data/models.json`, the agent's model list (T45), and the source links in `data/chips.json`.

## December 12: put your laptop on the board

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
