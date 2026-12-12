# The requests (the contract)

Three people build against this file. If a request or response changes, change this file in the same commit and say so in the team chat.

Base address from `VITE_API_URL`. All bodies are JSON. Partner-side requests carry `X-Partner-Token`. Desk-side requests carry `X-Desk-Passcode`. Errors return `{ "error": "<plain words>", "code": "<short_code>" }` with a 4xx status.

Every number that came from a calculation, a measurement or a publication is wrapped as `{ "value": 62, "unit": "%", "tag": "calculated" }` where `tag` is one of `calculated`, `measured`, `published`, `sample`. For brevity the examples below show bare numbers in places; the real responses wrap them.

### 8.1 Matcher (Tin)

**POST /match**
```json
// request: one of text, form, or profile
{ "text": "Hi, our client is a 5,000 person insurance company ...",
  "form": null,
  "profile_id": null,
  "parsed": { /* the JSON the Netlify function returned, if text was used */ },
  "start": "2027-01-11", "weeks": 26 }

// response
{
  "form": { "kind": "chat", "model_id": "open-8b", "bits": 16, "users_at_peak": 20,
            "input_tokens": 1000, "output_tokens": 250, "context_tokens": 4000,
            "ms_per_token": 100, "first_token_s": 2, "budget_per_month": null,
            "start": "2027-01-11", "weeks": 26 },
  "assumptions": [ "Each active user sends one request every 30 seconds.",
                   "Added 30% headroom for the busiest time." ],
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
The numbers above show the shape only. Real values come from the code.

**GET /chips** returns the chip table, each value with its source link and date.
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

**GET /capacity?from=2027-01-04&weeks=12** (desk)
```json
{ "last_updated": "2026-12-12T15:04:00Z", "is_sample": true,
  "rows": [ { "site": "Site 2", "chip": "L40S",
              "weeks": [ { "week": "2027-01-04", "owned": 800, "sold": 640, "held": 16,
                           "down": 8, "buffer": 16, "free": 120, "fragmented": 6 } ] } ] }
```

**GET /allocable?start=2027-01-11&weeks=26&shape=1** (partner token, or desk for all)
```json
{ "last_updated": "...", "chips": [ { "chip": "L40S", "can_offer": 96, "best_site": "Site 2" },
                                    { "chip": "H200", "can_offer": 0, "free_from": "2027-01-19" } ] }
```

**GET /partner/{token}/capacity** same as allocable for the default window, counts only.

**POST /check** `{ chip, count, shape, start, weeks }` returns `{ "ok": false, "site": null, "earliest": "2027-01-19", "alternative": { "chip": "H100", "count": 2, "site": "Site 4" } }`.

**POST /partners** (desk) `{ name, kind, allocations: [ {chip, max_gpus} ] }` returns `{ id, token, link }`.
**GET /partners** (desk) list with allocations and how much of each is used.
**PUT /partners/{id}/allocations** (desk).

**POST /deals** (partner or desk)
```json
// request
{ "end_customer": "Example Insurance", "chip": "L40S", "count": 1, "shape": 1,
  "start": "2027-01-11", "weeks": 26, "seller_name": null }
// success
{ "deal_id": 41, "status": "requested", "hold": { "expires_at": "2026-12-14T15:04:00Z", "site": "Site 2" },
  "message": "Held for 48 hours. Lightning's team will confirm." }
// refusal
{ "error": "Only 0 L40S are free that week inside your allocation. 8 are free from January 19.",
  "code": "not_enough", "earliest": "2027-01-19" }
```

**GET /deals** partner token: own deals only. Desk: all, with `conflict` and, for conflicts, `conflicts_with: [deal ids]`.
**POST /deals/{id}/approve**, **POST /deals/{id}/decline**, **POST /deals/{id}/extend**, **POST /deals/{id}/sign** (desk).

**POST /events** (desk) `{ kind, payload }` returns `{ "ok": true, "last_updated": "..." }`.

### 8.3 Plan (Emerson)

**GET /plan?weeks=12** (desk)
```json
{ "last_updated": "...", "is_sample": true,
  "chips": [ { "chip": "H200",
               "weeks": [ { "week": "2027-01-04", "expected_free": 212, "low": 150, "high": 260, "arrivals": 0 } ],
               "sell_out_week": "2027-02-08" } ],
  "push": [ { "chip": "A100", "why": "About 900 expected idle through March." } ],
  "stop_promising": [ { "chip": "H200", "why": "Expected to sell out the week of February 8." } ],
  "by_partner": [ { "partner": "Partner A (sample)", "open_gpus": 128, "expected_gpus": 77 } ] }
```

**GET /calibration** `{ "chips": [ { "chip": "T4", "factor": 0.82, "measurements": 9 } ] }`

### 8.4 Netlify function

**POST /.netlify/functions/parse** `{ "text": "..." }` returns the JSON described in 6.9, or `{ "error": "..." }`. The web app passes the result to `POST /match` as `parsed`.
