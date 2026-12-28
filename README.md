# Formata · Reviewable CSV cleaning

Upload a CSV, inspect quality issues, choose transformations and review a row-level diff before downloading. The hosted planner can interpret instructions against the detected issues. The local rules engine runs without credentials.

## Try it

Start Docker Compose with `docker compose up --build` and visit [the workspace](http://localhost:3000/workspace). This starts the Next.js app, FastAPI, PostgreSQL, Redis and a Celery worker with a shared artifact volume. For private S3-compatible storage run `docker compose -f compose.yaml -f compose.minio.yaml up --build`. Compose credentials are intended for local development.

1. Choose **Try sample**. Inspect leading zeros in the customer ID and the ambiguous date.
2. Remove unwanted steps or edit the parameters. Optionally enable hosted AI and ask “Only trim the name column. Preserve duplicates and dates.”
3. Select **Preview changes**. Compare the retained row count and each changed field. Confirm any duplicate removal, imputation or category mapping individually.
4. Select **Approve preview** and download the CSV, audit report or cleaning recipe. A recipe import requires matching headers in the same order and a fresh preview. Reopen a dataset to access previously approved versions.

The workspace accepts UTF-8 CSVs up to 25 MB, 100 columns and 100,000 records. Malformed rows, duplicate headers, unreadable encodings and empty files fail analysis. Input delimiter detection uses the header. Exports use UTF-8, commas and normalized CSV quoting. Original bytes remain available internally. The review table shows 50 records per page. Large plans are limited to 200 steps and 500,000 detailed changes.

## Run without Docker

### Windows from the backend directory

From `Formata\backend`, use a dedicated environment for the workspace. The legacy API at `app.main:app` uses separate dependencies and routes.

```powershell
python -m venv .venv-workspace
.\.venv-workspace\Scripts\python.exe -m pip install -r workspace-requirements.txt
.\.venv-workspace\Scripts\python.exe -m uvicorn app.workspace.api:app --reload --port 8000
```

In another terminal, run `npm ci` and then `npm run dev` from `Formata\frontend`. Open [the workspace](http://localhost:3000/workspace). The API creates local SQLite storage on startup. Set any optional model credentials in the API process environment.

### From the repository root

Use Python 3.12 and Node 24. From the repository root in a virtual environment run

```sh
python -m pip install -r backend/workspace-requirements.txt
python -m alembic -c backend/alembic.ini upgrade head
python -m uvicorn app.workspace.api:app --app-dir backend --port 8000
```

In a second terminal run

```sh
npm ci --prefix frontend
npm --prefix frontend run dev
```

Local defaults use SQLite, local files and background tasks. Set `FORMATA_BACKEND` in the Next.js server environment if the API is on another host. The in-process mode is for local iteration. Use the worker stack for recovery from interrupted jobs.

## AI planner

Set `OPENAI_API_KEY` in the worker environment or the root Compose `.env` using [.env.example](.env.example). Hosted inference also requires the user to enable it in the plan editor. An unavailable provider leaves the current plan available for manual review. The model defaults to `gpt-4.1-mini`. Adjust `FORMATA_MODEL`, `INPUT_PER_MILLION` and `OUTPUT_PER_MILLION` for the configured provider and pricing. Cost estimates use USD per million input and output tokens.

The model receives column indices, type hints, counts, issue IDs, operation names and the instruction. The context builder replaces recognized column references, email-like patterns and long numeric sequences in instructions. Free text can still contain sensitive information. CSV rows, literal category mappings and fill values stay in the worker. The model can select evidence-backed operations, request clarification and suggest additional identifier protections. Custom category mappings and renames are entered locally.

The server validates structured responses, retries a rejected recommendation once, and records the model, prompt revision, token count, latency and estimated cost. The model has no execution tools. The deterministic executor accepts only registered steps. The [prompt](backend/app/workspace/planner_v1.txt) and [model adapter](backend/app/workspace/planner.py) are versioned together.

## Architecture

```mermaid
flowchart LR
  UI[Next.js] --> API[FastAPI]
  API --> DB[(PostgreSQL)]
  API --> Q[Redis]
  Q --> W[Celery]
  W --> DB
  W --> Files[Private artifacts]
  W --> P[Profile and detect issues]
  P --> R[Rule candidates]
  R --> AI[Optional structured planner]
  AI --> V[Validate plan]
  R --> V
  V --> D[Execute on copy and diff]
  D --> Files
  Files --> Review[Review in browser]
  Review --> Approve[Publish exact candidate]
```

A versioned SQLAlchemy record stores each dataset, job, plan, preview and feedback entry. A published preview is an execution. Source and candidate files are SHA-256 checked. Optimistic revisions and PostgreSQL row locks prevent stale edits. Jobs use atomic versioned claims, a five-minute Celery task limit and scheduled reconciliation with three retries. The worker shares private storage with the API.

The guest session uses an HTTP-only cookie. Workspace access expires after 24 hours. The scheduler purges expired artifacts in worker mode. Local mode performs cleanup on startup. Set `SECURE_COOKIE=1` behind HTTPS. The per-session limits are 20 datasets and 60 recent jobs before hosted planning is restricted. Public hosting also requires an ingress upload limit and abuse controls.

### HTTP contract

[FastAPI's local OpenAPI explorer](http://127.0.0.1:8000/docs) lists request and response schemas. Direct clients keep the session cookie and send `X-Formata: workspace` on mutations. Next.js handles both for the web client.

| API under /api/v1 | Behavior |
| --- | --- |
| POST /datasets | Store a multipart CSV in the file field |
| POST /datasets/{id}/analyze | Queue profiling |
| GET /datasets/{id}/profile, /issues, /rows, /history | Inspect data and versions |
| POST /datasets/{id}/plans, POST /plans/{id}/refine | Queue generation with instruction and hosted opt-in |
| PATCH /plans/{id} | Validate and save a revision |
| POST /plans/{id}/preview?revision=N | Queue an isolated dry run |
| GET /jobs/{id} | Poll for a result identifier or failure |
| GET /previews/{id}/diff?offset=N | Inspect changes with stable source row numbers |
| POST /previews/{id}/approve | Publish with confirmed zero-based high-risk step indices |
| GET /executions/{id}/download, /report | Fetch approved bytes or detailed audit JSON |
| DELETE /datasets/{id} | Remove workspace data |

### Design case study

An identifier such as `00123` can be lost during automatic type conversion. Formata keeps source cells as strings and marks likely identifiers as protected before proposing edits. Duplicate removal compares exact original records and keeps the first occurrence. Date normalization preserves ambiguous values by default. A separately selected invalid-date flag makes them visible. Step order matters. For example, trimming before case normalization changes the intermediate values recorded in the audit.

The quality score combines completeness (25%), validity (25%), consistency (20%), exact row uniqueness (15%) and type conformity (15%). Source-column checks use the original semantic types. Flags do not increase the denominator. A score is a heuristic. Review the row counts and individual changes alongside it.

## Evaluation and tests

```sh
python -m pip install pytest hypothesis httpx
export PYTHONPATH=backend
python -m pytest backend/tests/workspace
python -m evals.runner --system rules --split test
python -m evals.load
npm --prefix frontend run build -- --webpack
frontend/node_modules/.bin/playwright install chromium
node frontend/e2e/workspace.mjs
```

Start both services before running the browser test. Set `CHROMIUM_PATH` to use an installed browser. The [CI workflow](.github/workflows/workspace.yml) includes a manually enabled paid inference run.

The [benchmark](backend/evals/runner.py) deterministically generates 100 synthetic tables and two requests per table across ten categories. There are 60 development, 20 validation and 20 test tables. They share generator logic and two instruction templates. These fixtures measure regression behavior on known cases. Wider natural-language generalization needs independently authored examples.

For a paid model comparison run `python -m evals.runner --system hybrid --split test --repeats 3 --budget 1`. The runner checks estimated cumulative spend between cases and stops on model fallback. The last request can cross the threshold. Review the CSV cases, JSON aggregates and Markdown summaries under `eval-results/`.

### Measured rules baseline

The [benchmark page](frontend/app/benchmarks/page.tsx) reads the [stored test report](frontend/app/benchmarks/rules-test.json). Across 40 requests the default steps achieved 62.5% action precision, 100% action recall and 50% request agreement. Applying every default suggestion in simulation would have removed eight extra rows across the restricted requests. The UI requires approval. This baseline deliberately tests rules that ignore instructions. A hosted score requires a separate run.

Single local engine run with 20 columns, two changes per record and no model or network calls:

| Rows | Parse and analyze | Preview |
| ---: | ---: | ---: |
| 1,000 | 0.108 s | 0.204 s |
| 10,000 | 1.950 s | 2.079 s |
| 50,000 | 7.994 s | 7.581 s |
| 100,000 | 10.671 s | 12.571 s |

## Compatibility and release boundaries

The original API remains at `app.main:app` with its own configuration and dependencies. Its [manual API](backend/API.md) and legacy frontend routes are separate from the new workspace. Legacy vector export uses offline scikit-learn feature hashing. The workspace container serves the versioned API and CSV/JSON conversion. The existing Azure workflow builds the legacy backend image.

The current release uses anonymous sessions, string-based CSV processing and paginated review. Account login, semantic entity resolution, multi-file reconciliation, persistent model traces in Langfuse and public deployment remain future work.

## Private staging rehearsal

Use a dedicated private host with Docker Compose 2.24.4+ and fresh volumes.
The overlay binds only 127.0.0.1:8443. Keep it behind private access.
Set STAGING_DB_PASSWORD to a stable random hex secret from your secret store.
Set STAGING_TLS_DIR to an absolute directory outside the checkout containing
fullchain.pem and key.pem for your private hostname. Keep the key private.
Do not print the resolved Compose configuration, which includes the password.

```bash
docker compose -p formata-stage -f compose.yaml -f compose.staging.yaml config --format json | python deploy/check_staging.py
docker compose -p formata-stage -f compose.yaml -f compose.staging.yaml up -d --build --wait
docker compose -p formata-stage -f compose.yaml -f compose.staging.yaml exec -T api alembic current --check-heads
```

The workspace API migrates Postgres before startup. The worker waits for API
health and shares its storage and Redis queue. Nginx routes /health to the API
and other requests through Next.js, which forwards /api/v1 to the internal API.
Hosted planning is disabled. Use only synthetic data for this rehearsal.

Through a private tunnel using the certificate hostname and a trusted CA,
check /health and an empty /api/v1/datasets in a fresh browser. Confirm the
session cookie is Secure, HttpOnly and SameSite=Strict. Run Try sample on
/workspace, preview, confirm, approve and download. Verify a second private
session sees no datasets. Record the host, commit and results. Stop with
`docker compose -p formata-stage -f compose.yaml -f compose.staging.yaml stop`.
Before upgrading an existing stage, back up database and artifacts together.
To roll back, stop the stack and restore the previous revision with its matching
snapshot on an isolated host.

The private staging CI workflow runs this exercise on a disposable runner.
Its certificate pin is only for that runner. It leaves Azure unchanged.
