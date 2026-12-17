# Deploying ClauseWake

ClauseWake has two parts:

- **The app** (`service.py` in Docker): showcase page, live analysis of PDF links, PDF uploads. Analyses run as background jobs that can take 1 to 7 minutes and accept uploads up to 150 MB, so it needs a host that runs a long-lived container.
- **The showcase** (`showcase.html`): saved results. It can be hosted as a static page anywhere; its live box then calls the app.

Vercel Functions stop after 300 seconds on the Hobby plan and accept request bodies up to 4.5 MB, so Vercel can host the static showcase but cannot run the app itself.

## 1. The app on Railway

The live deployment runs on Railway from `Dockerfile` at `https://clausewake.up.railway.app` (health check: `https://clausewake.up.railway.app/healthz`).

```sh
npx -y @railway/cli login
npx -y @railway/cli init --name clausewake
npx -y @railway/cli add --service web
npx -y @railway/cli up --service web
npx -y @railway/cli variable set SUBQ_API_KEY=... --service web
npx -y @railway/cli domain --service web
```

Alternatively, connect the GitHub repository in the Railway dashboard, add `SUBQ_API_KEY` under **Variables**, and generate or rename the public domain under **Settings → Networking**. Enable **App Sleeping** under **Settings** to conserve trial/free credits when idle; its in-memory result cache is lost on restart, so the first analysis after a restart takes a few minutes.

Other container hosts work with the same `Dockerfile`, because the app listens on `$PORT`: Fly.io, Google Cloud Run (32 MB request body limit), Render (requires a payment method even on the free tier), and Hugging Face Docker Spaces (requires a PRO subscription as of December 2026; `sh deploy/build.sh` still builds `dist/hf-space/` for it).

## 2. Optional: the showcase on Vercel

```sh
sh deploy/build.sh https://clausewake.up.railway.app
cd dist/vercel && npx vercel deploy --prod
```

You can also drag `dist/vercel/` into a new Vercel project. The page is static. Its **Try it** box sends links and uploads to the backend, which allows cross-origin requests on `/analyze`, `/analyze-files` and `/jobs/<id>`.

## Guard rails the app enforces

- Downloads: http(s) only, public addresses only (checked again on every redirect), and files must begin with `%PDF`.
- Limits: 60 MB per file, 150 MB per job, 2,500 pages, 10 files.
- Load: one analysis at a time, at most two queued, a 30-second cooldown per visitor, and identical inputs served from cache.

Rotate the SubQ key after judging. Once the key is removed, the showcase and saved results still work, and the live box reports that live analysis is not configured.
