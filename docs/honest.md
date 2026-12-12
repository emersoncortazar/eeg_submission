# Where every number comes from

Keep this current. Judges will ask. Every value on the live site is one of four kinds.

| Kind | What | Status |
|---|---|---|
| measured | Each machine's chip, memory and operating system | Found on the machine by the agent. Anything not found is shown as unknown. |
| measured | A laptop that joined from a browser | Its graphics chip is what the browser reports. Its memory is shown as unknown, because a browser only gives a rounded, capped figure. It can run the built-in training task in its tab. Until it downloads a model in the tab it cannot serve one and is never offered to a partner; after that it is offered like any other machine (`can_serve()`). |
| measured | Training speed, in steps a second | The built-in training task: a very small network learning a curve, on the processor. **It is not a GPU benchmark.** The agent runs it in plain Python and a browser tab runs it in JavaScript, which is about sixty times faster on the same laptop (4,610 against 288,526 steps a second on Emerson's). Compare agent with agent and browser with browser, never across. |
| measured | Speeds from a browser tab | The model is Qwen2.5 0.5B at 4-bit, served by WebLLM on the laptop's graphics chip (WebGPU). The agent serves models through Ollama at 8-bit. Same test, different software and different bits, so compare browser with browser and agent with agent. Run for real in one browser so far (see `docs/measurements.md`). |
| measured | The answer and speed shown for a sent job | A real model on the machine named in that row answered it; the speed is what that machine reported for that answer. The reason shown for choosing the machine is the dispatcher's own rule, applied to that machine's measured speed. |
| measured | Whether a machine is connected | A heartbeat every 5 seconds. No heartbeat for 20 seconds and it is off the board. |
| measured | Speeds | Each machine's own speed test: it serves each small model it has with Ollama and reports the median of three requests at two sizes. Run for real on one laptop so far (see `docs/measurements.md`). No speed is on screen until the matcher uses them. |
| published | GPU memory sizes and list prices in `data/chips.json` | From Lightning's public price list as recorded in the team plan, read December 11, 2026. **The source link for each row is still missing** (`needs_source`). Memory speed and calculating speed are left empty until looked up. B200 has no public price and shows "price on request". |
| calculated | Memory a model and its users need | `api/matcher/memory.py`. Six tests from the plan pass. Not yet shown in the product, because the matcher is not built. |
| calculated | What will be free in the coming periods | `api/plan/forecast.py`, from registered deals and each one's chance of closing (0.5 when registered, 0.7 when approved; both are settings we chose). |
| entered | Partners, what they may sell, deals | Typed in by people using the tool. The database starts empty. |
| entered | Inventory, commitments, arrivals, deals and partners from a spreadsheet | Only from a file an operator uploads on the desk (`POST /import`). Nothing is loaded otherwise. |
| entered | A machine's price per hour | Typed in by the operator on the desk. Empty until then. |
| calculated | What is free | What can still be placed, machine by machine, in groups of the request's shape (1, 2, 4 or 8 GPUs together), minus holds, deals, tasks, spreadsheet commitments and the buffer. Never GPUs added up across machines. Method from Microsoft's Kerveros paper; see `docs/pitch-capacity.md`. |
| setting | Hold length and period length | `HOLD_MINUTES` (5) and `PERIOD_MINUTES` (10) on our laptops, so a whole deal can be watched; 2880 and 10080 for a cloud. Settings we chose, not measured. |
| setting | Buffer for failures | 0 on joined machines. `BUFFER_PERCENT` + `BUFFER_EXTRA` on spreadsheet machines, 0 by default. Meta's RAS keeps about 2%; the number is Lightning's to set. |
| calculated | Fragmented GPUs | Free GPUs on a machine modulo `USUAL_SHAPE` (8, a setting we chose), or the machine's size if smaller. |
| setting | Partner and seller pools | Off by default. A share is a business choice for Lightning; nothing is assumed. |

## What is not built

- Working out the options (`POST /match`), for our machines and for Lightning's price list.
- Reading pasted text with a language model. The five questions are the only input that reaches the server.
- Price to win.

## How deals are kept safe (and what was tested)

- Checking what is free and holding it happen in one database step that takes the write lock first. Tested with 100 registrations at the same moment: no machine ever held more than it has.
- A double click or a second tab sending the same deal within 30 seconds (`DUPLICATE_WINDOW_S`) gets the first deal back, not a second hold. Pressing a desk button twice does nothing the second time.
- Deals, holds, partners and jobs are in one database file, so they survive a restart. Checked by restarting a live server mid-deal: the approved deal, its hold on the machine and its queued job were all there afterwards.
- Holds expire on a one-minute timer and whenever something is read.
- Every route was called with one partner's link and checked for another partner's name, customer, seller, product or link. None appeared. The built web app holds no data and no secrets; the desk passcode is typed in and kept only in that browser tab.
- `tools/check_secrets.py` checks every tracked file; the whole git history was searched once for keys, tokens, `.env` and database files. None were found.

## Things to say plainly

- Laptops are not data center GPUs. Nothing measured on them is claimed for one.
- We have not loaded Lightning's fleet and do not say we have. The Lightning view is sizing and list price only.
- Access control is prototype-level: a partner link is a random token, and the desk is behind one shared passcode. If `DESK_PASSCODE` is not set, the desk is open. A machine joins with one shared join code; if `JOIN_CODE` is not set, any machine may join.
- 70% of a laptop's memory being usable by a model is an assumption (`LAPTOP_USABLE_MEMORY`, and `USABLE_SHARE` in the agent).
- "Time until the answer starts" in a measurement is the time to read the prompt once the model is loaded. Speeds are one request after another, with no batching.
- Stub responses in `web/src/stubs/` are for development only. A production build fails if they are switched on, and they are not included in a build.
