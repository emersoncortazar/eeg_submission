# Measurements

Every measurement comes from a machine's own speed test (`tools/agent.py`) and is stored by the
server with its date. This file records the conditions, so a number can be traced.

## How a speed is measured

- Served by Ollama on the machine itself.
- One warm-up request, discarded. Then three requests at each of two sizes. The median is reported.
- Each request starts with a different line, so the prompt is never read from Ollama's cache.
- One request after another. No batching, so these say nothing about many users at once.
- "Seconds until the answer starts" is the time Ollama reports for reading the prompt, with the model already loaded.
- Token counts are the ones Ollama reports. The model may stop before the limit (32 and 128 tokens).

## December 12, 2026, about 11:02am New York time

- **Machine:** Emerson's laptop. Snapdragon X 10-core X1P64100, 16.8 GB memory, Windows 11.
- **Software:** Ollama 0.40.22. Model `llama3.2:1b` (1.2 billion parameters, 8-bit, 1.32 GB download).
- **Run from a local development server, so these rows are not in the live database.** They will be measured again when the agent joins the deployed server.

| Request | Prompt tokens | Answer tokens | Time for each token | Until the answer starts | Tokens a second |
|---|---|---|---|---|---|
| Short | 38 | 14 | 13.42 ms | 0.10 s | 74.5 |
| Long | 701 | 50 | 16.41 ms | 3.20 s | 60.9 |

## December 12, 2026, about 1:20pm New York time: a model served from a browser tab

- **Machine:** the same laptop (Snapdragon X, Adreno X1-85 graphics), joined from a browser tab in the Claude desktop app's built-in browser (Chromium).
- **Software:** WebLLM 0.2.89 on WebGPU. Model Qwen2.5 0.5B Instruct, 4-bit. Nothing installed.
- **Same test as above:** a warm-up, then three requests at each of two sizes; the median of each.
- These rows are in the live database, under the machine "Emerson's browser tab".

| Request | Tokens a second |
|---|---|
| Short | 36.3 |
| Long | 25.8 |
| One "Try it" question through an approved deal | 33.8 |

This is a different model, at different precision, in different software from the Ollama rows above. Do not compare the two.

## Our own GPU load test: Llama 3.1 8B on one L4, December 12, 2026

The rows are in `data/measured.json`. This is how they were made, so each can be traced.

- **Machine:** a Lightning AI Studio with one L4 (24 GB), rented by Emerson.
- **Serving software:** vLLM 0.35.0, `vllm serve unsloth/Meta-Llama-3.1-8B-Instruct --max-model-len 8192`. The model loaded at full size (bfloat16), 14.96 GiB.
- **Test:** `tools/bench_gpu.py`. A fixed request sent from 1, 2, 4 ... 256 people at once, 45 seconds a step (40 for the second size). Every reply is forced to the full length. First-token time and time for each later token are medians over the requests in the step; tokens a second is everything the GPU wrote divided by the step's length.
- **Sizes:** 1,000 tokens in and 250 out (the server counted 1,001), then 200 in and 200 out (counted 201). Later the same evening, on the same machine and server: 500 in and 125 out, and 2,000 in and 500 out, 30 seconds a step. With 2,000 in and 500 out, 64 at once gave 669 tokens a second at 94 ms a token; 128 at once went past 100 ms.
- **Result:** no request failed at any step. With 1,000 in and 250 out, 64 at once gave 748 tokens a second at 82 ms a token and 0.92 s to the first; 128 at once gave 1,072 at 106 ms; 256 gave 1,182 at 153 ms and 2.8 s.
- **Limits:** one run, one machine, one evening. The numbers were read off the test's printout on screen, not copied from its file. The first server that was started hung before loading the model; the test ran against a second copy on the same machine.
