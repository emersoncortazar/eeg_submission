# Where every number comes from

Keep this current. Judges will ask. Every value on the live site is one of four kinds.

| Kind | What | Status |
|---|---|---|
| measured | Each machine's chip, memory and operating system | Found on the machine by the agent. Anything not found is shown as unknown. |
| measured | Whether a machine is connected | A heartbeat every 5 seconds. No heartbeat for 20 seconds and it is off the board. |
| measured | Speeds | **None yet.** The agent's self-test is not built, so no speed is shown anywhere. |
| published | GPU memory sizes and list prices in `data/chips.json` | From Lightning's public price list as recorded in the team plan, read December 11, 2026. **The source link for each row is still missing** (`needs_source`). Memory speed and calculating speed are left empty until looked up. B200 has no public price and shows "price on request". |
| calculated | Memory a model and its users need | `api/matcher/memory.py`. Six tests from the plan pass. Not yet shown in the product, because the matcher is not built. |
| calculated | What will be free in the coming periods | `api/plan/forecast.py`, from registered deals and each one's chance of closing (0.5 when registered, 0.7 when approved; both are settings we chose). |
| entered | Partners, what they may sell, deals | Typed in by people using the tool. The database starts empty. |

## What is not built

- Working out the options (`POST /match`), for our machines and for Lightning's price list.
- The agent's speed test, running a job, and "Try it".
- Reading pasted text with a language model. The five questions are the only input that reaches the server.
- Price to win, spreadsheet import, the update feed.

## Things to say plainly

- Laptops are not data center GPUs. Nothing measured on them is claimed for one.
- We have not loaded Lightning's fleet and do not say we have. The Lightning view is sizing and list price only.
- Access control is prototype-level: a partner link is a random token, and the desk is behind one shared passcode. If `DESK_PASSCODE` is not set, the desk is open.
- 70% of a laptop's memory being usable by a model is an assumption (`LAPTOP_USABLE_MEMORY`).
- Stub responses in `web/src/stubs/` are for development only. A production build fails if they are switched on, and they are not included in a build.
