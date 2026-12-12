# Vitals

Vitals lets a Lightning partner work out which GPUs their customer needs, see only what is
free and theirs to sell, and register the deal with a hold, while Lightning's partner team
approves it and sees what will be free in the weeks ahead.

Built at EEG/HACK, December 11 to 13, 2026. Nothing in it is invented: the fleet is real machines running the agent, and the database starts empty.

**New here, or back after a few hours? Read [docs/CATCH_UP.md](docs/CATCH_UP.md) first.**

## Run it

```
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # macOS or Linux: .venv/bin/pip
cd web && npm install && cd ..
cp .env.example .env
./start.sh
```

Server: http://localhost:8000 (try `/health`). Web app: http://localhost:5173.

## Add a machine

```
python tools/agent.py --server http://localhost:8000 --name "My laptop"
```

It finds the machine's chip and memory, registers, and sends a heartbeat every 5 seconds. It appears on the Board and under Desk, Machines. Ctrl-C takes it off.

## Stubs

`web/src/stubs/` holds stub responses for building a screen before its route exists. They are off by default. Set `VITE_USE_STUBS=true` in `web/.env.local` to use them under `npm run dev`. A production build fails if that is set.

## Tests

```
.venv/Scripts/python -m pytest api/tests
```

## Where things are

- `docs/api.md` is the contract between the web app and the server. Change it in the same commit as any change to a request.
- `docs/demo.md` is how the demo runs with nothing invented.
- `docs/honest.md` lists where every number comes from, and what is not built.
