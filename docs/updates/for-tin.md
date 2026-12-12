# For Tin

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
