# Where things run

Written December 12, 2026. Update it when any of this changes.

| Part | Where | Notes |
|---|---|---|
| Web app | Netlify, project `vitals-eeg`, https://vitals-eeg.netlify.app | Reconnected to GitHub on December 13 (Sacha): a push to `scaffold/first-hour` should build it. The Netlify build needs `VITE_API_URL=https://vitals-api-o9uq.onrender.com` in its environment variables. |
| Language-model function | Netlify, with the web app | Deployed, but it answers "not set up" until a provider and key are chosen. |
| Server | Render, service `vitals-api`, https://vitals-api-o9uq.onrender.com | Since the evening of December 12. Free plan: it sleeps after about 15 minutes with no requests, and the next request then waits up to a minute. A connected machine's heartbeat keeps it awake. |
| Database | One file on the Render server | Not committed. **Wiped on every deploy**, so partners, deals and prices start empty; machines come back by themselves. Press "Check prices now" after a deploy. |

Emerson's machine no longer runs the server. The old tunnel address is retired; a machine still pointed at it must join again from the site.

## Access

Netlify's team-login protection was turned off for this project on December 12, so the site is public.
There is no desk passcode and no join code: `DESK_PASSCODE` and `JOIN_CODE` are empty on Render. The site comes down after the hackathon.

## Deploying the web app again

The web app must be built with the server's public address, then deployed without Netlify building it again
(a Netlify build would not know that address).

```
cd web
VITE_API_URL=https://vitals-api-o9uq.onrender.com npx vite build --outDir dist-netlify
cd ..
netlify deploy --prod --no-build --dir web/dist-netlify --functions web/netlify/functions
```

The server must list the site in `ALLOWED_ORIGINS` (set in Render's dashboard), or the browser blocks every request.

## Not done

- **The chat's language model.** `LLM_API_KEY` on Render is an Anthropic key whose account has no credit, so `POST /read` fails and the chat reads by fixed rules. Add credit and it works with no deploy.
- **The Netlify skills and MCP server** that `netlify init` offers to install were left out. They change the agent's own configuration.
