# Vitals

Vitals lets a Lightning partner work out which GPUs their customer needs, see only what is
free and theirs to sell, and register the deal with a hold, while Lightning's partner team
approves it and sees what will be free in the weeks ahead.

Built at EEG/HACK, December 11 to 13, 2026. All inventory, partners and deals are sample data.

## Run it

```
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # macOS or Linux: .venv/bin/pip
cd web && npm install && cd ..
cp .env.example .env
./start.sh
```

Server: http://localhost:8000 (try `/health`). Web app: http://localhost:5173.

`web/.env.local` decides where the web app gets its data. `VITE_USE_FAKE=true` uses the
files in `web/src/fake/`. Set it to `false` to call the server at `VITE_API_URL`.

## Tests

```
.venv/Scripts/python -m pytest api/tests
```

## Where things are

- `docs/api.md` is the contract between the web app and the server. Change it in the same commit as any change to a request.
- `docs/demo.md` is the one story every screen uses.
- `docs/honest.md` lists what is real, calculated, measured and sample.
