# Where things run

Written December 12, 2026. Update it when any of this changes.

| Part | Where | Notes |
|---|---|---|
| Web app | Netlify, project `vitals-eeg`, https://vitals-eeg.netlify.app | Deployed by hand from a laptop, not from GitHub. |
| Language-model function | Netlify, with the web app | Deployed, but it answers "not set up" until a provider and key are chosen. |
| Server | Emerson's laptop, reached through a public tunnel | The address and the join code are in the team chat, not in this repo. If that laptop sleeps, every machine drops off. |
| Database | One file beside the server | Not committed. |

## Access

Netlify's team-login protection was on for this project when it was created, so every visitor got a Netlify login page. It was turned off for this one project on December 12 so the site is public. The Desk, Board and Plan are still behind the desk passcode, and joining still needs the join code.

## Deploying the web app again

The web app must be built with the server's public address, then deployed without Netlify building it again
(a Netlify build would not know that address).

```
cd web
VITE_API_URL=<the server's public address> npx vite build --outDir dist-netlify
cd ..
netlify deploy --prod --no-build --dir web/dist-netlify --functions web/netlify/functions
```

The server must list the site in `ALLOWED_ORIGINS` in `.env`, or the browser blocks every request.

## Not done

- **Deploy on push.** `netlify init` in a terminal connects the GitHub repo. Until then, pushing does not update the site.
- **A hosted server.** `render.yaml` is ready but untried.
- **The Netlify skills and MCP server** that `netlify init` offers to install were left out. They change the agent's own configuration.
