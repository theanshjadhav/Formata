# Formata · Reviewable table cleaning

[Set up Supabase Auth, PostgreSQL, Storage and optional Groq planning](PROVIDERS.md)

Upload a CSV, XLSX or JSON file, inspect quality issues, choose transformations and review a row-level diff before downloading. The hosted planner can interpret instructions against the detected issues. The local rules engine runs without credentials.

## Try it

The [home page](http://localhost:3000/) has an interactive example using synthetic orders. Toggle cleaning steps or compare the original and cleaned rows without uploading a file. Choose **Open workspace** to use your own CSV.

Start Docker Compose with `docker compose up --build` and visit [the workspace](http://localhost:3000/workspace). This starts the Next.js app, FastAPI, PostgreSQL, Redis and a Celery worker with a shared artifact volume. For private S3-compatible storage run `docker compose -f compose.yaml -f compose.minio.yaml up --build`. Compose credentials are intended for local development.

1. Choose **Try sample**. Inspect leading zeros in the customer ID and the ambiguous date.
2. Remove unwanted steps or edit the parameters. Try “Only trim the name column. Preserve duplicates and dates.” with **Apply local instruction**. Preview the result before approval.
3. Select **Preview changes**. Compare the retained row count and each changed field. Confirm any duplicate removal, imputation or category mapping individually.
4. Select **Approve preview** and download the CSV, audit report or cleaning recipe. For renamed or reordered headers, confirm the column matches before building a fresh preview. Reopen a dataset to access previously approved versions.

The workspace accepts UTF-8 CSV, JSON and XLSX files up to 25 MB, 100 columns and 100,000 records. Malformed rows, duplicate headers, unreadable encodings and empty files fail analysis. CSV delimiter detection uses the header. Exports use UTF-8, commas and normalized CSV quoting. Original bytes remain available internally. The review table shows 50 records per page. Large plans are limited to 200 steps and 500,000 detailed changes.

- JSON accepts an array of objects with identical unique keys. The first object sets column order. Strings and numeric spellings are preserved as text. Nested values, nulls and booleans are rejected.
- Excel accepts a single XLSX worksheet with headers in row 1, text cells and General-format integers up to 15 digits. Store identifiers as text. Blank cells become empty strings. Formulas, dates and other numeric formats are rejected. Both expanded workbook XML and decoded row data are capped at 25 MB.
- The approved export remains CSV. Audit rows count original records from 1, including blank worksheet rows. Add `report.source_row_offset` to a positive audit row for the Excel row (+1) or JSON array index (−1). Row zero denotes a header change. Use the operation's column index in `report.source_columns` for the original header or key after renaming.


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

## Review organization names locally

From the backend directory with workspace dependencies installed, run
`python -m app.workspace.review_names input.csv Organization reviewed.csv`.
Use an exact text column header and a new output path. Work in a private
terminal because it displays the proposed names. No provider or API is used.

Type `merge` for each replacement or press Enter to skip. Each approval maps
all occurrences of one exact spelling to an earlier spelling. The tool keeps
all rows, rejects protected identifiers and never chains replacements.
An unchanged file is copied byte for byte. Changes produce UTF-8 CSV.
Limits are 256 characters per name, 10,000 comparisons and 200 mappings.

Names share a block when the first three characters of their first normalized
concept agree. The score takes the larger of concept-set Jaccard similarity
and a blend of 85% character similarity and 15% concept similarity. The
small English synonym dictionary can conflate distinct businesses, and an
early typo can prevent a comparison. Verify each suggestion independently.

Run `python -m evals.entities` to reproduce the threshold search. The highest
threshold maximizing F1 on 12 synthetic development pairs was 0.87. On 12
separate test pairs, suggestions found 5 of 6 matches with one false positive.
Exact matching found none. This small fixture does not estimate production accuracy.

## AI planner

Local instructions support “Only trim whitespace”, “Trim name” (a unique column), and “Keep duplicates”. Trimming replaces the draft with matching trims and respects protected columns. Keeping duplicates removes just the deduplication step. Unsupported local instructions leave the draft intact and preview stays disabled until you apply or clear the instruction.

Hosted refinements must match recognized local restrictions. Request removal with a separate sentence such as “Remove exact duplicates.” Ambiguous or conflicting requests can require manual edits. Review the plan before approving, especially for free-form requests outside the local vocabulary.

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

### Optional account login (API only)

Leave `FORMATA_ACCOUNTS` unset for guest access only. For a private installation, generate a separate random key per person with Python's `secrets.token_urlsafe(32)` and deliver it through a secret manager. Configure every API replica with the same JSON object mapping each key's SHA-256 hex digest (UTF-8, no newline) to a stable unique account ID. Never recycle account IDs. Use TLS, `SECURE_COOKIE=1`, ingress rate limits and disable request body logging.

Send `POST /api/v1/login` with `X-Formata: workspace` and the exact key as the raw text body. Keep the returned HttpOnly cookie. Send `POST /api/v1/logout` with the same header to revoke that session. Sessions expire after 24 hours. To rotate keys, replace the digest while retaining the account ID and restart all replicas. This invalidates the old key's sessions while preserving ownership across logins. Dataset retention remains 24 hours from upload.

Login replaces the guest cookie. Before signing in, export any guest work you want to keep. Re-upload it after login as a new dataset. Guest history stays separate and expires on schedule.

### Guest sessions

The guest session uses an HTTP-only cookie. Workspace access expires after 24 hours. The scheduler purges expired artifacts in worker mode. Local mode performs cleanup on startup. Set `SECURE_COOKIE=1` behind HTTPS. The per-session limits are 20 datasets and 60 recent jobs before hosted planning is restricted. Public hosting also requires an ingress upload limit and abuse controls.

### Import a recipe

Import a saved JSON recipe in the cleaning plan. Identical ordered headers load directly. Otherwise the browser suggests matches from header names only, without sending data to a model. Exact names take priority, followed by normalized names and unique word overlap. Ties and weak matches require a manual choice.

Each recipe header needs a distinct destination. Extra dataset columns are allowed. Cancel to keep your draft, or confirm to replace its steps. The workspace preserves existing column protections and maps the saved protections to the new positions. Duplicate removal still compares whole rows. The API validates the result before saving. Always preview and approve the new result separately.

### HTTP contract

[FastAPI's local OpenAPI explorer](http://127.0.0.1:8000/docs) lists request and response schemas. Direct clients keep the session cookie and send `X-Formata: workspace` on mutations. Next.js handles both for the web client.

| API under /api/v1 | Behavior |
| --- | --- |
| POST /datasets | Store a multipart CSV, XLSX or JSON file in the file field |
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

### Workspace alerts

Run this read-only check from a private scheduler against the workspace database. For example, check every five minutes and route nonzero exits to your alert manager. Deduplicate by alert name across overlapping windows.

```sh
docker compose exec -T api python -m app.workspace.monitor --minutes 15 --queue-limit 100 --budget-usd 1
```

The command prints one JSON report with aggregate metrics and alert names. Exit 0 means healthy, 1 means a threshold was reached and 2 means the check could not run. It makes no provider calls and sends no notifications itself.

- `queued` counts all retained jobs awaiting work, including retries, regardless of age. It measures application backlog, not Redis messages. Check worker availability at the queue limit.
- `failed` counts failed jobs created within the window. Check worker and storage health. Older jobs that fail late are outside this window.
- `fallbacks` counts plans with fallback traces. `invalid_responses` counts rejected attempts, including those repaired on retry. Any failure, fallback or invalid response triggers an alert. Check provider availability and validation changes.
- `cost_usd` sums usage estimates on retained plans created within the window. The threshold is an alert, not a spending cap. Deleted plans, missing usage and work without a saved plan are excluded. Confirm charges with the provider.

The check reads aggregate fields only. Keep provider debug logging disabled and never forward job payloads or database credentials to an alert manager.

## Evaluation and tests

```sh
python -m pip install pytest hypothesis httpx
export PYTHONPATH=backend
python -m pytest backend/tests/workspace
python -m evals.runner --system rules --split test
python -m evals.load
npm --prefix frontend run build -- --webpack
frontend/node_modules/.bin/playwright install chromium
node frontend/e2e/landing.mjs
node frontend/e2e/workspace.mjs
```

The workspace CI Compose job uses a fresh Ubuntu runner and synthetic CSV. It queues analysis with the worker stopped, starts the worker, previews a cleanup, restarts the stack and compares the approved download against the original preview SHA-256. It also checks that approval requires duplicate-removal confirmation. This covers local volume storage. The optional MinIO overlay needs separate verification.

To reproduce on a disposable runner with port 3000 free, install pytest and httpx and run the following from the repository root. This test stops and starts its Compose project. Use a new project name each time.

```bash
export COMPOSE_PROJECT_NAME="formata-check-$(date +%s)"
export OPENAI_API_KEY=""
docker compose build --no-cache
docker compose up -d --no-build --wait --wait-timeout 120
python -m pytest -qs backend/tests/compose/check_install.py
docker compose stop
```

Start both services before running the browser test. Set `CHROMIUM_PATH` to use an installed browser. The [CI workflow](.github/workflows/workspace.yml) includes a manually enabled paid inference run.

The [benchmark](backend/evals/runner.py) deterministically generates 100 synthetic tables and two requests per table across ten categories. There are 60 development, 20 validation and 20 test tables. They share generator logic and two instruction templates. These fixtures measure regression behavior on known cases. Use the separate [authored fixtures](backend/evals/authored.json) to probe natural instructions without changing the published baseline.

Run `python -m evals.runner --suite authored --split test` with the same environment. Repeat with `dev` and `validation` for the other families. Each split has three distinct schemas with two requests each. The 18 synthetic requests cover paraphrases, conflicting constraints, injection text in cells, ambiguous dates and legitimate repeated purchases. Reports use the `authored-` prefix. These small sets are regression probes and cannot establish generalization or hosted model safety.

Each family lists its name, headers, source rows and requests. Each request specifies text, allowed complete action sets (zero-based `action:column`) and expected rows (`null` means unchanged). For example, `[[], ["flag_invalid:1"]]` accepts either no action or a warning without rewriting the date. The closest allowed set by symmetric difference supplies error counts, with ties resolved in fixture order. Passing requires an exact allowed set and matching output cells and row count. The protected metric checks identifiers on surviving rows. Read it alongside lost rows to catch unwanted deduplication.

Run `python -m evals.runner --system scoped` for the offline instruction check. All 20 trim-only test requests passed with zero extra removals or protected changes. The local parser abstains on the 20 multi-action requests, so overall agreement is 50% and action recall is 22.5%. Abstentions count as failures even on clean tables. The protected-value check compares all protected columns after applied deduplication. Lost rows are scored separately against the requested output.

For a paid model comparison run `python -m evals.runner --system hybrid --split test --repeats 3 --budget 1`. The runner checks estimated cumulative spend between cases and stops on model fallback. The last request can cross the threshold. Each hybrid run writes a separate `hybrid-<split>-<run>.jsonl` file under `eval-results/`. Rows identify the repeat and case (both start at 1), domain, family, estimated cost and elapsed milliseconds. `rejected_plans` counts plans that failed validation, including retries that later succeeded. `fallback` means the case ended without an accepted AI plan. A case can have both. The log survives early termination. A stopped run produces no new score, so older summaries may still exist.

Review the CSV cases, JSON aggregates and Markdown summaries under `eval-results/`.

For a local synthetic benchmark, use a trusted Ollama server at `127.0.0.1:11434` with cloud features disabled (`OLLAMA_NO_CLOUD=1` on the server), outbound access blocked and a structured-output model already installed. Loopback alone cannot guarantee that the server runs offline. Set `FORMATA_LOCAL_MODEL` to its local tag, then run `python -m evals.runner --system local --split test --repeats 3 --output eval-results/local-run`. Use a fresh directory each time. The client ignores proxies and redirects, sends filtered profiles and instructions, and stops on unavailable or invalid inference without switching providers. This option only affects the evaluation CLI. Zero API cost excludes local compute.

For comparison, record the model digest, hardware and cold or warm start conditions. Compare precision, recall, instruction agreement, protected identifiers, lost rows and p95 case latency on identical splits and repeat counts. Run each system in a fresh Python process. The JSON and Markdown summaries report `client_peak_rss_mib`, the peak resident memory of the benchmark process through scoring, including interpreter startup and retained results. Linux and macOS report MiB. Other platforms report an unavailable value (JSON null). Separately sample Ollama worker RSS and GPU memory during local inference. Hosted server memory is unavailable to the client.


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

This branch supports guest sessions and optional account keys, string-based CSV processing and paginated review. With the optional Supabase overlay, users can sign up from the workspace. Semantic entity resolution, multi-file reconciliation, persistent model traces in Langfuse and public deployment remain future work.

### MinIO lifecycle check

The [MinIO workflow](.github/workflows/minio.yml) starts the API and Celery worker with the optional storage overlay on a fresh runner. CI builds the MinIO server and client from pinned upstream commits because the original images may be unavailable. It publishes two synthetic CSVs, compares both downloads with their stored candidates and preview hashes, deletes one dataset and verifies that the other remains readable. It then backdates the second dataset by 24 hours and one second and requests normal worker cleanup. Both checks verify the entire bucket inventory and the removed dataset's database records.

Use a disposable project with an empty database and bucket. The test changes synthetic records and invokes the worker's cleanup task. It requires no external AWS account or hosted AI key.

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
