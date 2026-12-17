# Deploying ClauseWake

ClauseWake has two parts:

- **The app** (`service.py` in Docker): showcase page, live analysis of PDF links, PDF uploads. Analyses run as background jobs that can take 1 to 7 minutes and accept uploads up to 150 MB, so it needs a host that runs a long-lived container.
- **The showcase** (`showcase.html`): saved results. It can be hosted as a static page anywhere; its live box then calls the app.

Vercel Functions stop after 300 seconds on the Hobby plan and accept request bodies up to 4.5 MB, so Vercel can host the static showcase but cannot run the app itself.

## 1. The app on Hugging Face Spaces

As of December 2026, Docker Spaces on the free CPU tier need a Hugging Face PRO subscription; creating one on a free account returns HTTP 402. Static Spaces stay free and can host the showcase, as in step 2. On a free account, run the app on Render, Railway, Fly.io or Cloud Run instead.

```sh
sh deploy/build.sh
```

1. On huggingface.co, choose **New Space**. Name it `clausewake`, select the **Docker** SDK and the blank template, and keep the free CPU hardware.
2. Upload every file from `dist/hf-space/`, keeping the `sources/` folder, through **Files → Add file → Upload files**. Alternatively, clone the Space with git, copy the files in and push.
3. Under **Settings → Variables and secrets**, add the secret `SUBQ_API_KEY`.
4. The app is served at `https://<user>-clausewake.hf.space`. Check `https://<user>-clausewake.hf.space/healthz`.

A free Space sleeps after 48 hours without visitors and wakes on the next visit. Its in-memory result cache is lost on restart, so the first analysis after a restart takes a few minutes.

Other container hosts work with the same `Dockerfile`, because the app listens on `$PORT`: Render, Railway, Fly.io and Google Cloud Run. Cloud Run limits request bodies to 32 MB, which caps the size of uploads.

## 2. Optional: the showcase on Vercel

```sh
sh deploy/build.sh https://<user>-clausewake.hf.space
cd dist/vercel && npx vercel deploy --prod
```

You can also drag `dist/vercel/` into a new Vercel project. The page is static. Its **Try it** box sends links and uploads to the Space, which allows cross-origin requests on `/analyze`, `/analyze-files` and `/jobs/<id>`.

## Guard rails the app enforces

- Downloads: http(s) only, public addresses only (checked again on every redirect), and files must begin with `%PDF`.
- Limits: 60 MB per file, 150 MB per job, 2,500 pages, 10 files.
- Load: one analysis at a time, at most two queued, a 30-second cooldown per visitor, and identical inputs served from cache.

Rotate the SubQ key after judging. Once the key is removed, the showcase and saved results still work, and the live box reports that live analysis is not configured.
