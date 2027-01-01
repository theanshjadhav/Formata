# Supabase and Groq setup

Both are optional. Plain `docker compose up --build` still uses guest sessions, local PostgreSQL and a shared volume. Work in a fresh environment for the first trial. Switching databases or buckets does not migrate existing files. Keep each database paired with its original bucket.

Copy `.env.example` to an untracked `.env` if you do not already have one. Keep secrets out of Git, chat, screenshots, build args and browser environment variables. Use synthetic data for the checks below.

## Groq only

1. Generate a server key in the [Groq console](https://console.groq.com/keys). Stay on the free plan and check your [model limits](https://console.groq.com/docs/rate-limits).
2. Set `FORMATA_AI_PROVIDER=groq` and `GROQ_API_KEY`. Set `GROQ_MODEL` to an available chat model supporting JSON Object mode. The default is `llama-3.3-70b-versatile`. Recreate both API and worker.
3. Use **Try sample** in /workspace. Rules run locally until you enable hosted suggestions. Enabling hosted mode sends filtered statistics and instructions to the selected provider. Avoid private information in free text. The server validates returned JSON, evidence, scope and protected columns. Inspect the resulting plan before approval.

A missing Groq key keeps local behavior. A rate limit, malformed response or provider error preserves the draft or local fallback. No automatic switch to OpenAI. A rejected plan can trigger one repair call. The existing per-owner job limit is separate from Groq's shared quota. Groq token usage is recorded without a dollar estimate. The evaluation spending threshold cannot cap Groq charges. Keep paid access disabled and avoid unattended hosted evaluations.

## Supabase project

1. Create a project. Set `SUPABASE_URL=https://PROJECT_REF.supabase.co` and `SUPABASE_PUBLISHABLE_KEY` to the browser-safe **sb_publishable_** key. This integration uses the standard project hostname. Enable email/password in Authentication. Add `http://127.0.0.1:3000/workspace` to allowed redirects. Enable Google and GitHub with their provider credentials and configure their OAuth apps to return to `https://PROJECT_REF.supabase.co/auth/v1/callback`. Use exact HTTPS redirects and `SECURE_COOKIE=1` in production.
2. In the SQL editor provision a private schema. Keep it outside the Data API exposed schemas. Use a dedicated database login with a strong generated password and ownership of this schema. Replace the placeholder before running once.

```sql
create role formata_app login password 'REPLACE_WITH_GENERATED_PASSWORD';
create schema formata authorization formata_app;
revoke all on schema formata from public, anon, authenticated;
```

3. Use the direct PostgreSQL connection or **session** pooler on port 5432. Set `SUPABASE_DATABASE_URL` using the dashboard host, percent-encoded password and the psycopg driver, e.g. `postgresql+psycopg://formata_app.PROJECT_REF:PASSWORD@SESSION_POOLER_HOST:5432/postgres?sslmode=require`. Direct connections use the username `formata_app`. Alembic and the worker use the same private search path. Transaction pooling cannot guarantee session settings.
4. Create an empty **private** Storage bucket named in `SUPABASE_BUCKET`. Leave anonymous and authenticated direct object policies disabled. From Storage settings copy the S3 endpoint ending in `/storage/v1/s3`, region and generated S3 credentials into `SUPABASE_S3_ENDPOINT`, `SUPABASE_REGION`, `SUPABASE_S3_ACCESS_KEY` and `SUPABASE_S3_SECRET`. These keys bypass Storage policies and must stay server-side. Formata checks ownership and serves downloads through the API. No public object URLs are needed.
5. Validate and start from the repository root.

```sh
docker compose -f compose.yaml -f compose.supabase.yaml config -q
docker compose -f compose.yaml -f compose.supabase.yaml up --build
```

The overlay keeps local Redis and the base Compose database service running. Workspace data goes to Supabase. Only the API needs the public Auth configuration. For local development outside Compose set the equivalent backend variables in the overlay, including `DATABASE_URL`, `FORMATA_PRIVATE_SCHEMA=1` and `S3_BUCKET`.

## Verify with disposable data

- Open /workspace, create an account and confirm email if required. Test Google and GitHub separately. The API verifies the access token with the configured project and issues a one-hour HTTP-only Formata session. Sign-out revokes the Formata session. Provider-side revocation does not instantly invalidate an existing Formata session.
- Upload a synthetic CSV, preview, approve and download. Verify the private bucket contains the source and preview artifacts. A different account or guest must not see the file. Sign in again with the original account and confirm history. Guest files stay separate.
- Delete the dataset and verify its object prefix disappears. Keep the worker and scheduler running for 24-hour cleanup. The overlay limits new active **source bytes** per owner to 50 MB by default. Derived files, older records without size metadata and other users still consume project storage. Monitor overall usage and apply gateway rate limits before exposing the app publicly.
