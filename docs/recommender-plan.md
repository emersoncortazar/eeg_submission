# The recommender: what is wrong and the plan to fix it

Written December 12, 2026, late evening, for Emerson, Tin and Sacha. Sources are at the end, each with a link.
Numbers marked *read* were read on the source page today; numbers marked *worked out* are arithmetic on those.

## The short version

The recommendation is about ten times too high for large models, and it only answers one kind of question.

- **The test case.** Llama 3.3 70B, 200 people at the same moment, Normal speed. We say **22 H200**, $71,280 a month.
  NVIDIA's own published measurement: **2 H200** serve 100 requests at once at 30 ms a token and 3,273 tokens a
  second (*read*). Our case needs about 2,170 tokens a second on our own traffic assumption, and about 480 on a
  measured one (*worked out*). The honest answer is **2 H200, perhaps 4 with room to spare**.
- **Why.** Three separate errors, each making the number bigger: how we turn people into requests, how we model one
  GPU, and how we add spare capacity. Details below.
- **The fix.** Stop calculating a GPU's capacity from its spec sheet when a published measurement exists. Use the
  measurement, say which one, and keep the formula only for the gaps. This is how NVIDIA, Azure and the research
  papers do it, and it fits our rule that every number is measured, published or calculated and says which.
- **The scope.** A real recommendation also depends on what kind of work it is, how long they will run it, what other
  cloud they use, and where the GPUs are. We ask none of that today.

An earlier note to Tin said the right answer was 5 to 7. That was a spec-sheet estimate too, and it was also too
high. The measured figure replaces it.

## What the original research said, and what was built

The handoff (section 15) named the right papers. The build used one of them.

| From the research | In the handoff as | Built? |
|---|---|---|
| Mélange: split traffic by request size, pick the cheapest mix of GPU types | Section 6.7, the optimizer | **Yes.** This part is sound. |
| GenZ: speed from published specs, 2% to 6% error against real hardware | Task T22, "if it installs in 45 minutes" | No. A simpler formula was written instead. |
| LLM-Pilot: IBM's published load tests, usable as real measurements | "Source of possible published measurements" | No. |
| Correcting calculated speeds from measured ones | Section 6.8, task T23 | Only for our own laptops. |
| BurstGPT: how much busier the busiest time is | Task T37 | No. A flat 30% is used. |
| A model too big for one GPU split across 2, 4 or 8 | Section 6.4, "shape" | No. A 70B model is refused at 16-bit. |
| Training and fine-tuning as kinds of work | Section 6.12, task T34 | No. |
| Contract length, reserved prices, other clouds, location | Not in the handoff | No. |

The formula that causes most of the error is in the handoff itself (section 6.5): `first_token_s(b) = b * input_tokens * ...`.
It was built as written. The flaw is in the plan, not in Tin's code.

## The three errors, largest first

**1. One GPU is modelled as a fixed group of requests that start and finish together.**
Real serving software lets a new request join while others are answering. Measured on one H100 with Llama 3.1 8B, the
time for one token goes from 4.63 ms with one request to 7.57 ms with a hundred (*read*). A hundred times the work
costs 1.6 times the time. Our formula instead makes the first answer slower in step with the group size, so the
2-second limit stops the group at 4. Papers: Orca, vLLM, Sarathi-Serve.

**2. People are turned into requests too generously.**
We assume each person sends a message every 30 seconds. Measured gaps between a reply and the person's next message
are a median of 93 seconds, and a reply takes 7 to 17 more (*read*, ShareChat study; an Alibaba trace says about 100).
That is one request every 105 seconds or so: **3.5 times fewer requests** (*worked out*). And "200 people at the
same moment" is not what a seller knows. NVIDIA and Azure ask for daily active users, requests per user per day, and
peak calls per minute.

**3. Spare capacity is a flat 30%.**
Nothing we found supports a flat figure. The serving papers plan to run at about 85% of measured capacity (Vidur).
Measured busy-hour traffic for chat is 1.7 times the average (*read*, Azure 2024 trace). A flat 30% is too little for
2 GPUs and too much for 100.

Smaller, but real: a 16-bit 70B model is refused because it does not fit on one GPU, when the usual setup is two or
four together. And Qwen 72B needs far more memory per conversation than Llama 70B (Vidur: 8 times the cache load),
which our memory formula already captures but the speed formula ignores.

## The method to move to

This is what NVIDIA's sizing guide, Azure's capacity calculator, Mélange and LLM-Pilot all do, in the same four steps.

1. **Turn the customer's words into a peak request rate and a request size.**
   Daily users x requests each a day, spread over working hours, times the busy-hour factor. Or, if they do know
   how many are on at once: people / (reply time + 93 seconds).
2. **Look up what one GPU setup can carry within the speed limits.**
   A table: model, GPU type and count, precision, request size -> the most requests a second that still meet the
   first-token and per-token limits. Filled from published measurements first.
3. **Run the optimizer we already have** over that table. No change to Mélange.
4. **Add room by running at 85% of capacity**, not by inflating traffic.

**Where step 2's numbers come from, best first. Every answer says which it rests on.**

| Evidence | What it covers today | Tag on screen |
|---|---|---|
| NVIDIA's published NIM load tests: full sweeps from 1 to 250 requests at once, five request sizes | Llama 3.1 8B on 1 H100, 1 H200, 1 L40S. Llama 3.3 70B on 2 H100, 2 H200, 4 H100, 8 A100 | published, with the link |
| TensorRT-LLM and MLPerf results | Upper limits for H100, H200, B200 | published, "an upper limit" |
| Our formula, corrected against the rows above | Everything else: T4, L4, A100 alone, Mistral, Qwen | calculated, "not measured on this GPU" |
| Our own laptops' self-tests | Our machines | measured |

The corrected formula is the GenZ form the handoff asked for: one step takes the longer of the memory time and the
calculating time, with an efficiency of about 0.55 on one H100 (GenZ measured 0.55; the NIM rows give 0.52 and 0.56,
*worked out*). The step time then grows slowly with the number answering: about 4.6 ms + 0.03 ms each for the 8B
model on an H100.

**What we cannot fill from public sources:** L4 and T4 serving numbers, a single A100 with the 8B model, B200 at
8-bit, and Qwen or Mistral tables. Those stay calculated and say so.

## What else a recommendation needs to ask

The kind of work decides the whole method. Serving a chat model is one of six.

| Kind of work | What sizes it | What to ask | Price type that fits |
|---|---|---|---|
| Serving a model to people | Memory, then requests a second within a speed limit | Model, daily users, requests each, how fast | Reserved base, on-demand for peaks |
| Fine-tuning | Memory first (70B: 46 GB with QLoRA, 146 GB with LoRA, 672 GB in full), then hours | Model, method, how much data, by when | A short reservation |
| Training from scratch | GPU-hours, fast links between machines, fast storage | Model size, data, deadline | Reserved, 8 or more GPUs together |
| Batch jobs and embeddings | Total tokens / tokens a second. No speed limit | How much, by when, can it be interrupted | Interruptible (Lightning lists up to 80% off) |
| Image, video, speech | Memory per model, then items an hour | Which model, how many an hour | On-demand or interruptible |
| Other computing (simulation, rendering, data work) | The application's own measure | Which software | Usually a smaller GPU than they expect |

**How long they will run it.** Reserved beats on-demand only when the GPU is busy more than about 55% to 75% of
the time on a one-year term. A job that runs 8 hours on weekdays is busy 24% of the time, so on-demand wins.
Something that "runs forever" should be reserved. We need to ask hours a day and for how many months. Lightning's
reserved prices are not published: **a question for Monica.**

**What other cloud they use.** Moving 100 TB out of AWS once costs about $7,900 (*worked out* from AWS's rates).
Lightning charges nothing to move data out and can run inside the customer's own AWS or Google account, so the
answer changes depending on where their data lives and whether they have a spending commitment there.

**Where the GPUs are.** Voltage Park does not publish its data center cities. Outside trackers name Washington
state and Texas, all in the US. For a customer who needs their data in Europe or needs a short delay to users, this
decides the deal. **A question for Monica.**

## The plan

### Before the deadline (Sunday, December 13)

| # | Task | Who | Done when |
|---|---|---|---|
| 1 | Add `data/benchmarks.json`: the NIM rows for the seven setups above, each with its link and the date read. Re-read every number on the page as it is typed; do not copy it from this file | Tin | A test loads it and every row has a source |
| 2 | In `throughput.py`, use a benchmark row when the model, GPU and precision match: the most requests a second whose first-token and per-token times are inside the limits, at 85% | Tin | Llama 3.3 70B, 200 people, Normal gives 2 to 4 H200. Llama 3.1 8B, 20 people gives one GPU |
| 3 | Allow two or four GPUs together for one model, so 70B is no longer refused | Tin | The 70B answer at 8-bit names "2 x H200 working together" |
| 4 | Change the request gap from 30 s to reply time + 93 s, with the source | Tin | `docs/honest.md` names the study |
| 5 | Replace the flat 30% with running at 85% | Tin | One setting, one line in "Show the math" |
| 6 | Fix the fallback formula for GPUs with no benchmark: the first answer is timed on one request's own prompt | Tin | T4 and L4 answers do not get worse |
| 7 | Send `traffic` and `rests_on` with every answer | Tin | In `docs/api.md` |
| 8 | Show both on the card: "Sized for about 7,000 requests an hour" and "Speed from NVIDIA's published test of this model on this GPU" with the link | Emerson | Visible without opening "Show the math" |
| 9 | Chat asks "how many people will use it in a day" as well as "at the same moment", and accepts either | Emerson | Both paths give the same answer for the same traffic |
| 10 | Chat asks how many hours a day and for how many months; the card says on-demand, reserved or interruptible and why | Emerson | The 24% and 55% rules above, shown with the math |

Tasks 1, 2 and 4 fix the number. If only three get done, do those.

### After the hackathon, or if Monica says go further

- Fine-tuning and batch jobs as kinds of work, using the memory table and tokens-over-throughput.
- Other cloud and location questions, once Monica gives real reserved prices and the list of sites.
- Run Vidur (Microsoft's simulator, under 9% error, open source) to fill the table for GPUs with no benchmark.
- Load-test our own answer: rent one H200 for an hour and measure it with NVIDIA's tool. One real row of our own.

### Questions for Monica

1. What do reserved prices look like at 1, 6 and 12 months, and what is the smallest reservation?
2. Which sites hold which GPUs, and can a partner promise a region?
3. When a customer is already on AWS or Google, does Lightning run inside their account, and does it count toward their commitment there?
4. Who does this sizing today, and what do they ask first?

## Sources

Serving capacity
- NVIDIA NIM benchmark tables: https://docs.nvidia.com/nim/benchmarking/llm/1.0.0/performance.html
- NVIDIA, how to size and cost an inference deployment: https://developer.nvidia.com/blog/llm-inference-benchmarking-how-much-does-your-llm-inference-cost
- NVIDIA, sizing inputs: https://developer.nvidia.com/blog/how-to-size-gpus-for-ai-inference-and-tco-without-overspending
- TensorRT-LLM throughput: https://nvidia.github.io/TensorRT-LLM/0.19.0/performance/perf-overview.html
- Mélange: https://arxiv.org/abs/2404.14527
- GenZ: https://arxiv.org/abs/2406.01698
- LLM-Pilot: https://arxiv.org/abs/2410.02425
- Vidur: https://arxiv.org/abs/2405.05465
- Sarathi-Serve: https://arxiv.org/abs/2403.02310
- vLLM: https://arxiv.org/abs/2309.06180
- Orca: https://www.usenix.org/conference/osdi22/presentation/yu
- Azure capacity calculator: https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/provisioned-throughput-sizing
- Lenovo LLM sizing guide (memory formulas): https://lenovopress.lenovo.com/lp2130-lenovo-llm-sizing-guide

Traffic
- ShareChat study (gaps between messages): https://arxiv.org/abs/2512.17843
- Azure 2023 trace, in Splitwise (request sizes): https://arxiv.org/abs/2311.18677
- Azure 2024 trace, in DynamoLLM (busy-hour factor): https://arxiv.org/abs/2408.00741
- Alibaba trace, ServeGen (burstiness): https://arxiv.org/abs/2505.09999
- BurstGPT: https://arxiv.org/abs/2401.17644

Prices, terms, places
- Lightning AI pricing: https://lightning.ai/pricing
- Voltage Park pricing and sites: https://www.voltagepark.com/pricing , https://voltagepark.com/infrastructure
- Reserved against on-demand: https://northflank.com/blog/on-demand-vs-reserved-gpus
- AWS data transfer prices: https://aws.amazon.com/s3/pricing/
- Fine-tuning memory (QLoRA): https://arxiv.org/abs/2305.14314

Not checked by us: the papers' own accuracy claims, and any number here not marked *read*.
