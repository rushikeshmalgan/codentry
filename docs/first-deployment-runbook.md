# First deployment runbook — from zero accounts to a verified real PR

This is the one thing to follow start-to-finish the first time. It exists
because `docs/deployment.md`, `docs/github-app-setup.md`, and
`supabase/README.md` are each organized by *service*, not by the order you
actually need to do things in — each step below feeds an env var into the
next one, so order matters. Each step links to the detailed doc for that
service; this page is the sequencing, not a replacement for them.

Total cost: $0 — every service used has a free tier sufficient for this.

---

## Step 1 — Supabase (create the database first; nothing else needs to wait)

1. Sign up at [supabase.com](https://supabase.com) (GitHub login is fine —
   this is just a Supabase account, unrelated to the GitHub *App* in Step 4).
2. Create a new project. Pick any name/region; note the database password
   somewhere safe (you likely won't need it directly — the API keys below
   are what the app actually uses).
3. In Project Settings → API, copy:
   - **Project URL** → this is `SUPABASE_URL`
   - **service_role key** (not the `anon` key) → this is `SUPABASE_SERVICE_ROLE_KEY`
4. Apply the five migrations, in order, via the SQL Editor (paste each
   file's contents and run it). All five apply cleanly to Postgres 17 in a
   **local** Supabase stack; none has been applied to a hosted project yet, so
   report any SQL error verbatim:
   - `supabase/migrations/0001_enable_pgvector.sql`
   - `supabase/migrations/0002_github_app_bookkeeping.sql`
   - `supabase/migrations/0003_findings.sql`
   - `supabase/migrations/0004_durable_events_and_jobs.sql` (Phase 0: durable
     webhook events + job queue)
   - `supabase/migrations/0005_lock_down_data_api.sql` (**required before
     anything connects:** enables row level security on every table and revokes
     the anon/authenticated privileges; without it the project's anon key can
     read and change every Codentry table, `docs/architecture.md` gap #10)
5. Confirm in Table Editor that `installations`, `repositories`,
   `pull_requests`, `review_runs`, `webhook_deliveries`, and `findings` all
   exist (empty is fine — they just need to exist). Then run this in the SQL
   Editor. It must return exactly six rows, each `t | f | f | 0` (row level
   security on; no privileges for `anon` or `authenticated`; no policies). On a
   fresh local stack with 0001–0005 it returned exactly that (9 Dec 2026):
   ```sql
   select c.relname as table_name,
          c.relrowsecurity as rls_on,
          has_table_privilege('anon', c.oid, 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') as anon_any_priv,
          has_table_privilege('authenticated', c.oid, 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') as authenticated_any_priv,
          (select count(*) from pg_policies p where p.schemaname = 'public' and p.tablename = c.relname) as policies
   from pg_class c
   where c.relnamespace = 'public'::regnamespace and c.relkind in ('r','p','v','m','f')
   order by 1;
   ```
6. Once Render is up (Step 2), `track_g_check.py`'s `anon_data_api_closed` check
   (`docs/track-g-checklist.md`) confirms over HTTP that the anon key is refused on this
   project. It PASSes only on PostgREST's own "permission denied" (code `42501`). A 401/403
   without that code is INCONCLUSIVE, not a pass: a gateway may have refused the key before
   the database saw the request. In that case the SQL check in item 5 is the evidence.

Full detail: `supabase/README.md`.

**Checkpoint:** you now have `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` saved somewhere (a password manager, not a file in this repo).

---

## Step 2 — Render (deploy services/ai-review)

1. Sign up at [render.com](https://render.com) (GitHub login is fine).
2. New → Blueprint → connect this GitHub repo → Render reads `render.yaml`
   and proposes the `codentry-ai-review` web service. Confirm.
   - If Render's Blueprint flow gives you trouble, create it manually
     instead — exact settings are in `docs/deployment.md` under
     "Render — services/ai-review".
3. Once created, before the first deploy finishes, go to the service's
   Environment tab and add:
   - `SUPABASE_URL` = from Step 1
   - `SUPABASE_SERVICE_ROLE_KEY` = from Step 1
     (**required**: with `ENVIRONMENT=production` the service refuses to start
     without both of these and the internal secret below)
   - `CODENTRY_INTERNAL_WEBHOOK_SECRET` = generate one yourself right now
     (e.g. `openssl rand -hex 32`, or any long random string) — **save this
     value**, you'll enter the identical string into Vercel in Step 3.
   - Leave `GITHUB_APP_ID` / `GITHUB_PRIVATE_KEY` blank for now — Step 4
     doesn't exist yet.
4. Wait for the deploy to finish. Note the service's public URL, e.g.
   `https://codentry-ai-review.onrender.com`.
5. **Verify #1 (Node available):** the service now builds from
   `services/ai-review/Dockerfile`, which carries its own Node binary and the
   pinned ESLint baseline, so there is no Node-on-Render question left. Check
   that the build log shows the `npm ci` stage and the final image export
   without error. (The image has been built and run locally; it has **never
   been built on Render**.) Note the build and first-start durations for
   `docs/deployment.md`.
6. **Verify (health check):**
   `curl https://<your-render-url>/health` → should return
   `{"status":"ok",...}`.

Full detail: `docs/deployment.md`.

**Checkpoint:** Render is live, `/health` responds, and you have the Render URL.

---

## Step 3 — Vercel (deploy apps/web)

1. Sign up at [vercel.com](https://vercel.com) (GitHub login recommended —
   makes importing the repo a one-click step).
2. Import this repo as a new project. **Set Root Directory to `apps/web`**
   — this is the one setting that's easy to miss in a monorepo.
3. Before/after the first deploy, add these Environment Variables:
   - `NEXT_PUBLIC_API_BASE_URL` = the Render URL from Step 2
   - `CODENTRY_INTERNAL_WEBHOOK_SECRET` = **the exact same value** you set on Render in Step 2
   - `GITHUB_WEBHOOK_SECRET` = generate another random string now (different from the internal one) — save it, you'll enter it into the GitHub App in Step 4
4. Deploy. Note the resulting URL, e.g. `https://codentry.vercel.app`.
5. **Verify:** visit `/` — both services should show `ok`.
   `curl https://<your-vercel-url>/api/github/webhook` (a bare GET, not a
   real webhook) should return a 405 (method not allowed) or similar —
   confirms the route exists and is live, not the 501 from the old Phase 1 stub.

Full detail: `docs/deployment.md`.

**Checkpoint:** Vercel is live, and you have the Vercel URL to give GitHub next.

---

## Step 4 — Register the GitHub App

1. Follow `docs/github-app-setup.md` exactly — permissions (Pull requests
   Read&Write, Contents Read-only, Metadata Read-only) and webhook events
   (pull_request, installation, installation_repositories) matter for the
   security posture, not just functionality.
2. **Webhook URL** = `https://<your-vercel-url>/api/github/webhook`
3. **Webhook secret** = the `GITHUB_WEBHOOK_SECRET` value from Step 3.4
   (must match exactly what you put in Vercel).
4. Generate and download the private key (`.pem` file).
5. Go back to **Render** (Step 2) and now fill in the two blanks:
   - `GITHUB_APP_ID` = shown on the App's settings page
   - `GITHUB_PRIVATE_KEY` = the `.pem` contents, with real newlines replaced
     by literal `\n` (see the comment in `.env.example` for the exact format)
6. Redeploy Render so it picks up the new env vars.
7. Install the App on **one disposable test repository** — not a real
   team project yet.

**Checkpoint:** the App exists, is installed somewhere, and both Render and Vercel have every env var filled in.

---

## Step 5 — Run the actual end-to-end verification

This is where your original 8 checks get answered for real. **Most of them are
scripted:** follow `docs/track-g-checklist.md` (cold start, delivery, job,
findings, redelivery dedup, Data API exposure), which appends its results to
`docs/REAL_RUN_LOG.md`. For the rest, open a pull
request on the test repository you installed the App on, then work through
`docs/staging-test-phase2.md` section A ("End-to-end staging test") and
`docs/static-analysis.md`'s failure-behavior section if anything comes back
`failed` instead of `completed`. Specifically:

| Your check | Where to look |
|---|---|
| Node/ESLint/Semgrep work on Render | Render build logs (Step 2.5) + the review run's final status not being `failed` or `partial` with an eslint/semgrep error. A `partial` with a Semgrep timeout reason means the free-tier CPU is too slow for the 30 s Semgrep limit (see `docs/deployment.md`, "Free-tier CPU risk"). |
| 30s timeout behavior | Only observable if a file is large/slow enough to trigger it — not expected on a normal PR; safe to skip unless you want to construct a pathological test file |
| Real PR reaches the backend | GitHub App → Advanced → Recent Deliveries shows a 202 |
| Changed files fetched via installation token | Render logs show `review_run_started` followed by `review_run_completed`/`failed` with a specific reason if auth failed |
| Findings persisted to Supabase | Table Editor → `findings` table has rows with `review_run_id` matching the one from Recent Deliveries; `change_status` is `new` / `existing` / `fixed` |
| Job lifecycle | `review_runs` row goes `pending` → `running` → `completed`/`partial`/`failed`; `head_sha`, `merge_base_sha`, and `analysis_meta` are populated |
| Webhook durability | `webhook_deliveries` row for that delivery is `succeeded` (not `processing`); Redeliver from GitHub shows `duplicate_ignored` |
| Full flow | All of the above lining up for one PR |

**Report back what you actually see at each checkpoint** (paste error
messages, screenshots, or log lines) — that's the fastest way for me to
help you fix whatever comes up, rather than me guessing at infrastructure
I can't reach from here.
