# Proposal: close the two Data API gaps that migration 0005 leaves

**Status: PROPOSAL. Nothing here is built, applied or tested.** The facts under "Measured"
come from the local Supabase stack (Supabase CLI 2.122.1, Postgres image `17.11.0.006`,
migrations 0001–0005) on 9 December 2026. They are **not verified on a hosted project.**
Decision needed from the team before anything is written as a migration.

## Context

`0005_lock_down_data_api.sql` enabled row level security on the six Codentry tables and
revoked the `anon` / `authenticated` privileges on them. On the local stack every anon
read and write of those tables now gets `401` with PostgREST code `42501`. Two surfaces
remain open, listed as gap 7 (a) and (b) in `docs/PROJECT_STATUS.md` §29.

## Gap A: a future table in `public` starts open

**Measured.** `pg_default_acl` has two entries for schema `public`, one per creating role
(`postgres` and `supabase_admin`). Both grant `anon=arwdDxtm` and `authenticated=arwdDxtm`
on new tables. A `create table public.x (...)` therefore gives the anon key full table
privileges the moment it exists. Only row level security, if someone remembers to enable
it, stands between that table and the public anon key.

**Today's guard.** `services/ai-review/tests/test_migrations_rls.py` fails the suite if a
`create table` in `supabase/migrations/` has no `enable row level security`. It cannot see
a table created by hand in the SQL editor or the dashboard, and it says nothing about grants.

### Options

| | What | For | Against |
|---|---|---|---|
| A1 | New migration: `alter default privileges for role postgres in schema public revoke …` on tables, sequences and functions (SQL below) | New tables created by `postgres` (migrations, the SQL editor) start with no anon/authenticated privileges, so the API answers 401 until someone grants on purpose. Plain SQL, testable on the local stack | Does not touch `supabase_admin`'s default privileges: on a hosted project `postgres` cannot alter them (community reports; to verify). Function EXECUTE comes from `PUBLIC`, so it must be revoked from `public` too, not only from `anon` |
| A2 | Supabase's documented event trigger: `rls_auto_enable()` + `ensure_rls` on `ddl_command_end` for `CREATE TABLE`, `CREATE TABLE AS`, `SELECT INTO` in `public` ([Event Triggers guide](https://supabase.com/docs/guides/database/postgres/event-triggers)) | Enables RLS on any new `public` table whoever creates it. Supabase's own example; only `postgres` can create it, through Supautils | RLS only, not grants (via the Data API that is enough, since RLS with no policy returns no rows). The guide's function re-raises on error, so a `CREATE TABLE` that `postgres` cannot alter would fail. Supabase warns event triggers cost something on every matching DDL. Only covers tables created after it is installed |
| A3 | Move the Codentry tables to their own schema with no default grants | Closed by construction | A larger change: `app/store.py` would have to address the schema, and the API's exposed schemas would change. Not now |
| A4 | Stop exposing `public` through the Data API (lint 0013's alternative) | — | Impossible today: the backend itself reaches Supabase through the Data API with the service-role key |

### Recommendation

A1 in a new migration `0006` (required), and A2 only after it is verified on a hosted
project (optional safety net for roles A1 does not cover). Keep `test_migrations_rls.py`.
A1 also changes what later migrations must do: a table, view or function meant for an API
role then needs an **explicit** grant. The webhook-inbox proposal
(`docs/proposals/3.1-durable-webhook-inbox.md`, on its own branch) already assumes that.

## Gap B: `pgvector` sits in `public`

**Measured.**
- `0001_enable_pgvector.sql` runs `create extension if not exists vector;` with no schema, so `vector` 0.8.2 is installed in `public`.
- 118 functions in `public` are executable by `anon`. They read no table data.
- The extension's control file in the Supabase image says `relocatable = true`.
- Nothing in the repository uses the extension: no column of type `vector`, and only comments about a future Phase 9 RAG, which `docs/architecture.md` lists as out of scope.

**Supabase's view.** Lint `0014_extension_in_public` (WARN) says "The extension's internal
functions and tables are visible in your API" and recommends
`alter extension <some_extension> set schema <some_schema>;`
([database advisors, lint 0014](https://supabase.com/docs/guides/database/database-advisors?lint=0014_extension_in_public)).

### Options

| | What | For | Against |
|---|---|---|---|
| B1 | `alter extension vector set schema extensions;` | Supabase's documented fix; the extension is relocatable; nothing is lost if a RAG phase ever comes back | Must be checked on a hosted project (the `extensions` schema exists there, and it is not in the exposed schemas) |
| B2 | `drop extension vector;` | Smallest surface: nothing uses it | Undoes 0001's stated intent; re-adding later is one line (`create extension vector with schema extensions`) |
| B3 | Revoke EXECUTE on the 118 functions | — | Fragile: an extension upgrade can add functions |

### Recommendation

B1, in the same migration `0006`. Never edit `0001`: it is an applied migration.

## Sketch of migration 0006 (NOT in `supabase/migrations/`, NOT applied, NOT tested)

```sql
-- 0006_close_future_tables_and_move_vector.sql  (proposal only)

-- Gap B: Supabase lint 0014's remediation; vector 0.8.2 is relocatable.
alter extension vector set schema extensions;

-- Gap A: new objects created by `postgres` start with no API-role privileges.
alter default privileges for role postgres in schema public
  revoke all on tables from anon, authenticated;
alter default privileges for role postgres in schema public
  revoke all on sequences from anon, authenticated;
alter default privileges for role postgres in schema public
  revoke execute on functions from anon, authenticated, public;
```

## How it would be verified (when built)

1. On a fresh local stack with 0001–0006, the catalog check in
   `docs/first-deployment-runbook.md` must still return six `t | f | f | 0` rows, and:
   - `vector` is in schema `extensions`;
   - no function in `public` is executable by `anon` (118 today);
   - `pg_default_acl` for `postgres` in `public` no longer lists `anon` or `authenticated`.
2. As `postgres`, `create table public.probe (id int)`. Then:
   - `has_table_privilege('anon', 'public.probe', 'SELECT')` must be false;
   - an anon `GET /rest/v1/probe` must be 401 with code `42501`;
   - finally, drop the probe.
   This should become a test in the `store-contract` job, so a regression fails CI rather than a later audit.
3. The store contract and Data API exposure suites still pass (89 today).
4. On the hosted project (USER ACTION): the same catalog queries, and Supabase's Security
   Advisor shows no 0013 or 0014 finding for Codentry objects. **Until then: NOT VERIFIED.**

## Open questions

- Does anyone on the team create tables from the dashboard? Those may be created by
  `supabase_admin`, whose default privileges A1 cannot change. A2 would cover their RLS.
- Is A2's "re-raise on error" acceptable, or should a failed `enable row level security`
  only log, so that it cannot block a `CREATE TABLE`?
