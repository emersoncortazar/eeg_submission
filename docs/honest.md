# Where every number comes from

Keep this current. Judges will ask. Every value on the live site is one of four kinds.

| Kind | What | Status |
|---|---|---|
| measured | Each machine's chip, memory and operating system | Found on the machine by the agent. Anything not found is shown as unknown. |
| measured | A laptop that joined from a browser | Its graphics chip is what the browser reports. Its memory is shown as "about", a browser estimate that is rounded and capped (unknown in Safari and Firefox), and is never used to decide what fits. It can run the built-in training task in its tab. Once it has the browser model it can also serve and be offered; without it, it is never offered to a partner. |
| measured | Training speed, in steps a second | The built-in training task: a very small network learning a curve, on the processor. **That one is not a GPU benchmark.** In a browser that can use the graphics chip, a larger version runs there instead (256 units, 1,024 examples a step, WebGPU), and the result says "on the graphics chip". Compare those only with each other. The processor version: the agent runs it in plain Python and a browser tab runs it in JavaScript, which is about sixty times faster on the same laptop (4,610 against 288,526 steps a second on Emerson's). Compare agent with agent and browser with browser, never across. |
| measured | How busy a machine is (Board, "How each machine is doing") | Read by the agent from the operating system every 5 seconds: share of the processor and memory in use, and for an NVIDIA GPU its use, memory and temperature. It covers everything running on the laptop, not only our job. A browser tab cannot see it, and the card says so. Checked on one Windows laptop; the Mac, Linux and NVIDIA readings are written but not yet run on one. |
| measured | Training speed while it runs | Steps a second over about the last second, sent with each heartbeat. "% of its last run" divides it by the same machine's last run. |
| measured | "Runs the model on" | For the agent, from Ollama: the graphics chip when at least half of the loaded model is in its memory, otherwise the processor. On Emerson's laptop (Snapdragon, Windows) Ollama uses the processor. A browser model always runs on the graphics chip, through WebGPU. A laptop that joined with the pasted line (llama.cpp) tries its graphics chip, asks it one question with a known answer, and uses the processor instead if the answer is wrong. On Emerson's laptop the graphics chip was fast and wrong that way. |
| calculated | Which machine is recommended | `choose()` in `api/agents/dispatch.py`. Ruled out: no tested model, less free memory than the model needs, or a processor 90% full. Then graphics chip first, then the slowest that is fast enough. Memory needed is parameters (from the model card) x bytes x 1.2. A browser cannot report free memory or load, so those never rule it out. |
| published | GPU specs on the Lightning tab that carry a link | Wikipedia's table of NVIDIA data center GPUs, read through String, with the time. A cell with more than one value is left out. The B200's calculating speed is left out because the page's figure looks like half the chip. |
| calculated | "% of its tested" speed | The last answer's speed divided by the same machine's latest speed test for that model, short request. |
| measured | Speeds from a browser tab | The model is Qwen2.5 0.5B at 4-bit, served by WebLLM on the laptop's graphics chip (WebGPU). The agent serves models through Ollama at 8-bit. Same test, different software and different bits, so compare browser with browser and agent with agent. Run for real in one browser so far (see `docs/measurements.md`). |
| measured | The answer and speed shown for a sent job | A real model on the machine named in that row answered it; the speed is what that machine reported for that answer. The reason shown for choosing the machine is the dispatcher's own rule, applied to that machine's measured speed. |
| measured | Whether a machine is connected | A heartbeat every 5 seconds. No heartbeat for 20 seconds and it is off the board. |
| measured | Speed | The local matcher uses the latest speed test per machine and model. It estimates prompt time by scaling with input length. |
| published | GPU specs and prices | [Single GPU rates](https://lightning.ai/pricing) checked Dec 12, 2026. Specs linked in `data/chips.json`. B200 is listed only in machines of 8, at $9.86 an hour for each GPU: it is in the table and left out of sizing. RTX variant unconfirmed. |
| typed in by a person, read by a model | The four fields of the recommendation chat | Claude (`POST /read`) fills what was used for, the model, people at the same moment and speed from what the person typed, and nothing else. With no key or on any failure the web app reads the words by fixed rules (`web/src/ask.ts`). The GPU, count and price come from `POST /match`, never from the model. |
| calculated | Memory a model and its users need | The matcher adds model weights and conversation memory. Unknown machine memory is flagged. |
| published, then calculated | How many requests the people send | One request for each person every 100 seconds: a median 93.4 seconds between a reply and the next message, and a median 6.9 seconds for a reply, measured on ChatGPT conversations in the [ShareChat study](https://arxiv.org/abs/2512.17843) (section 4.3). Those are shared conversations, which the authors say lean towards ones people found worth sharing. It was 30 seconds until December 12, with no source. |
| published, then calculated | Room to spare | GPUs are sized to run at 85% of what they can carry, the load the [Vidur paper](https://arxiv.org/abs/2405.05465) (section 7.2) calls "reflective of real production scenarios". It was a flat 30% added to the traffic, with no source. |
| typed in, published and assumed | From people in a day to people at the same moment | The seller gives people in a day. People at the same moment in the busiest hour = people x messages each a day / 28,800 seconds x 1.7 x 100 seconds. The 1.7 is the busiest hour against the average for chat in Azure's 2024 trace ([DynamoLLM](https://arxiv.org/abs/2408.00741)). The 8-hour day and 5 messages each a day are our assumptions; the seller can move the second. Worked in the browser, in `web/src/components/Recommend.tsx`. |
| calculated | What each speed means and costs | Relaxed, Normal and Fast are 1.5, 1 and 0.5 times the time limits for the kind of use (`web/src/workload.ts`). The words a second are tokens a second x 0.75. "As fast as people read" compares with about 4 words a second, a common figure we have not sourced. The price under each speed is the same customer sized three times. |
| calculated | What will be free in the coming periods | `api/plan/forecast.py`, from registered deals and each one's chance of closing (0.5 when registered, 0.7 when approved; both are settings we chose). |
| entered | Partners, what they may sell, deals | Typed in by people using the tool. The database starts empty. |
| entered | Inventory, commitments, arrivals, deals and partners from a spreadsheet | Only from a file an operator uploads on the desk (`POST /import`). Nothing is loaded otherwise. |
| published | Memory speed and FP16 compute in `data/chips.json` | Filled only where blank, by `tools/fill_chips.py` from what the server read from Wikipedia, each with its own link and time under `sources`. Every filled field stays under `needs_eye_check` until a person compares it with NVIDIA's data sheet (`docs/spec-eye-check.md`). |
| entered | A machine's price per hour | Typed in by the operator on the desk. Empty until then. |
| calculated | What is free | What can still be placed, machine by machine, in groups of the request's shape (1, 2, 4 or 8 GPUs together), minus holds, deals, tasks, spreadsheet commitments and the buffer. Never GPUs added up across machines. Method from Microsoft's Kerveros paper; see `docs/pitch-capacity.md`. |
| setting | Hold length and period length | `HOLD_MINUTES` (5) and `PERIOD_MINUTES` (10) on our laptops, so a whole deal can be watched; 2880 and 10080 for a cloud. Settings we chose, not measured. |
| setting | Buffer for failures | 0 on joined machines. `BUFFER_PERCENT` + `BUFFER_EXTRA` on spreadsheet machines, 0 by default. Meta's RAS keeps about 2%; the number is Lightning's to set. |
| calculated | Fragmented GPUs | Free GPUs on a machine modulo `USUAL_SHAPE` (8, a setting we chose), or the machine's size if smaller. |
| setting | Partner and seller pools | Off by default. A share is a business choice for Lightning; nothing is assumed. |
| published | GPU load tests | [NVIDIA NIM 1.8.0](https://docs.nvidia.com/nim/benchmarking/llm/1.0.0/performance.html) for Llama 3.1 8B and 3.3 70B. Match GPU model, memory per GPU, group size and precision. The catalog interprets 8 bits as FP8 and 16 as BF16 for these tests. An 80 GB A100 test cannot stand in for a 40 GB A100. |
| calculated | Lightning estimates | For each request size and group, use a test with at least as many input and output tokens. Minimize extra tokens, breaking ties by shorter input. We allow at most one context window of extra tokens to avoid charging a short request like a long one. A larger test is a proxy, so the quote labels it calculated. |
| calculated | Group capacity | Reserve a full requested context for each concurrent request when checking group memory. Of the rows that fit and meet both latency targets, use the highest output tokens/s divided by the tested output length. Traffic already accounts for spare capacity. Buy groups in whole numbers and bill every GPU at its list rate. No stock check or booking. |
| calculated | Missing tests | Where no suitable size or hardware test exists, the single-GPU model uses continuous batching, memory bandwidth and compute limits. Failed timing and memory checks rule a tested setup out. They do not trigger a formula override. |

## What is not built

- Live benchmarks on Lightning hardware. The specification fallback uses assumed efficiencies and omits queueing delays.
- Reading pasted requests on the partner Match page with a live language model. `POST /match` checks extracted fields and the five-question form uses the same matcher. Tests supply sample extractions directly.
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
