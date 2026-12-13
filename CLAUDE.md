# Instructions for an agent working in this repo

This file is loaded by Claude Code by itself. `AGENTS.md` is the same text for other tools.

**Before you write anything, read `docs/CATCH_UP.md`.** The project has changed several times in one day, and older
plan and handoff files are out of date. Then read your person's note in `docs/updates/` and the top of `docs/api.md`.

## What this is

Vitals: a live board of real machines for a hackathon (EEG/HACK, December 11 to 13, 2026). A machine joins, a partner
registers a deal that holds a machine, the desk approves it, and the job runs on that machine for real.
Three people own it: Tin (the matcher), Sacha (capacity, deals, the job queue, the desk, hosting), Emerson (the web
app, the agent, joining, the plan, the submission). Ask your person whose area a change is in before you make it.

## Rules that do not bend

1. **Nothing invented.** No generated inventory, partners, customers, deals, prices or speeds. No seed data: the
   database starts empty. Every value shown is measured, published with a source, calculated by a shown formula, or
   typed in by a real person. If a screen has nothing to show, it says what to connect. Test inputs belong only in tests.
2. **A machine never runs anything the server sends.** Jobs are `serve`, `try`, `stop`, `train` and `answer`, and nothing else.
   Never add a job that carries code, a command or a download address.
3. **The language model only fills a form.** It never produces a machine, a count, a price or a recommendation.
4. **One chat, and only one.** The recommendation at the top of the Lightning tab is a chat that fills four fields
   and then calls `POST /match` (Emerson's decision, December 12). Everywhere else: text boxes, forms, cards and tables.
5. **Plain words on screen.** Every label lives in `web/src/words.ts`. Say "GPU", say "people using it at the same
   moment". No formulas outside "Show the math". Every number has a unit and a tag.
6. **Never commit a secret:** `.env`, a database file, a key, the join code, the desk passcode.
7. **Never invent a hardware number.** Leave it empty and mark `needs_source`.
8. **Ask your person before anything that leaves the machine:** pushing to a shared branch, deploying, changing the
   Netlify site or the server's address, sending anything to Monica.
9. **Do not rebuild what was cut:** invented data, a simulator, pooling machines into one GPU, moving a running job
   between machines, a second chat box, the String, Whop and consumer tracks. Do not remove the recommendation chat.
10. **Say what you did not verify.** Do not report something as working unless you ran it.

## How to work here

- Branch `scaffold/first-hour`. There is no `main`. Pull before you start and before you push.
- Changes to another person's area go in a pull request, with a note in `docs/updates/for-<name>.md`.
- `python -m pytest api/tests` must pass before you push. Add a test with each route.
- A request or response change updates `docs/api.md` in the same commit.
- Keep `docs/honest.md` and `docs/STATUS.md` true when you change what works.

## Running it

```
pip install -r requirements.txt
python -m uvicorn api.main:app --port 8000          # reads .env from the repo root
cd web && npm install && npm run dev                # http://localhost:5173
python tools/agent.py --server http://localhost:8000 --code <JOIN_CODE> --name "My machine"
```

Things that have already bitten us:

- Each agent machine is its own type, with chip id `m<machine id>`.
- Any query joining `placements` to `deals` must match only `kind = 'hold'`: tasks and spreadsheet commitments are placements too.
- Work sent to the data center goes through `api/agents/dispatch.py`. `choose()` there is the placement rule; reuse it, do not write a second one.
- Use `can_serve(m)` to decide whether a machine can be offered. Do not test `via` yourself.
- A browser build with no `VITE_API_URL` talks to the server that served it. The Netlify build needs the server's
  public address baked in; see `docs/hosting.md`.
- Tests set their own `JOIN_CODE` and `DESK_PASSCODE` in `api/tests/conftest.py`. A test that registers a machine
  must send `join_code`.
