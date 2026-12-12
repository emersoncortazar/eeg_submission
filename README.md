# Vitals

**A live board of real machines for selling GPUs without selling the same one twice.**

Lightning AI sells GPU time through its own sellers and through partners. Today the two can't see what each other has
promised, so a GPU can be sold twice, or a customer is put on the wrong one. Vitals fixes both:

- it shows what is **really free**, machine by machine, and holds a machine the moment a deal is registered;
- it **matches** a customer's workload to the GPU they need, from what is free and that partner's to sell;
- once the desk approves, the job **runs for real** on that machine.

Built at EEG/HACK, December 11 to 13, 2026, by Tin (matcher), Sacha (capacity, deals, job queue, desk) and Emerson
(web app, agent, plan).

**Nothing in it is invented.** The database starts empty. This weekend the fleet is our own laptops, each running a small
agent; at Lightning it would be the real fleet, loaded through the same routes. Every number on screen is measured,
published with a source, calculated by a shown formula, or typed in by a person ([docs/honest.md](docs/honest.md)).

Judges: [docs/judges.md](docs/judges.md) answers the ten questions we expect. Site: https://vitals-eeg.netlify.app

## How it fits together

```mermaid
flowchart LR
  subgraph People
    P[Partner<br/>private link]
    D[Lightning desk<br/>passcode]
  end
  subgraph Web["Web app (React, web/)"]
    M[Match]
    DK[Desk]
    B[Board and Plan]
  end
  subgraph Server["Server (FastAPI + SQLite, api/)"]
    MA[matcher/<br/>which GPU fits]
    CA[capacity/<br/>what is free, deals, holds]
    JQ[agents/<br/>job queue and dispatch]
    MK[market/<br/>prices and specs]
  end
  subgraph Machines
    L1[Laptop with agent<br/>tools/agent.py + Ollama]
    L2[Laptop in a browser tab<br/>WebLLM]
  end
  SRC[(Azure price feed<br/>Wikipedia via String)]

  P --> M --> MA --> CA
  D --> DK --> CA
  B --> CA
  CA -- approve --> JQ
  L1 -- register, heartbeat, take jobs --> JQ
  L2 -- register, heartbeat, take jobs --> JQ
  MK --> SRC
```

A deal's life: the partner describes the workload, the matcher offers machines that fit, the partner registers one (it
is **held** for a few minutes), the desk **approves**, the server queues a `serve` job, the machine loads the model,
"Try it" gets a real answer, and **release** unloads it. Machines only ever dial out to the server, and they only accept
five job kinds (`serve`, `try`, `stop`, `train`, `answer`). A job can never carry code or a command, which is what makes
it safe for strangers' laptops to join.

## Run it

By hand:

```
python -m venv .venv
.venv/bin/pip install -r requirements.txt          # Windows: .venv\Scripts\pip
cp .env.example .env                               # set DESK_PASSCODE and JOIN_CODE
cd web && npm install && npm run build && cd ..
.venv/bin/python -m uvicorn api.main:app --port 8000
```

Open http://localhost:8000 (the server also serves the built web app; try `/health`). For screen work,
`./start.sh` runs the server with reload and the web app at http://localhost:5173 together.

## Add a machine

```
python tools/agent.py --server http://localhost:8000 --code <JOIN_CODE> --name "My laptop"
```

It finds the machine's chip and memory, registers, tests its own speed on the models it has, and sends a heartbeat
every 5 seconds. Or open `/join` on the site and add the laptop from a browser tab, with nothing installed.

## Settings

All in `.env` (see `.env.example`). The important ones: `DESK_PASSCODE`, `JOIN_CODE`, `ALLOWED_ORIGINS` (the site's
address), `STRING_API_KEY` (GPU specs; without it the free daily allowance runs out), `OPEN_VIEW` and `OPEN_RENT`
(let visitors look or rent without the passcode), `PERIOD_MINUTES` and `HOLD_MINUTES` (10 and 5 here; a week and
48 hours at a real cloud). Never commit `.env`, a database file or a key.

## Tests

```
.venv/bin/python -m pytest api/tests
```

## Where things are

| | |
|---|---|
| `api/matcher/` | Tin: which GPU a workload needs, options and prices |
| `api/capacity/` | Sacha: what is free by shape, partners, deals, holds, spreadsheet import, update feed |
| `api/agents/` | Sacha and Emerson: machines joining, the job queue, dispatch, renting a computer |
| `api/market/` | GPU prices (Azure) and specs (Wikipedia through String), each with its source |
| `web/` | Emerson: the screens; every label is in `web/src/words.ts` |
| `tools/agent.py` | the agent a laptop runs |
| `docs/api.md` | the contract between the web app and the server |
| `docs/honest.md` | where every number comes from, and what is not built |
| `docs/CATCH_UP.md` | how the project changed during the weekend; read it first if you're joining |
