# The requests (the contract)

Three people build against this file. If a request or response changes, change this file in the same commit and say so in the team chat.

## Differences from the plan, as built so far

Read these first. Each is something the plan did not settle, or a route that is not built yet.

- **POST /agents/register** takes one more field, `join_code`. When the server has `JOIN_CODE` set, a wrong or missing code is refused with `403 bad_join_code`.
- **POST /agents/register** accepts `via: "browser"`. After testing its model the tab registers the model with the current `X-Agent-Token` header to keep its measurements for machine quotes. A new registration without that token must run fresh tests before text rentals. Historical rows are kept. A tab without a model can run the training exercise.
- **GET /join-info** (desk) is new: `{ "join_code": "..." }`, for making the join link.
- **The server serves the built web app** from its own address when `web/dist` exists. A GET that asks for `text/html` gets the app; anything else gets data, so `/plan` is both a page and a request.
- **The built-in training task.** `POST /machines/{id}/train` `{ "seconds": 30 }` (desk, 5 to 300) starts it on one machine and answers `{ "job_id", "status": "queued" }`, or `409 busy` with `earliest` if the machine is taken. `POST /machines/{id}/stop` (desk) stops it. The machine gets `{ "id", "kind": "train", "seconds" }` from `/agents/jobs/next` and reports `running`, then `stopped` with `steps_per_s` and a `note`. A `stop` job now also stops a train job. The task itself is written in `tools/agent.py` and in the join page; the server sends only a length.
- **`/capacity` cells** carry `task`: GPUs taken by a running task. Something that has already ended no longer counts, even inside the current period.
- **`/machines` rows** carry `jobs` (serve and train jobs still open) and `last_training`.
- **Heartbeat status** may also be `training`.
- **A browser tab can serve a model.** After its one-click download and speed test, the join page registers again with `models_available: ["qwen2.5:0.5b"]` and posts its measurements. From then on the machine is offered like any other (`serves: true` on its `/capacity` row), takes `serve`, `try` and `stop` jobs, and answers in the tab. A browser machine with no model is still never offered.
- **Machine quotes** use `POST /rent/quote` followed by `POST /rent/start`. See section 8.2c for eligibility and pricing. The original unquoted `POST /rent` still accepts the existing answer and training requests.
- **Open for viewing.** With `OPEN_VIEW=1`, `GET /machines`, `/jobs`, `/recommend`, `/capacity` and `/plan` need no passcode, and `/plan` gives visitors one total in place of partner names. Everything that changes something, and partners and deals, still needs it. `GET /status` carries `open_view` and `join_code_needed`, and `recommend_ready`, set by `READY` in `api/matcher/routes.py`. `GET /models` (open) lists the models that can be asked for. `POST /match` with `fleet: "lightning_list"` needs no partner token; `ours` does. An empty `JOIN_CODE` lets anyone join.
- **Reading a chat message** (`api/matcher/reader.py`). `POST /read` (open) `{ "text", "need"?: { kind?, model_id?, users?, feel? }, "asking"?: "kind" | "model_id" | "users" | "feel" }` has Claude fill the recommendation form from one typed message and answers `{ "fields": { kind?, model_id?, users?, feel? }, "say": string | null }`. Only fields the message settles are returned, and only values the form can hold. `say` is a short sentence for the person. The model never returns a GPU, a count or a price; `POST /match` does that. 503 `llm_off` with no `LLM_API_KEY`, 502 `llm_failed` when the model does not answer (with `why`, the provider's own error, for whoever is fixing it), 400 `too_long` over 600 characters, 429 `busy` over 40 reads a minute. On any failure the web app reads the message by its own fixed rules (`web/src/ask.ts`). `GET /status` carries `reads_with_model`.
- **GPU prices and specs** (`api/market/`). `GET /prices` (open) returns `{ "prices": [{ "gpu", "provider", "price_per_hour", "source_url", "read_at", "note"? }], "specs": [{ "gpu", "field": "memory_gb" | "mem_bandwidth_gbps" | "compute_tflops", "value", "source_url", "read_at" }], "last_read" }`. `gpu` is a chip id such as `L40S`; the price is US dollars for one GPU for one hour; Lightning's provider name is `Lightning`. `POST /prices/refresh` (desk) checks the sources listed under `read` in `data/string_sources.json` (Azure prices and Wikipedia specs). Lightning list rates are entered manually. A quick refresh returns 200 with the same fields plus `problems`, one sentence per failed source. A slower refresh returns 202 with the saved rows and `"refreshing": true`. Poll `GET /prices` until that flag disappears. The final response includes `problems` if any source failed and keeps the last good rows for that source. A repeat POST joins the active read. After a successful read the usual one-minute limit applies (429). The active job and its status are local to one server process. `POST /prices/look` (desk) `{ "gpu": "H100" }` opens Azure's price page in String's cloud browser and answers `{ gpu, provider, size, price_per_hour, row_text, note, source_url, read_at, screenshot_png }` (base64 PNG of the row), or 502 `look_failed` with a sentence. Needs `STRING_API_KEY` and `pip install playwright`; nothing is saved.
- **`GET /recommend?feel=any|relaxed|normal|fast`** (desk) lists every connected machine for a question: `verdict` (`best`, `could`, `busy`, `no`), `reason` in plain words, specs, `live`, `needs_gb`, `free_gb`, tested speed. It sends nothing. The choice is the dispatcher's own `choose()`. `live.runs_on` is `gpu` or `processor`.
- **A sent job moves when its machine leaves.** If the machine goes quiet, says `leaving`, or registers again in the middle, the job goes back in line for another machine, three tries in all. A task the desk started on one chosen machine does not move.
- **Sending a job to the data center.** `POST /jobs` (desk) takes `{ "kind": "answer", "prompt", "feel": "any" | "relaxed" | "normal" | "fast", "model_id"?, "copies"? }` or `{ "kind": "train", "seconds", "copies"? }` and answers `{ "job_ids": [...] }`. The dispatcher (`api/agents/dispatch.py`) chooses the machine: for a question, the slowest free machine that has a tested model and is fast enough; for training, a machine that cannot serve first. A job with no free machine has status `waiting` and no machine, and is placed when one frees up. A job one machine cannot run is tried on another, three machines at most. `GET /jobs` (desk) lists recent sent jobs with the machine, the reason it was chosen in plain words, and the result.
- **A fifth job kind, `answer`:** `{ "id", "kind": "answer", "model_id", "prompt" }`. The machine answers with a model it already has and reports `stopped` with `reply` and `tokens_per_s`.
- **GET /status** (open) is new. It feeds the "what is connected" line: `{ "machines_connected": 1, "published_chips": 7, "price_list_read": "2026-12-11", "period_minutes": 10, "hold_minutes": 5, "desk_locked": true }`.
- **A machine that joins through the agent is its own type.** Its chip id is `m<machine id>`, for example `m3`. That id is what goes in `chip` on `POST /deals`, in allocations, and in `chip_id` on measurements. Responses also carry the machine's name for display.
- **GET /capacity** rows also carry `machine_id`, `up` and `running`, and the response carries `period_minutes`. `site` holds the machine's name. `buffer` is 0 on machines that joined through the agent, and `ceil(BUFFER_PERCENT% of owned) + BUFFER_EXTRA` on any other machine. `fragmented` is always 0 for now.
- **GET /deals** rows carry `chip_name` (the machine's name) next to `chip`. Only the desk gets `brought_by`, `partner`, `seller_name`, `chance` and `conflicts_with`.
- **GET /plan** rows also carry `up`, `idle` and `open_deals`. Numbers keep one decimal place, because half of one machine matters.
- **POST /measurements** from a machine (agent token) always records that machine as the chip and `measured` as the source, whatever the body says. From the desk it needs `source: "published"` and a `source_note`.
- **POST /match** accepts `form` or `parsed` for either fleet. `ours` needs a partner token. Each option includes `model_id`. For `lightning_list`, `available` is null because stock is unknown. Quotes cannot be registered. A 409 means no match or over budget. An unverified solve returns 503. `GET /price-to-win` still returns 501.
- **POST /deals from the desk takes an optional `partner_id`** (Added). The deal is then registered for that partner, exactly as if it came from the partner's link: it counts against the partner's allocation (`409 allocation` past it) and shows under the partner's name. An unknown id is `404 no_partner`. Without it the desk still sends `seller_name` for a seller who is not a partner.
- **POST /deals takes an optional `model_id`**. Match sends the selected option's `model_id` with the machine id. When the deal lands on a machine that joined through the agent, it must be one of that machine's `models_available`, otherwise `400 no_model`. **Approving** such a deal queues one `serve` job for that model. A deal with no `model_id` is approved without a job.
- **POST /deals/{id}/release** (desk, Added) gives the GPUs of an approved or signed deal back; its status becomes `released`. Decline, release, and the end of the deal's time stop the model: the agent gets `{ "id": <serve job id>, "kind": "stop" }` once, or, if the agent never picked the job up, the job just stops.
- **Jobs are handed out once each**, stops first, then questions, then models to load. A job on a machine with no heartbeat for 20 seconds becomes `failed` with note `machine went offline`.
- **GET /deals** rows carry `model_id` and `job` (`{ id, status, tokens_per_s, note, stopping }` or null). **GET /machines** rows carry `jobs`, the serve jobs still open on that machine.
- **POST /deals/{id}/try** also works from the desk. A partner can only try its own deals. It waits up to `TRY_TIMEOUT_S` (90) seconds: `409 not_running` before the model runs, `504 no_answer` if the machine does not answer in time.
- **Refusals from POST /deals** (`not_enough`, `down`) carry `alternative` too, in the same shape as on `/check`, plus `name` for display.
- **The agent understands a third job kind, `stop`**, which the plan does not have: `{ "job": { "id": 7, "kind": "stop" } }` unloads the model for serve job 7. See `docs/updates/for-sacha.md`.
- **An agent that registers again** (same name) has its open jobs marked `failed` with note `machine restarted`. Each approved or signed deal it was serving, still inside its time, gets a new `serve` job, so the model loads back by itself.
- **POST /measurements** accepts `ms_per_token: null` only with `source_note: "did not fit"` (the model would not load on that machine). Such a row is listed by `GET /measurements` but not counted in `per_chip` or in a machine's `measurements` count. A speed lookup must skip rows where `ms_per_token` is null.
- **POST /import** (desk, Added shape): the `.xlsx` file is the request body (`Content-Type: application/octet-stream`), not a form. Success: `{ "ok": true, "loaded": { "machines", "commitments", "deals", "partners" } }`. Any bad row: `400 bad_rows` with `errors: [{ sheet, row, reason, message }]` and nothing loaded. A new file replaces what the last one loaded; joined machines and deals made in the tool are kept (refused if one would no longer fit). Imported machines have `source: "import"`, `via: "import"`, a `site_id`, and the published chip id (`H100`) as `chip_id`. Arrivals count from their date. Commitments are placed machine by machine. Deals rows become `approved` deals placed like a hold, with their `chance`.
- **POST /events** (desk) `{ kind, payload }` returns `{ ok, id, text, last_updated }`. Kinds: `machines_arrived { site, chip, count, gpus_per_machine?, date? }`, `contract_started { customer, site, chip, count, start, end }` (409 if it does not fit), `contract_ended { contract_id, date? }`, `machine_down { machine_id }`, `machine_up { machine_id }`. A joined machine cannot be set down or up here (`409 joined_machine`); the server notes it in the feed by itself when its heartbeats stop or return. **GET /events?since=<id>** (desk, Added) returns `{ latest, events: [{ id, kind, text, at }] }`, newest first: a screen can poll it and reload when `latest` moves (E52).
- **Holds also expire on a timer** every `EXPIRY_SWEEP_S` seconds (60; 0 turns it off), not only when something is read.
- **GET /allocable** takes `shape` (1, 2, 4 or 8; default 1) and **POST /check** reads `shape` from the body; both count only whole groups of that size on one machine. Anything else is `400 bad_shape`.
- **`fragmented`** on `/capacity` cells: free GPUs on a machine that a request of `USUAL_SHAPE` (8, or the whole machine if smaller) cannot use. Always 0 on a one-GPU machine.
- **Partner and seller pools** (off unless `PARTNER_POOL_PERCENT` is set): partners together may hold that share of each chip, sellers the rest. A registration over its channel's share is `409 pool` with `left`. `/allocable` counts the caller's pool (the desk counts the sellers').
- **POST /deals** sent again by the same person with the same customer, chip, count, start and length within `DUPLICATE_WINDOW_S` (30 s), while still waiting, returns the first deal with `"duplicate": true` instead of holding twice. A desk action on a deal already in that state (approve on approved, and so on) returns 200 and changes nothing. An unknown action is `404 bad_action`.
- **Every error is `{ error, code }`**, including requests the server cannot read (`400 bad_request`, naming the field) and unknown addresses (`http_404`). FastAPI's own `{ detail }` shape is no longer returned.
- **GET /template.xlsx** (open, Added): the empty template, five sheets, header rows only.
- **DELETE /deals/{id}**, **DELETE /partners/{id}** and **DELETE /machines/{id}** (desk, Added) return `{ "ok": true }`. A deal can be removed once it is declined, expired or released; while it still holds a machine it is `409 still_open`. Removing a partner takes its link, what it may sell and its finished deals with it, and is `409 still_open` while one of its deals holds a machine. A machine can be removed once it has stopped sending heartbeats (`409 still_connected` before that) and no deal names it (`409 has_deals`); its speed tests and any partner's right to sell it go with it. The Desk shows a Remove button in each of those cases.
- **PUT /machines/{id}/price** (desk, Added) `{ "price_per_hour": 3.5 | null }`: the operator's USD rate per hour. Zero lists it free. Null excludes it from new quotes. The desk's optional cost and margin calculation stays in the browser.
- **POST /deals** spreads a deal over the machines of one site (fullest machines first), in groups of `shape` on one machine. `count` must be a multiple of `shape`. `/allocable` counts what one site can place. A joined machine is its own site.
- **POST /check** `alternative` is another machine type that is free for the same time, within the partner's allocation, or null. It adds `name` for display.
- **Not settled:** `POST /deals` takes one chip, but an option from `/match` can mix two. The partner can answer follow-up questions by editing the returned form and running it again. For the Lightning price list the web app sends the term as `periods` like everything else.

---

Base address from `VITE_API_URL`. All bodies are JSON. Partner-side requests carry `X-Partner-Token`. Desk-side requests carry `X-Desk-Passcode`. Errors return `{ "error": "<plain words>", "code": "<short_code>" }` with a 4xx status.

Every number that came from a calculation, a measurement or a publication is wrapped as `{ "value": 62, "unit": "%", "tag": "calculated" }` where `tag` is one of `measured`, `published`, `calculated`, `entered`. For brevity the examples below show bare numbers in places; the real responses wrap them.

### 8.1 Matcher (Tin)

**POST /match**

Send a manual `form` or a `parsed` object with the 14 fields from `api/matcher/parse.py`. On the partner Match page, only the Netlify parser receives the pasted text. The public Lightning page uses the separate four-field `/read` route. The matcher uses the same calculations for both paths. A date in the extraction starts at midnight UTC. The outer `start` and `periods` fill gaps in the extraction. The response includes the assumptions and up to two follow-up questions.

Invalid or incomplete extractions and text alone return HTTP 400 with `code: "need_form"` and `prefill`. The latter contains only the valid questionnaire fields among `kind`, `model_id`, `users_at_peak`, `feel`, `budget_per_month`, `start` and `periods`. Sending both a form and an extraction returns HTTP 400 with `bad_form`. The partner Netlify parser is still disconnected.

```json
// request for the partner's machines, or use "lightning_list" for public pricing
{ "fleet": "ours",
  "parsed": { /* the JSON the Netlify function returned */ },
  "start": "<time>", "periods": 6 }

// response
{
  "form": { "kind": "chat", "model_id": "open-8b", "bits": 16, "users_at_peak": 20,
            "input_tokens": 1000, "output_tokens": 250, "context_tokens": 4000,
            "ms_per_token": 100, "first_token_s": 2, "budget_per_month": null,
            "start": "<time>", "periods": 6 },
  "traffic": { "people": 20, "seconds_between_requests": 100, "spare_percent": 15, "requests_per_hour": 720 },
  "assumptions": [ "Each active user sends one request every 100 seconds.",
                   "GPUs are sized at 85% of capacity." ],
  "questions": [],
  "memory": { "model_gb": 19.2, "users_gb": 10.5, "total_gb": 29.7, "tag": "calculated" },
  "options": [
    { "label": "Recommended", "available": true,
      "gpus": [ { "chip": "L40S", "count": 1, "site": "Site 2", "fill_pct": 62 } ],
      "per_hour": 3.54, "per_month": 2549, "for_term": 15458,
      "ms_per_token": { "value": 41, "tag": "calculated" },
      "rests_on": "calculated, not yet measured",
      "reason": "An L40S is the cheapest chip that holds this model with room for 20 people at once.",
      "free_from": null },
    { "label": "Simplest", "available": true, "...": "same shape" },
    { "label": "Faster", "available": true, "...": "same shape" },
    { "label": "Best fit, not free", "available": false, "free_from": "2027-01-19", "...": "same shape" }
  ],
  "by_habit": { "gpus": [ { "chip": "H100", "count": 1 } ], "per_month": 3924,
                "note": "A common default: one chip type sized by memory alone." },
  "working": [ "model at 16-bit: 8 x 2 x 1.2 = 19.2 GB", "..." ]
}
```

Both fleets return `traffic` on success. `requests_per_hour` is the traffic itself: `people × 3600 / seconds_between_requests`. `seconds_between_requests` is 100: a median 93 seconds between a reply and the person's next message plus a median 7 for the reply, both measured in the ShareChat study. `spare_percent` is 15: GPUs are sized to run at 85% of what they can carry (`CAPACITY_USED`), so the sizing uses `requests_per_hour / 0.85`. Nothing is added to the traffic.

For `fleet="lightning_list"`, each option includes `evidence` with `kind`, `note` and, when a test contributed, `source_url`.
The kind is `published` only when every assigned request size used an exact test. With a larger test size,
an estimate from specifications, or both, it is `calculated`. The `working` lines list the selected test sizes,
precision, concurrency, timings and group rates. A GPU entry's `count` is the number of physical GPUs billed.
Its `shape` is the number needed together for one copy. Different shapes can have the same `chip_id`.
Prices sum the physical counts. Stock stays unknown and no reservation is made.

The numbers above show the shape of a response only. They are not data and must not be copied into the product. Real values come from the code, the machines and the published tables.

**GET /chips** returns the chip table. For catalog rates, `source_url` cites specifications. The optional `price_source_url` cites public pricing. A Studio-only rate has a null price URL and a `price_note`, also shown in the quote's `working` details.
**POST /chips** (desk) adds a chip: `{ id, name, memory_gb, mem_bandwidth_gbps, compute_tflops, price_per_hour, source_url }`.

**POST /profiles** (partner) `{ name, model_id, bits, input_tokens, output_tokens, context_tokens, ms_per_token, first_token_s }` returns `{ id }`.
**GET /profiles** (partner) returns that partner's profiles only.

**GET /price-to-win** (desk)
```json
{ "chips": [ { "chip": "A100", "current_price": 2.19, "price_to_win": 1.40, "difference": -0.79,
               "wins_today": false } ] }
```

**POST /measurements** `{ chip_id, model_id, input_tokens, output_tokens, batch, ms_per_token, first_token_s, requests_per_s, source, source_note }`
**GET /measurements** returns all, plus a count per chip.

### 8.2 Capacity, partners, deals (Sacha)

**POST /import** (desk) multipart file, or `{ "sheet_url": "..." }`. Returns `{ "loaded": {"inventory": 12, ...} }` or `{ "errors": [ {"sheet": "Commitments", "row": 14, "reason": "..."} ] }`.

**GET /capacity?from=<time>&periods=12** (desk)
```json
{ "last_updated": "2026-12-12T15:04:00Z",
  "rows": [ { "site": "Site 2", "chip": "L40S",
              "periods": [ { "period": "<start time>", "owned": 800, "sold": 640, "held": 16,
                           "down": 8, "buffer": 16, "free": 120, "fragmented": 6 } ] } ] }
```

**GET /allocable?start=<time>&periods=6&shape=1** (partner token, or desk for all)
```json
{ "last_updated": "...", "chips": [ { "chip": "L40S", "can_offer": 96, "best_site": "Site 2" },
                                    { "chip": "H200", "can_offer": 0, "free_from": "2027-01-19" } ] }
```

**GET /partner/{token}/capacity** same as allocable for the default window, counts only.

**POST /check** `{ chip, count, shape, start, periods }` returns `{ "ok": false, "site": null, "earliest": "2027-01-19", "alternative": { "chip": "H100", "count": 2, "site": "Site 4" } }`.

**POST /partners** (desk) `{ name, kind, allocations: [ {chip, max_gpus} ] }` returns `{ id, token, link }`.
**GET /partners** (desk) list with allocations and how much of each is used.
**PUT /partners/{id}/allocations** (desk).

**POST /deals** (partner or desk)
```json
// request
{ "end_customer": "Example Insurance", "chip": "L40S", "count": 1, "shape": 1,
  "start": "<time>", "periods": 6, "seller_name": null }
// success
{ "deal_id": 41, "status": "requested", "hold": { "expires_at": "2026-12-14T15:04:00Z", "site": "Site 2" },
  "message": "Held for 5 minutes. The desk will confirm." }
// refusal
{ "error": "Only 0 L40S are free that week inside your allocation. 8 are free from January 19.",
  "code": "not_enough", "earliest": "2027-01-19" }
```

**GET /deals** partner token: own deals only. Desk: all, with `conflict` and, for conflicts, `conflicts_with: [deal ids]`.
**POST /deals/{id}/approve**, **POST /deals/{id}/decline**, **POST /deals/{id}/extend**, **POST /deals/{id}/sign**, **POST /deals/{id}/release** (desk).

**POST /events** (desk) `{ kind, payload }` returns `{ "ok": true, "last_updated": "..." }`.

### 8.2b Real machines (Sacha serves, Emerson's agent calls)

**POST /agents/register**
```json
// request
{ "name": "Tin's machine", "os": "<detected>", "chip": "<detected>", "memory_gb": 0.0,
  "has_nvidia": false, "models_available": ["<names on the agent's fixed list that are downloaded>"],
  "specs": { "processor": "<detected>", "cores": 0, "graphics": "<detected>", "memory_about_gb": 0 } }   // each one left out if not found
// response
{ "machine_id": 3, "agent_token": "<random>" }
```

**POST /agents/heartbeat** (header `X-Agent-Token`) `{ "status": "idle" | "testing" | "loading" | "running" | "leaving", "job_id": null, "tokens_per_s": null }` returns `{ "ok": true }`. A machine with no heartbeat for 20 seconds is marked down.
`specs.memory_about_gb` comes only from a browser: a rounded figure with an upper limit. It is shown as an estimate and must not be used to decide what fits; `memory_gb` stays null.
The heartbeat may also carry `live`, every field optional: `processor_pct`, `memory_pct`, `gpu_pct`, `gpu_memory_pct`, `gpu_temp_c`; while training `steps_per_s` (over about the last second), `seconds_done`, `seconds_total`, `error`; and `model`, the model behind `tokens_per_s`. Unknown fields and impossible values are dropped.

**GET /agents/jobs/next** (agent token) returns `{ "job": null }` or `{ "job": { "id": 7, "kind": "serve" | "try", "model_id": "<from the fixed list>", "prompt": "<only for try>" } }`, or a stop: `{ "job": { "id": <serve job id>, "kind": "stop" } }`.

**POST /agents/jobs/{id}/status** (agent token) `{ "status": "loading" | "running" | "stopped" | "failed", "tokens_per_s": 0.0, "reply": "<only for try>", "note": "" }`.

**GET /machines** (desk) every connected machine: name, chip, memory, up or down, last seen, what it is running, live speed, measurements count, operator price if typed. Also `specs`, `live` (empty when the machine is not connected) and `tested`, `{ "<model>": tokens a second }` from its own latest speed test on the short request.

**POST /deals/{id}/try** (partner) `{ "prompt": "<one line>" }` returns `{ "reply": "...", "tokens_per_s": { "value": 0.0, "tag": "measured" } }` once the agent has answered.

### 8.2c Machine rentals

`POST /rent/quote` and `POST /rent/start` require desk access unless `OPEN_RENT=1`. The demo never collects payment.

1. Preview with `{ "kind": "answer", "model_id": null, "feel": "any", "sample": "short" }` or `{ "kind": "train", "seconds": 10 }`. The answer fields after kind are optional. A named model must be available. Speed can be any, relaxed, normal or fast. The speed limits in milliseconds per token come from `limits_ms`. A summary requests the long test. Training takes 5 to 60 seconds. Preview needs no prompt, queues nothing and holds no machine.
2. The response contains `best` (null or `{name, chip, model_id, tokens_per_s, test, quote}`), up to three `alternatives` with name, model and hourly rate, tested `models`, `minutes`, `idle_seconds`, `limits_ms` and `counts`. Missing counts are zero. Categories are available, busy, loaded, untested, slow and unpriced. Each quote contains `machine_id, model_id, kind, seconds, feel, sample, minutes, price_per_hour, revision`. Preserve these fields unchanged. The revision binds the terms to this registration.
3. Start with the returned `quote`, optional boolean `allow_switch` (default false), and either `kind: "answer"` with a nonempty `prompt` or `kind: "train"` with the quoted `seconds`. The server checks the offer and holds the machine in one transaction. A substitution requires explicit consent, the same model and constraints, and an equal or lower rate. A changed or unavailable offer returns `409 quote_changed` if no permitted match remains. Request a fresh quote before retrying. Missing or malformed terms can return `400 bad_quote`.
4. The response is the rental. Its private token authorizes `GET /rent/{token}`, `POST /rent/{token}/jobs` and `POST /rent/{token}/return`. Responses include `token, machine, reason, note, started_at, ends_at, ended, ended_at, quote, jobs`. The quote is the actual accepted rate and model. The end time is null while open. The session expires after `RENT_MINUTES` (default 10) or `RENT_IDLE_S` (180 seconds) idle. A second job requires the first to finish. Changing kind or model or exceeding the remaining time returns 409. A failed job or lost machine ends the quoted session without replaying private text.
5. For older clients `POST /rent` with no quote keeps the original speed-first selection and retry behavior. The result has a null quote. Supplying a quote there invokes the same checks as `/rent/start`. New clients use the dedicated start endpoint so an old server cannot ignore quoted terms.

### 8.3 Plan (Emerson)

**GET /plan?periods=12** (desk)
```json
{ "last_updated": "...",
  "chips": [ { "chip": "H200",
               "periods": [ { "period": "<start time>", "expected_free": 212, "low": 150, "high": 260, "arrivals": 0 } ],
               "sell_out_week": "<start time of the first period with nothing free>" } ],
  "push": [ { "chip": "A100", "why": "About 900 expected idle through March." } ],
  "stop_promising": [ { "chip": "H200", "why": "Expected to sell out the week of February 8." } ],
  "by_partner": [ { "partner": "<name entered on the desk>", "open_gpus": 128, "expected_gpus": 77 } ] }
```

**GET /calibration** `{ "chips": [ { "chip": "T4", "factor": 0.82, "measurements": 9 } ] }`

### 8.4 Netlify function

**POST /.netlify/functions/parse** `{ "text": "..." }` returns the JSON described in 6.9, or `{ "error": "..." }`. The web app passes the result to `POST /match` as `parsed`.
