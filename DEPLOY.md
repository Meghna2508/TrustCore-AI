# Deploying TrustCore AI (Vercel + Render)

The dashboard is a static React app, so it goes on **Vercel**. The API is a long-running
Python server with a SQLite file, which Vercel's serverless functions cannot keep reliably
(each request can land on a different instance with its own empty disk). So the API goes on
**Render**. Deploy the API first, then the dashboard, then connect the two.

## 0. Before you start

- Everything must be on GitHub on the branch you deploy (`integration`, later `main`):
  `backend/`, `agents/`, `decision_engine/`, `shared/`, `confidence_engine/`, `dashboard/`,
  `requirements.txt` and `render.yaml`.
- Accounts: GitHub, Render (https://render.com) and Vercel (https://vercel.com). Sign in to each
  with GitHub.

## 1. API on Render

1. Render dashboard, **New**, **Blueprint**, pick the repo. Render reads `render.yaml`.
   (Manual alternative: New, Web Service; build command `pip install -r requirements.txt`;
   start command `uvicorn backend.main:create_app --factory --host 0.0.0.0 --port $PORT`;
   health check path `/health`; add the environment variables from `render.yaml`.)
2. Choose the **Free** plan, then deploy. The first build takes a few minutes.
3. Open `https://<your-service>.onrender.com/health`. It should show `{"status":"ok"}`.
   Also open `/docs`, and `/summary` should show 7 runs (the demo seeding).
4. Copy the service URL. You need it in the next step.

## 2. Dashboard on Vercel

1. Vercel, **Add New**, **Project**, import the same repo.
2. Set **Root Directory** to `dashboard`. The framework is detected as **Vite**; leave the build
   settings as they are.
3. Under **Environment Variables** add `VITE_API_URL` = the Render URL from step 1 (no trailing slash).
4. If you deploy from a branch other than the repo's default, set it under Settings, Git,
   Production Branch.
5. **Deploy**, then copy the Vercel address (`https://<project>.vercel.app`).

The dashboard uses `#/` routes, so no rewrite rules are needed.

## 3. Let the dashboard talk to the API (CORS)

On Render, open the service, **Environment**, and set:

```
TRUSTCORE_CORS_ORIGINS=http://localhost:5173,https://<project>.vercel.app
```

Save (Render redeploys). Open the Vercel address; the Overview should show the seeded runs.
If you also want Vercel's preview URLs to work, add
`TRUSTCORE_CORS_ORIGIN_REGEX=https://<project>-.*\.vercel\.app`.

## 4. Things to know

| Topic | What happens |
|---|---|
| Sleeping | A free Render service sleeps after 15 minutes without traffic and takes about a minute to wake up. The dashboard then shows "Cannot reach the API"; wait a moment and press **Retry**. Open the link a minute before a demo. |
| Data is temporary | A free Render service has no persistent disk, so the SQLite file is lost on every sleep, restart or redeploy. That includes human reviews. `TRUSTCORE_SEED_DEMO=1` refills the log with the seven built-in scenarios when it is empty. Treat all deployed data as demo data. |
| Changing the API address | `VITE_API_URL` is baked in when the dashboard is built. After changing it on Vercel, redeploy. |
| No login | Anyone with the link can use the dashboard and call the API. Keep the link among the team. |
| Real persistence | Needs a paid disk, or a hosted Postgres plus a change to the audit-log code. Out of scope for the demo. |

## 5. Updating

Push to the deployed branch. Render and Vercel rebuild automatically.

## 6. Checks

- `https://<api>/health` is `ok`, and `https://<api>/summary` returns counts.
- The Vercel page loads with the dark theme and shows decisions after the API is awake.
- Clicking **Run** on a scenario opens its decision detail.
- A browser console CORS error means `TRUSTCORE_CORS_ORIGINS` does not match the exact Vercel address
  (include `https://`, no trailing slash).