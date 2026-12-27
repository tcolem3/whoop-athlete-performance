# WHOOP Athlete Performance

A personal athletic performance data platform designed to
retrieve, store, and analyze WHOOP fitness and recovery data.

The project separates data synchronization from data analysis
through independent services and restricted database credentials.

## Current checkpoint

**December 26, 2026 (US Eastern time) — Batch 6B / Step 28 validated.**

- Core synchronization code, normalization, persistence, checkpoints and distributed locking are implemented and have passed local regression testing.
- Batch 4 reported 229 passing tests. The subsequent Batch 5A regression suite was reported as passing; the expected total was 237, but the exact final count was not supplied.
- Google Cloud project, billing safeguards, private build staging bucket, build and runtime identities, Artifact Registry and Cloud Build pipeline have been configured.
- The first remote Linux container build succeeded in 41 seconds; its image is published with the tag `smoke-001`. Dependency checking and the offline CLI help smoke test passed during the build.
- **Cloud Run execution remains pending:** the last job listing returned zero items. Create and execute the temporary smoke-test job before marking runtime deployment complete.
- No live WHOOP authorization, cloud database connection, production synchronization schedule, MCP endpoint or ChatGPT connection has been validated.

The repository is maintained as a private personal project. This checkpoint is not a production release.

## Project Objectives

- Retrieve WHOOP recovery, cycle, sleep, and workout data.
- Maintain a historical performance database.
- Automatically synchronize new and updated records.
- Provide read-only access through an MCP server.
- Support personalized athletic performance analysis.
- Minimize infrastructure and recurring hosting costs.
- Protect credentials and sensitive performance data.

## Architecture

Planned production data path (not yet activated):

    WHOOP API
        |
        v
    Independent Synchronization Service
        |
        v
    MongoDB Atlas
        |
        v
    Read-Only MCP Server
        |
        v
    Authorized Analysis Client

The synchronization service and MCP server use separate
database credentials.

The MCP server does not directly contact the WHOOP API
and cannot access stored OAuth tokens.

The operational infrastructure and the data path are separate:

    Local repository / GitHub
        |
        v
    Cloud Build (athlete-builder)
        |   temporary source archive in private Cloud Storage
        v
    Artifact Registry (Linux OCI container image)
        |
        v
    Cloud Run Jobs (athlete-sync; execution pending)
        ^
        |
    Cloud Scheduler (planned)

Cloud Run will obtain only the runtime secrets it needs from Secret Manager.
The future read-only MCP deployment will use its own service identity and
database credentials, independent of the builder and synchronization job.
Container images and builds do not require any live WHOOP credentials.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Primary application language |
| FastAPI | HTTP application and OAuth endpoints |
| HTTPX | WHOOP API communication |
| MongoDB Atlas | Persistent database |
| PyMongo | MongoDB integration |
| Pydantic Settings | Application configuration |
| Cryptography / Fernet | OAuth token encryption |
| Pytest | Automated testing |
| MCP SDK | Installed SDK; server implementation pending |
| Git / GitHub | Source control |
| Docker | Reproducible Linux runtime |
| Google Cloud CLI | Provisioning and deployment from Windows PowerShell |
| Google Cloud Build | Remote image builds and offline smoke tests |
| Artifact Registry | Private image storage and version tags |
| Cloud Storage | Private build-source staging archives |
| Google Cloud IAM | Build and runtime service identities |
| Cloud Logging | Build and future execution logs |
| Google Cloud Billing | Project-level budget alerts and Cloud Run spend cap |
| Google Cloud Run | Job execution platform; smoke execution pending |
| Google Cloud Scheduler | Planned synchronization scheduling |
| Google Secret Manager | Planned production secret storage |

## Project Structure

```text
whoop-athlete-performance/
├── app/
│   ├── database/
│   │   ├── __init__.py
│   │   ├── indexes.py
│   │   ├── mcp_mongodb.py
│   │   ├── mongodb.py
│   │   ├── repositories.py
│   │   ├── sync_lock.py
│   │   ├── sync_state.py
│   │   └── token_store.py
│   ├── mcp/
│   │   └── __init__.py
│   ├── models/
│   │   ├── __init__.py
│   │   └── whoop_models.py
│   ├── sync/
│   │   ├── __init__.py
│   │   ├── backfill.py
│   │   ├── incremental.py
│   │   ├── normalizer.py
│   │   ├── runner.py
│   │   ├── sync_service.py
│   │   ├── token_manager.py
│   │   ├── whoop_auth.py
│   │   ├── whoop_client.py
│   │   ├── whoop_endpoints.py
│   │   ├── whoop_exceptions.py
│   │   └── whoop_routes.py
│   ├── __init__.py
│   ├── config.py
│   └── main.py
├── tests/
│   ├── test_backfill.py
│   ├── test_incremental.py
│   ├── test_indexes.py
│   ├── test_mcp_mongodb.py
│   ├── test_mongodb.py
│   ├── test_normalizer.py
│   ├── test_repositories.py
│   ├── test_runner.py
│   ├── test_sync_integration.py
│   ├── test_sync_lock.py
│   ├── test_sync_service.py
│   ├── test_sync_state.py
│   ├── test_token_manager.py
│   ├── test_token_store.py
│   ├── test_whoop_auth.py
│   ├── test_whoop_client.py
│   ├── test_whoop_endpoints.py
│   ├── test_whoop_models.py
│   ├── test_whoop_refresh.py
│   └── test_whoop_routes.py
├── .dockerignore
├── .env.example
├── .gcloudignore
├── .gitignore
├── cloudbuild.yaml
├── Dockerfile
├── README.md
├── requirements-local.txt
└── requirements.txt
```

The local `.env` and `.venv/` are intentionally omitted from this tracked-file tree.

## Application File Reference

### app/__init__.py

Marks the application directory as a Python package.

No functions or classes.

### app/config.py

Centralized application configuration using environment
variables and Pydantic Settings.

Classes:

- `Settings` - Defines application, MongoDB, WHOOP OAuth,
  synchronization, and encryption configuration.

Functions:

- `get_settings()` - Creates and caches the application
  settings instance.

### app/main.py

Primary FastAPI application entry point. Registers application
routes and the WHOOP OAuth router.

Functions:

- `root()` - Returns basic application status information.
- `health_check()` - Returns application health and
  environment information.

The health endpoint does not independently verify every
external dependency.

## Database Module

### app/database/__init__.py

Marks the database directory as a Python package.

No functions or classes.

### app/database/mongodb.py

Provides the primary MongoDB connection for synchronization
and OAuth token management.

Functions:

- `get_client()` - Creates and caches the synchronization
  MongoDB client.
- `get_database()` - Returns the configured application
  database.
- `ping_database()` - Verifies MongoDB connectivity.

### app/database/mcp_mongodb.py

Provides a separate MongoDB connection for the MCP service.

Uses restricted read-only credentials and does not fall back
to synchronization credentials.

Functions:

- `get_mcp_client()` - Creates and caches the dedicated MCP
  MongoDB client. Raises an error if its URI is missing.
- `get_mcp_database()` - Returns the configured database
  using the MCP client.
- `ping_mcp_database()` - Verifies MCP database connectivity.

### app/database/token_store.py

Encrypts and persists WHOOP OAuth credentials in MongoDB.

Functions:

- `get_cipher()` - Creates the Fernet encryption cipher.
- `encrypt_token()` - Encrypts a plaintext OAuth token.
- `decrypt_token()` - Decrypts a stored OAuth token.
- `save_tokens()` - Encrypts and stores access and refresh
  tokens with expiration metadata.
- `load_tokens()` - Retrieves and decrypts stored OAuth
  tokens.
- `delete_tokens()` - Removes locally stored OAuth tokens.
  Does not revoke authorization with WHOOP.

### app/database/indexes.py

Creates indexes for the four permitted WHOOP record collections, using the
synchronization database connection by default.

- `ensure_indexes()` - Creates and returns the names of per-user creation-time,
  update-time, and unique WHOOP-identifier indexes; adds an activity-start
  index for cycle, sleep and workout collections. Does not index token storage
  or unrelated collections.

### app/database/repositories.py

Separates read-only data retrieval from synchronization writes. Both repositories
validate collection names, and default to separate MongoDB connections.
Documents are keyed by a composite user/WHOOP-record identifier. The raw source
payload is retained in storage but excluded by the read repository's projections.

Functions:

- `validate_collection()` - Rejects unsupported collection names.

Classes:

- `WhoopWriteRepository` - Database persistence with synchronization credentials.
  - `__init__()` - Receives an optional database dependency or opens the sync database.
  - `upsert_record()` - Normalizes an individual record and atomically inserts or
    updates it only when the stored update timestamp is absent or no newer than
    the incoming timestamp. Returns a PyMongo update result. Stale records do
    not replace newer values.
  - `upsert_records()` - Streams an iterable of records through individual
    upserts and reports processed, inserted, matched and modified counts.
- `WhoopReadRepository` - Read-only retrieval with isolated MCP credentials.
  - `__init__()` - Receives an optional database dependency or opens the MCP database.
  - `get_record()` - Retrieves one record by user and WHOOP identifier.
  - `get_latest()` - Returns the latest created record for a user, with a stable
    identifier tie-breaker.
  - `get_records()` - Returns bounded, sorted results for a user and optional
    timezone-aware creation-date interval (start inclusive, end exclusive).
    Validates date bounds and query limits (maximum 1,000 records).

### app/database/sync_state.py

Stores independent checkpoints for synchronization mode/scope and data type.
Successful progress is advanced after an entire window finishes, not after a
partially completed API page or write. This allows retries and recovery.

Functions:

- `utc_datetime()` - Converts an aware datetime to UTC; rejects naive datetimes.

Classes:

- `SyncStateRepository` - Persists synchronization progress and status.
  - `__init__()` - Sets up the synchronization database dependency.
  - `_key()` - Builds and validates a checkpoint identity.
  - `get_checkpoint()` - Retrieves persisted progress for a checkpoint identity.
  - `mark_started()` - Records the beginning of a synchronization attempt.
  - `mark_success()` - Records successful window completion and advances the
    completion watermark monotonically.
  - `mark_failed()` - Records failure without incorrectly advancing completed progress.

### app/database/sync_lock.py

Uses a MongoDB-backed, owner-specific lease to coordinate independent Cloud Run
job executions. Acquisition and expiration comparisons use the database server
clock; owner identifiers are unique for each lease. The planned lock document
is stored in `sync_locks` under the global synchronization identity.

Classes:

- `SyncAlreadyRunning` - Indicates a conflicting, unexpired synchronization lease.
- `SyncLeaseLost` - Indicates that the job no longer owns the lease.
- `SyncLease` - Coordinates acquisition and owner-checked release.
  - `__init__()` - Sets up the database, lease duration and owner identity.
  - `acquire()` - Atomically obtains an available or expired lease; treats
    duplicate-key contention as unavailable.
  - `release()` - Releases only a lease owned by this instance.
  - `__enter__()` - Acquires the lease before synchronization; rejects contention.
  - `__exit__()` - Attempts release even on errors, and detects lease loss;
    preserves an existing exception rather than masking it.

The default lease is 45 minutes. Production task timeouts must be shorter
(planned 20 minutes). There is no heartbeat or fencing token yet; expiration is
not a substitute for enforcing the runtime deadline. Do not run live local
sync concurrently with cloud sync or perform concurrent local OAuth
authorization/refresh operations.

## Data Models

### app/models/__init__.py

Marks the models directory as a Python package. No functions or classes.

### app/models/whoop_models.py

Pydantic models validate WHOOP records and retain additional source metrics.
Timestamps are timezone-aware and normalized to UTC; unfinished activities and
pending scores are represented without inventing unavailable values.

Classes:

- `WhoopRecord` - Shared record fields and timestamp validation.
  - `normalize_timestamp()` - Normalizes a record timestamp to UTC.
- `WhoopActivityRecord` - Shared fields for time-interval activities.
  - `normalize_activity_timestamp()` - Normalizes activity timestamps.
  - `validate_interval()` - Validates start/end chronology.
- `RecoveryRecord` - Recovery data associated with a physiological cycle.
- `CycleRecord` - Physiological cycle record.
- `SleepRecord` - Sleep or nap activity record.
- `WorkoutRecord` - Workout activity record.

The model registry maps the supported record types to their validation models.

## Synchronization Module

### app/sync/__init__.py

Marks the synchronization directory as a Python package.

No functions or classes.

### app/sync/whoop_auth.py

Implements WHOOP OAuth authorization and token exchange.

Classes:

- `WhoopTokenError` - Represents OAuth token operation
  failures.

Functions:

- `generate_state()` - Generates a secure OAuth state value.
- `build_authorization_url()` - Constructs the WHOOP OAuth
  authorization URL with the requested scopes.
- `exchange_authorization_code()` - Exchanges an OAuth
  authorization code for access and refresh tokens.
- `refresh_access_token()` - Exchanges a refresh token for
  renewed OAuth credentials.

### app/sync/whoop_routes.py

Defines the local HTTP endpoints for initiating and completing
WHOOP OAuth authorization.

Functions:

- `login()` - Generates OAuth state, sets a state cookie,
  and redirects the user to WHOOP authorization.
- `callback()` - Validates OAuth state, processes the
  authorization response, exchanges the authorization code,
  and stores the resulting encrypted credentials.

Routes:

- `GET /oauth/login`
- `GET /oauth/callback`

OAuth state is currently stored in process memory.
The implementation is intended for local development.

### app/sync/token_manager.py

Manages token expiration and automatic credential refresh.

Functions:

- `token_needs_refresh()` - Determines whether an access
  token has expired or is approaching expiration.
- `get_valid_access_token()` - Retrieves a usable access
  token, refreshing and storing credentials when necessary.

Refresh operations use a process-local lock.

### app/sync/whoop_exceptions.py

Defines application-specific exceptions for WHOOP API
communication.

Classes:

- `WhoopAPIError` - Base API exception with an optional
  HTTP status code.
  - `__init__()` - Initializes the exception and status code.
- `WhoopAuthenticationError` - Represents rejected
  authentication or authorization.
- `WhoopRateLimitError` - Represents an API rate limit.
  - `__init__()` - Initializes the exception with HTTP
    status 429 and an optional retry delay.
- `WhoopConnectionError` - Represents network failures.
- `WhoopResponseError` - Represents malformed or unexpected
  API responses.
- `WhoopPaginationError` - Represents invalid or unsafe
  pagination behavior.

### app/sync/whoop_client.py

Provides authenticated HTTP communication with the WHOOP API.

Handles request timeouts, bounded retries, rate limits,
authentication errors, and response validation.

Classes:

- `WhoopClient` - Central HTTP client for WHOOP API requests.
  - `__init__()` - Configures the HTTP client, timeout,
    retry limit, and optional test transport.
  - `close()` - Releases HTTP client resources.
  - `__enter__()` - Enables context manager usage.
  - `__exit__()` - Closes the client when leaving a context.
  - `_get_retry_delay()` - Calculates the retry delay from
    response headers or exponential backoff.
  - `get()` - Executes authenticated GET requests and
    validates API responses.

Default configuration:

- API version: v2
- Request timeout: 15 seconds
- Maximum retries: 3
- Maximum retry delay: 60 seconds

### app/sync/whoop_endpoints.py

Provides collection-specific retrieval methods for WHOOP
performance records.

Handles date filtering, pagination, record validation, and
pagination loop prevention.

Functions:

- `format_timestamp()` - Converts timezone-aware timestamps
  into UTC API-compatible strings.
- `build_query_params()` - Builds and validates date-range
  and pagination query parameters.

Classes:

- `WhoopEndpoints` - Collection retrieval interface.
  - `__init__()` - Receives a configured WHOOP HTTP client.
  - `iter_records()` - Iterates through paginated API
    records without loading the entire dataset into memory.
  - `iter_recovery()` - Retrieves recovery records.
  - `iter_cycles()` - Retrieves physiological cycle records.
  - `iter_sleep()` - Retrieves sleep records.
  - `iter_workouts()` - Retrieves workout records.

Collection endpoints:

| Data | Endpoint |
|---|---|
| Recovery | `/recovery` |
| Cycles | `/cycle` |
| Sleep | `/activity/sleep` |
| Workouts | `/activity/workout` |

Endpoint behavior is currently mock-tested and has not been
validated against live WHOOP data.

### app/sync/normalizer.py

Converts validated source records into the normalized MongoDB document format.

- `normalize_record()` - Selects the validation model, normalizes timestamps
  and identifiers, preserves permitted additional metrics and an independent
  raw payload copy, and adds synchronization metadata. Does not mutate the
  caller's original payload.

### app/sync/sync_service.py

Coordinates paginated data retrieval, database writes and checkpoint progress.
Independent data types can resume separately; global API failures can defer
remaining collections instead of repeatedly attempting the same failing API.

Functions:

- `empty_summary()` - Creates a zeroed synchronization summary.
- `iter_windows()` - Splits an aware date interval into bounded consecutive windows.
- `run_sync_plan()` - Executes the independent plans for each supported data type,
  aggregates results and handles collection-specific or global failures.

Classes:

- `SyncService` - Orchestrates endpoint, repository and state interactions.
  - `__init__()` - Receives the endpoint, write repository and checkpoint dependencies.
  - `_iter_records()` - Selects the appropriate data-type iterator.
  - `sync_window()` - Streams one window of records, upserts them and updates
    its checkpoint only on successful completion.

### app/sync/backfill.py

Imports a fixed historical UTC date range in bounded resumable windows.

- `make_backfill_scope()` - Derives a stable checkpoint scope from the exact
  requested historical date range.
- `run_backfill()` - Imports historical records and resumes incomplete
  collections/windows without replaying already completed work unnecessarily.

### app/sync/incremental.py

Refreshes recent data and repairs gaps after interruptions.

- `run_incremental()` - Synchronizes from the previous checkpoint with an
  overlap; catches up missed intervals in bounded windows.
- `run_reconciliation()` - Rechecks a recent rolling history window to catch
  revised or delayed records using independent reconciliation progress.

The current design uses a 72-hour incremental overlap, bounded 30-day windows,
and a nightly reconciliation covering the previous 30 days. Scheduling at
30-minute intervals and nightly reconciliation remain planned, not active.
The overlap plus atomic upserts reduces duplicate/stale writes; live provider
pagination and historical availability still require validation.

### app/sync/runner.py

Command-line entry point for manually or remotely running synchronization.
Requires explicit execution authorization via `--execute`; merely opening the
help page is safe and does not need database or WHOOP credentials.

- `parse_timestamp()` - Parses a UTC date or timezone-aware ISO timestamp.
- `positive_int()` - Validates positive integer command-line options.
- `make_parser()` - Constructs the CLI and its supported job modes/options.
- `run_job()` - Acquires the global synchronization lease, constructs the API
  client and repository/state services, and dispatches the requested mode.
- `main()` - Parses the request, reports a sanitized summary/error, and returns an
  exit status (0 success; 1 execution failure; 2 argument error).

Safe inspection:

```powershell
python -m app.sync.runner --help
```

Documented execution syntax (reference only; do not run with real credentials
until the live authorization, provider terms, network and security gates pass):

```powershell
python -m app.sync.runner --execute incremental
python -m app.sync.runner --execute backfill --start 2026-01-01 --end 2026-02-01
python -m app.sync.runner --execute reconcile
```

Use explicit scope and the same date range to resume a historical backfill.
The scheduler will invoke the approved production modes only after deployment
configuration and live authorization are validated.

## MCP Module

### app/mcp/__init__.py

Marks the MCP directory as a Python package.

Reserved for the future MCP server and analytical tools.

No functions or classes.

## Automated Test File Reference

### tests/test_mongodb.py

Integration tests for the synchronization database connection.

- `test_database_operations()` - Verifies MongoDB insert,
  retrieval, update, and deletion operations using test data.

### tests/test_mcp_mongodb.py

Unit tests for the isolated MCP database connection.

Fixtures:

- `clear_client_cache()` - Resets cached clients between tests.
- `settings()` - Supplies synthetic application settings.
- `mock_client()` - Replaces the MongoDB client constructor.

Tests:

- `test_uses_mcp_credentials()` - Verifies dedicated
  MCP credentials are used.
- `test_missing_mcp_uri_fails_closed()` - Prevents fallback
  to synchronization credentials.
- `test_client_is_cached()` - Verifies client reuse.
- `test_selects_correct_database()` - Verifies database
  selection.
- `test_ping_database()` - Validates connectivity response
  handling.

### tests/test_token_store.py

Tests encrypted OAuth token persistence.

Fixtures:

- `test_collection()` - Isolates token storage tests in a
  dedicated test collection.

Tests:

- `test_token_storage_lifecycle()` - Verifies token storage,
  retrieval, encryption, and deletion.
- `test_missing_tokens()` - Verifies missing-token handling.

### tests/test_token_manager.py

Tests access-token expiration and automatic refresh behavior.

Helpers:

- `make_tokens()` - Creates synthetic token records with
  configurable expiration times.

Tests:

- `test_token_expiration()` - Tests token expiration thresholds.
- `test_valid_token()` - Verifies valid tokens are reused.
- `test_expired_token()` - Verifies expired tokens are refreshed.
- `test_missing_tokens()` - Verifies missing-token handling.
- `test_failed_refresh()` - Verifies refresh failure handling.
- `test_preserve_scope()` - Preserves existing scopes when
  a refresh response omits them.

### tests/test_whoop_auth.py

Tests OAuth authorization code exchange using mocked responses.

- `test_successful_token_exchange()` - Verifies successful
  authorization code exchange.
- `test_invalid_authorization_code()` - Verifies rejected
  authorization codes are handled.
- `test_connection_failure()` - Verifies network error handling.
- `test_incomplete_token_response()` - Verifies required
  OAuth token fields are validated.

### tests/test_whoop_refresh.py

Tests OAuth refresh-token exchange using mocked responses.

Helpers:

- `make_response()` - Constructs synthetic HTTP responses.

Tests:

- `test_successful_refresh()` - Verifies successful refresh.
- `test_rejected_refresh_token()` - Verifies rejected
  refresh credentials are handled.
- `test_refresh_connection_failure()` - Verifies network
  error handling.
- `test_invalid_refresh_response()` - Validates refresh
  response fields.
- `test_malformed_json_response()` - Handles invalid JSON.

### tests/test_whoop_routes.py

Tests the local OAuth HTTP endpoints.

Fixtures and helpers:

- `client()` - Creates a FastAPI test client.
- `initiate_login()` - Initiates a synthetic OAuth login.
- `make_tokens()` - Creates synthetic OAuth credentials.

Tests:

- `test_login_redirect()` - Verifies the authorization redirect.
- `test_missing_state()` - Rejects missing OAuth state.
- `test_invalid_state()` - Rejects mismatched OAuth state.
- `test_expired_state()` - Rejects expired OAuth state.
- `test_missing_authorization_code()` - Rejects incomplete
  authorization callbacks.
- `test_authorization_denied()` - Handles denied authorization.
- `test_successful_callback()` - Verifies successful callbacks.
- `test_state_replay()` - Prevents reuse of OAuth state.
- `test_token_exchange_failure()` - Handles token exchange
  failures.
- `test_token_storage_failure()` - Handles persistence failures.

### tests/test_whoop_client.py

Tests WHOOP HTTP communication using synthetic API responses.

Fixtures:

- `mock_dependencies()` - Replaces token retrieval and retry
  delays with controlled test dependencies.

Tests:

- `test_successful_request()` - Verifies URL construction,
  authorization headers, query parameters, and JSON responses.
- `test_authentication_failure()` - Handles HTTP 401 and 403.
- `test_rate_limit_retry()` - Verifies retry-after handling.
- `test_long_rate_limit_delay()` - Rejects excessive wait times.
- `test_rate_limit_exhausted()` - Verifies bounded rate-limit
  retries.
- `test_server_error_retry()` - Retries temporary server errors.
- `test_server_error_exhausted()` - Verifies server retry limits.
- `test_connection_failure()` - Handles network failures.
- `test_connection_retry()` - Verifies recovery from temporary
  network failures.
- `test_non_retryable_error()` - Avoids retrying permanent
  client errors.
- `test_invalid_json()` - Rejects malformed JSON.
- `test_invalid_response_type()` - Rejects unexpected payloads.
- `test_invalid_endpoint()` - Rejects unsafe endpoint strings.
- `test_negative_retry_count()` - Rejects invalid configuration.
- `test_context_manager_closes_client()` - Verifies resource
  cleanup.

### tests/test_whoop_endpoints.py

Tests collection retrieval, date filtering, and pagination.

Fixtures:

- `api_client()` - Supplies a mocked WHOOP API client.
- `endpoints()` - Creates a collection retrieval interface.

Tests:

- `test_format_timestamp()` - Verifies UTC timestamp formatting.
- `test_timestamp_timezone_conversion()` - Converts timestamps
  from other timezones.
- `test_naive_timestamp_rejected()` - Rejects timestamps
  without timezone information.
- `test_default_query_params()` - Verifies default parameters.
- `test_date_range_query_params()` - Verifies date filtering.
- `test_invalid_page_size()` - Rejects unsupported page sizes.
- `test_invalid_date_range()` - Rejects reversed date ranges.
- `test_single_page()` - Verifies single-page retrieval.
- `test_multiple_pages()` - Verifies multi-page retrieval.
- `test_empty_page()` - Handles empty collections.
- `test_empty_intermediate_page()` - Continues pagination
  through empty intermediate pages.
- `test_repeated_pagination_token()` - Prevents pagination loops.
- `test_invalid_pagination_token()` - Rejects malformed tokens.
- `test_invalid_records()` - Rejects malformed record payloads.
- `test_maximum_page_limit()` - Enforces a pagination safety limit.
- `test_endpoint_selection()` - Verifies collection endpoint
  selection.
- `test_date_filters_preserved_across_pages()` - Preserves
  date filters throughout pagination.

### tests/test_backfill.py

Tests date-scoped historical synchronization, checkpoint reuse and restart behavior.

- `service()` - Supplies a synchronization service with test-controlled dependencies.
- `test_backfill_scope_uses_utc()` - Checks backfill scope uses utc.
- `test_different_date_ranges_have_independent_scopes()` - Checks different date ranges have independent scopes.
- `test_invalid_backfill_range()` - Checks invalid backfill range.
- `test_initial_backfill()` - Checks initial backfill.
- `test_resume_backfill()` - Checks resume backfill.
- `test_completed_backfill_is_skipped()` - Checks completed backfill is skipped.
- `test_interrupted_backfill_can_resume()` - Checks interrupted backfill can resume.

### tests/test_incremental.py

Tests incremental windows, overlap, downtime catch-up and independent reconciliation.

- `service()` - Supplies a synchronization service with test-controlled dependencies.
- `test_first_incremental_run()` - Checks first incremental run.
- `test_normal_incremental_overlap()` - Checks normal incremental overlap.
- `test_extended_downtime_recovery()` - Checks extended downtime recovery.
- `test_long_downtime_split_into_windows()` - Checks long downtime split into windows.
- `test_independent_collection_checkpoints()` - Checks independent collection checkpoints.
- `test_future_checkpoint_is_rejected()` - Checks future checkpoint is rejected.
- `test_invalid_incremental_configuration()` - Checks invalid incremental configuration.
- `test_nightly_reconciliation()` - Checks nightly reconciliation.
- `test_custom_reconciliation_window()` - Checks custom reconciliation window.

### tests/test_indexes.py

Tests collection indexes, access isolation and indexed query fields.

- `database()` - Supplies an isolated or mocked database for the test file.
- `test_all_collections_indexed()` - Checks all collections indexed.
- `test_recovery_index_count()` - Checks recovery index count.
- `test_activity_index_count()` - Checks activity index count.
- `test_created_at_index()` - Checks created at index.
- `test_updated_at_index()` - Checks updated at index.
- `test_unique_whoop_identifier_index()` - Checks unique whoop identifier index.
- `test_activity_start_index()` - Checks activity start index.
- `test_recovery_has_no_activity_start_index()` - Checks recovery has no activity start index.
- `test_index_creation_uses_sync_connection()` - Checks index creation uses sync connection.
- `test_sensitive_collections_not_indexed()` - Checks sensitive collections not indexed.

### tests/test_normalizer.py

Tests validated record conversion, metadata, raw payload retention and composite identifiers.

- `make_recovery()` - Builds a synthetic recovery payload.
- `make_activity()` - Builds a synthetic activity payload.
- `test_normalize_recovery()` - Checks normalize recovery.
- `test_normalize_activity()` - Checks normalize activity.
- `test_raw_payload_preserved()` - Checks raw payload preserved.
- `test_original_payload_not_modified()` - Checks original payload not modified.
- `test_raw_payload_independent()` - Verifies the stored raw payload is independent of the source object.
- `test_normalized_timestamps()` - Checks normalized timestamps.
- `test_sync_metadata()` - Checks sync metadata.
- `test_unsupported_record_type()` - Checks unsupported record type.
- `test_invalid_record()` - Checks invalid record.
- `test_additional_metrics_preserved()` - Checks additional metrics preserved.
- `test_composite_identifier_is_user_specific()` - Checks composite identifier is user specific.

### tests/test_repositories.py

Tests allowed collections, connection separation, upserts, bounded read queries and token exclusion.

- `make_recovery()` - Builds a synthetic recovery payload.
- `database()` - Supplies an isolated or mocked database for the test file.
- `collection()` - Supplies the test collection dependency.
- `make_update_result()` - Constructs a synthetic PyMongo update result.
- `test_allowed_collections()` - Checks allowed collections.
- `test_disallowed_collections()` - Checks disallowed collections.
- `test_write_repository_uses_sync_connection()` - Checks write repository uses sync connection.
- `test_read_repository_uses_mcp_connection()` - Checks read repository uses mcp connection.
- `test_upsert_record()` - Checks upsert record.
- `test_upsert_multiple_records()` - Checks upsert multiple records.
- `test_empty_upsert()` - Checks empty upsert.
- `test_upsert_accepts_generator()` - Checks upsert accepts generator.
- `test_get_record()` - Checks get record.
- `test_get_missing_record()` - Checks get missing record.
- `test_get_latest()` - Checks get latest.
- `test_get_records()` - Checks get records.
- `test_get_records_date_range()` - Checks get records date range.
- `test_invalid_query_limit()` - Checks invalid query limit.
- `test_invalid_date_range()` - Checks invalid date range.
- `test_timezone_required()` - Checks timezone required.
- `test_read_repository_rejects_tokens()` - Checks read repository rejects tokens.
- `test_write_repository_rejects_tokens()` - Checks write repository rejects tokens.
- `test_read_repository_has_no_write_methods()` - Checks read repository has no write methods.

### tests/test_runner.py

Tests CLI parsing, safe execution gating, dispatch, exit status and distributed lock handling.

- `test_timestamp_parsing()` - Checks timestamp parsing.
- `test_naive_timestamp_rejected()` - Checks naive timestamp rejected.
- `test_execution_requires_explicit_flag()` - Verifies live job execution requires the explicit execution flag.
- `test_invalid_backfill_range()` - Checks invalid backfill range.
- `test_job_dispatch()` - Checks job dispatch.
- `test_job_exit_codes()` - Checks job exit codes.
- `test_unexpected_exception_is_sanitized()` - Verifies unexpected failure output is sanitized.
- `test_lock_contention_prevents_api_client()` - Verifies lock contention prevents construction of an API client.

### tests/test_sync_integration.py

Integration tests against isolated temporary MongoDB collections using synthetic WHOOP records and controlled failures.

- `IsolatedDatabase` - Redirects operations to isolated temporary test collections.
  - `__init__()` - Initializes the isolation wrapper.
  - `__getitem__()` - Maps logical collection names to unique test collections.
  - `cleanup()` - Drops the temporary test collections.
- `database()` - Supplies an isolated or mocked database for the test file.
- `service()` - Supplies a synchronization service with test-controlled dependencies.
- `make_recovery()` - Builds a synthetic recovery payload.
- `test_sync_and_replay()` - Verifies synchronization replay is idempotent.
- `test_partial_failure_and_retry()` - Verifies checkpoint-safe replay after partial failure.
- `test_stale_record_cannot_overwrite_newer_record()` - Verifies older updates cannot overwrite newer stored records.
- `test_distributed_lock_contention()` - Verifies that a second lease cannot acquire an active lock.
- `test_expired_lock_ownership()` - Verifies expired lease takeover and owner-checked release.

### tests/test_sync_lock.py

Tests lease validation, contention and safe context-manager release.

- `test_invalid_lease_duration()` - Checks invalid lease duration.
- `test_duplicate_key_means_lock_occupied()` - Verifies duplicate-key acquisition contention is treated as an occupied lease.
- `test_context_manager_releases_on_failure()` - Verifies that an exception still causes owner-checked lease release.

### tests/test_sync_service.py

Tests streaming persistence, window planning, summaries, checkpoints and failure handling.

- `service()` - Supplies a synchronization service with test-controlled dependencies.
- `test_empty_summary()` - Checks empty summary.
- `test_iter_windows()` - Checks iter windows.
- `test_empty_date_range()` - Checks empty date range.
- `test_invalid_windows()` - Checks invalid windows.
- `test_sync_window_success()` - Checks sync window success.
- `test_failure_during_streaming()` - Checks failure during streaming.
- `test_checkpoint_persistence_failure()` - Checks checkpoint persistence failure.
- `test_failure_tracking_preserves_original_error()` - Verifies checkpoint-tracking failures do not mask the original error.
- `test_invalid_sync_window()` - Checks invalid sync window.
- `test_successful_sync_plan()` - Checks successful sync plan.
- `test_partial_failure_continues_other_collections()` - Checks partial failure continues other collections.
- `test_global_api_failure_defers_remaining_collections()` - Verifies global API failure defers remaining collections.
- `test_skip_completed_collection()` - Verifies a completed collection is skipped on resume.

### tests/test_sync_state.py

Tests UTC conversion, checkpoint identity, retrieval and status updates.

- `database()` - Supplies an isolated or mocked database for the test file.
- `collection()` - Supplies the test collection dependency.
- `repository()` - Constructs a test checkpoint repository.
- `test_utc_datetime_conversion()` - Checks utc datetime conversion.
- `test_naive_datetime_rejected()` - Checks naive datetime rejected.
- `test_missing_checkpoint()` - Checks missing checkpoint.
- `test_checkpoint_timezone()` - Checks checkpoint timezone.
- `test_invalid_checkpoint_key()` - Checks invalid checkpoint key.
- `test_mark_started()` - Verifies start-state recording.
- `test_mark_success()` - Verifies successful checkpoint updates.
- `test_mark_failed()` - Verifies failure tracking without advancing completed progress.

### tests/test_whoop_models.py

Tests all four record models, field validation, timestamp normalization and handling of incomplete/pending data.

- `make_base_record()` - Builds common synthetic WHOOP record fields.
- `make_activity_record()` - Builds synthetic activity-record fields.
- `test_recovery_record()` - Checks recovery record.
- `test_cycle_record()` - Checks cycle record.
- `test_sleep_record()` - Checks sleep record.
- `test_workout_record()` - Checks workout record.
- `test_timestamps_normalized_to_utc()` - Checks timestamps normalized to utc.
- `test_timezone_required()` - Checks timezone required.
- `test_invalid_activity_interval()` - Checks invalid activity interval.
- `test_unfinished_cycle()` - Checks unfinished cycle.
- `test_pending_score()` - Checks pending score.
- `test_additional_fields_preserved()` - Checks additional fields preserved.
- `test_invalid_user_id()` - Checks invalid user id.
- `test_sleep_identifier_formats()` - Checks sleep identifier formats.
- `test_missing_required_identifier()` - Checks missing required identifier.
- `test_record_model_registry()` - Checks record model registry.

## Root Configuration Files

### .env.example

Documents the application's environment variables using
non-sensitive placeholders.

### .gitignore

Prevents credentials, local environments, generated files,
logs, and other sensitive or unnecessary files from being
committed to Git.

### requirements-local.txt

Contains the dependency snapshot from the local Python
development environment.

This is the Windows development dependency snapshot. It includes testing and
platform-specific packages, and should not be used directly for Linux images.

### requirements.txt

Portable production direct dependency pins derived from the local environment.
Pip resolves transitive dependencies during the build. This is not a fully
locked cross-platform dependency manifest; the current Linux build passed.

### Dockerfile

Builds a Python 3.14 slim Linux image, installs production dependencies, runs
`pip check`, copies application code and runs the CLI as a non-root user.
The entrypoint is `python -m app.sync.runner`; default arguments are `--help`
so accidental startup does not trigger a live synchronization.

### .dockerignore

Allowlist-style Docker build context: Dockerfile, requirements and app source.
Excludes local environments, credential files, keys, logs, caches and other
unneeded files. Does not substitute for keeping credentials out of source code.

### .gcloudignore

Allowlist-style upload rules for Google Cloud Build. Includes the above source
inputs plus `cloudbuild.yaml`. Preview uploads with
`gcloud meta list-files-for-upload` before submitting a build.

### cloudbuild.yaml

Defines the remote build pipeline:
- `build-image` - Builds the Dockerfile and tags the image with `_IMAGE`.
- `validate-dependencies` - Runs `pip check` inside the container with networking disabled.
- `validate-sync-runner` - Runs CLI help with networking disabled, without live credentials.
- `images` - Publishes the image to Artifact Registry only after successful steps.
- `options.logging` - Routes build logs to Cloud Logging.
- `timeout` - Limits a build to 900 seconds.

### README.md

Provides project architecture, file documentation,
development instructions, security information, and the
implementation roadmap.

## Environment Variables

| Variable | Purpose |
|---|---|
| APP_NAME | Application display name |
| APP_ENV | Application environment |
| APP_HOST | Local application host |
| APP_PORT | Local application port |
| MONGODB_URI | Synchronization database connection |
| MONGODB_MCP_URI | Restricted MCP database connection |
| MONGODB_DATABASE | Application database name |
| WHOOP_CLIENT_ID | WHOOP OAuth application identifier |
| WHOOP_CLIENT_SECRET | WHOOP OAuth application secret |
| WHOOP_REDIRECT_URI | OAuth callback URL |
| SYNC_INTERVAL_MINUTES | Planned synchronization frequency |
| TOKEN_ENCRYPTION_KEY | Fernet token encryption key |

Never commit actual environment credentials.

## Local Development

Development environment:

- Windows PowerShell
- Python 3.14
- Python virtual environment
- MongoDB Atlas

Create and activate a virtual environment:

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1

Install local dependencies:

    python -m pip install -r requirements-local.txt

Create a local environment configuration:

    Copy-Item .env.example .env

Populate the required credentials locally.

Generate a Fernet encryption key when setting up a new
environment:

    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

Do not replace an existing encryption key without planning
the migration of encrypted credentials.

Start the local FastAPI server:

    python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --no-access-log

Local endpoints:

- http://127.0.0.1:8000/
- http://127.0.0.1:8000/health
- http://localhost:8000/oauth/login
- http://localhost:8000/oauth/callback

Live authorization should remain disabled until the applicable
data-use requirements have been reviewed.

## Testing

Run the complete regression suite:

    python -m pytest -q

Check dependency compatibility:

    python -m pip check

Most tests use synthetic data and mocked dependencies.

Database integration tests require a configured MongoDB
connection and perform controlled test writes.

WHOOP API tests do not require live WHOOP authorization.

The synthetic regression suite does not establish live API compatibility.
The initial remote build additionally verified that dependencies resolve in
Linux, `pip check` passes, and the CLI help starts without network access.
These smoke checks are not a substitute for running the full regression suite.

## Cloud deployment and operations

### Provisioned resources

| Resource | Name / configuration | Status |
|---|---|---|
| Google Cloud project | `athlete-performance-519002` | Created |
| Region | `us-east1` | Selected for initial deployment; verify Atlas region before live sync |
| Artifact Registry | `athlete-performance` (Docker) | Created |
| Source staging bucket | `gs://athlete-performance-519002-build-source` | Private, uniform bucket-level access and public access prevention |
| Builder service account | `athlete-builder@athlete-performance-519002.iam.gserviceaccount.com` | Created, scoped permissions |
| Sync runtime service account | `athlete-sync@athlete-performance-519002.iam.gserviceaccount.com` | Created; runtime secret access pending |
| First image | `us-east1-docker.pkg.dev/athlete-performance-519002/athlete-performance/sync:smoke-001` | Build succeeded; reported size 63,411,901 bytes |
| Billing | Project budget plus Cloud Run spend cap | Configured |
| Cloud Run jobs | Temporary smoke test then production jobs | Not yet listed at checkpoint |
| Secret Manager | Approved runtime secrets only | Pending |
| Cloud Scheduler | Incremental and reconciliation schedules | Pending |
| MCP runtime identity and scheduler identity | Separate service accounts | Planned |

Cloud Build, Artifact Registry, Cloud Run, IAM, Storage and Logging APIs were
enabled. Additional APIs and permissions should be introduced only when needed.

### Identity and access

- The interactive Google identity provisions resources and submits builds.
- The custom builder has Artifact Registry Writer on the image repository,
  Storage Object Viewer on the staging bucket and Logs Writer at project
  scope. The interactive user has Service Account User on the builder.
- The builder does not receive WHOOP or MongoDB credentials or Secret Manager access.
- Cloud Run uses the separate sync identity; grant it access only to its
  designated secret versions/secret resources when configuring production.
- The future MCP identity must never receive synchronization or OAuth credentials.
- The scheduler should receive permission to invoke only the intended jobs.
- Do not generate downloadable service-account keys for these workloads. Use
  service identities and scoped IAM bindings.
- Confirm deployed IAM policies and data access restrictions before production.

### Submit a remote build from Windows PowerShell

No local Docker installation or dedicated machine is necessary. The project
uses the installed Google Cloud CLI and remotely managed build workers.
Sign in with the intended Google account (`gcloud auth login`) if needed.

From the repository root, set variables for the current PowerShell session:

```powershell
$Project = "athlete-performance-519002"
$Region = "us-east1"
$BuildAccount = "athlete-builder@$Project.iam.gserviceaccount.com"
$Bucket = "gs://$Project-build-source"
$ActiveUser = (gcloud config get-value account).Trim()
$SyncAccount = "athlete-sync@$Project.iam.gserviceaccount.com"
$Image = "$Region-docker.pkg.dev/$Project/athlete-performance/sync:smoke-001"
gcloud config get-value project
gcloud meta list-files-for-upload
```

Choose a new, unique image tag for subsequent builds so previous images remain
identifiable. Use the same image reference to deploy that specific revision.
The `smoke-001` first build is already published; rebuilding is not required to
perform the initial Cloud Run smoke test.

```powershell
gcloud builds submit . --config=cloudbuild.yaml --region=$Region --service-account="projects/$Project/serviceAccounts/$BuildAccount" --gcs-source-staging-dir="$Bucket/source" --substitutions="_IMAGE=$Image" --project=$Project
gcloud artifacts docker images list "$Region-docker.pkg.dev/$Project/athlete-performance" --include-tags --project=$Project
```

The initial build uploaded 30 files (59.4 KiB before compression) and succeeded
in 41 seconds. The application image was about 63.4 MB. Check the output for
SUCCESS and the expected image tag. Build logs can be viewed in Cloud Logging
or in the Cloud Build history for the selected project/region.

### Next checkpoint: deploy a temporary Cloud Run smoke job

These commands are planned, not yet confirmed as executed. First verify the
correct project, region and existing jobs. Do not supply real credentials.

```powershell
gcloud run jobs list --region=$Region --project=$Project
gcloud iam service-accounts add-iam-policy-binding $SyncAccount --member="user:$ActiveUser" --role="roles/iam.serviceAccountUser" --project=$Project
gcloud run jobs create athlete-sync-smoke --image=$Image --region=$Region --project=$Project --service-account=$SyncAccount --tasks=1 --parallelism=1 --max-retries=0 --task-timeout=60s --cpu=1 --memory=512Mi --args=--help
gcloud run jobs execute athlete-sync-smoke --region=$Region --project=$Project --wait
gcloud run jobs logs read athlete-sync-smoke --region=$Region --project=$Project --limit=40 --order=asc
```

If the job already exists, inspect its configuration instead of creating a
duplicate. A successful execution and expected help output establish that
the image runs on Cloud Run. The smoke job does not prove live connectivity
or data retrieval. Remove the temporary smoke job after its result is recorded,
before attaching production secrets to the runtime identity.

### Production configuration (planned)

| Setting | Initial target |
|---|---|
| Tasks and parallelism | 1 each per execution |
| Job timeout | 20 minutes (shorter than 45-minute lease) |
| Job retries | 0 initially |
| CPU and RAM | Initially assess 1 vCPU / 512 MiB with measured workloads |
| Incremental schedule | Every 30 minutes |
| Reconciliation schedule | Nightly; rolling 30-day window |
| Backfill | Explicitly initiated, scoped dates, no automatic uncontrolled run |
| Secrets | Secret Manager; inject only required runtime variables |
| Networking | Verify secure Atlas access and related costs before live deployment |

The one-task/one-parallelism setting is per execution, not a guarantee that
separate executions never overlap; the database lease coordinates them. A
forced termination can leave a lease until expiry. Review scheduler retry
behavior, logging, region, authorization, network access and interruption
handling before enabling schedules. Don't expose Atlas unrestricted simply
to avoid networking setup; evaluate secure ingress/egress options first.

### Cost and operational safeguards

- Billing account activated with a reported $300 introductory trial credit and
  90 days remaining at setup. Trial credits are temporary and do not establish
  permanent zero-cost operation.
- `Athlete Performance - Monthly`: $1 monthly alert budget, scoped to the
  project and all services, with 10%, 50% and 100% actual alerts plus a 100%
  forecast alert; free-tier credits included and promotional credits excluded.
- `Athlete Performance - Cloud Run Cap`: $5 monthly gross estimated spend cap,
  scoped to Cloud Run only, with 50%, 80% and 100% alerts. Cap shown Configured
  at $0 at the checkpoint. It pauses Cloud Run jobs/services when triggered,
  may have delayed enforcement and resets monthly. It does not cap other services.
- Standard budget alerts are notifications, not automatic spending limits.
  Both alerts and caps can lag actual costs; charges remain possible.
- Monitor billed compute, image storage, staging archives, logs, Secret
  Manager, scheduler usage, networking and the billing-account-wide free tier.
- 48 incremental runs/day = 1,440 per 30-day month. A 60-second billable task
  at 1 vCPU uses 86,400 vCPU-seconds for incremental runs alone; extra duration,
  reconciliation, backfills and other workloads increase usage. Do not
  assume $0 total costs.
- Add staging archive lifecycle cleanup and careful image cleanup policies
  before regular builds. Retain the currently deployed version and intentional
  rollback versions; do not blindly delete all old images.
- Provide a documented pause procedure for schedules and review costs before
  upgrading from the free trial.

Official references for current limits and behavior:
- [Cloud Build pricing](https://cloud.google.com/build/pricing)
- [Cloud Run pricing](https://cloud.google.com/run/pricing)
- [Artifact Registry pricing](https://cloud.google.com/artifact-registry/pricing)
- [Budget alerts](https://cloud.google.com/billing/docs/how-to/budgets)
- [Spend cap budgets](https://cloud.google.com/billing/docs/how-to/budgets-spend-caps)

Pricing and free-tier amounts may change; confirm current prices and measure
actual usage before activating periodic workloads.

## Database Security

Application database:

    athlete-performance

Database accounts:

| Account | Permissions |
|---|---|
| athlete_sync | Read/write application database |
| athlete_mcp | Read-only approved performance collections |
| clocktower_bot | Read/write separate Clocktower database |

MCP-approved collections:

- recovery
- cycles
- sleep
- workouts

Restricted from MCP access:

- OAuth token storage
- Synchronization state
- Distributed synchronization leases
- Unapproved collections
- Clocktower database
- Database write and deletion operations

The synchronization and Clocktower accounts are isolated
from each other's databases.

OAuth access and refresh tokens are encrypted using Fernet
before being persisted.

Actual permission enforcement is performed by MongoDB.

## Development Roadmap

### Completed implementation and verified infrastructure

- [x] Private source repository and local Python development setup
- [x] FastAPI application and local OAuth endpoints
- [x] WHOOP developer application registration and public privacy policy
- [x] MongoDB connectivity, encrypted OAuth storage and token refresh implementation
- [x] Database credential isolation and read-only MCP database connection
- [x] WHOOP HTTP client and collection pagination implementation
- [x] Data models, normalization, repositories and indexes
- [x] Backfill, incremental synchronization, reconciliation and checkpoints
- [x] Distributed sync lease and stale-record write protection
- [x] CLI runner and synthetic regression coverage
- [x] Dockerfile, production dependencies and local/cloud upload exclusions
- [x] Google Cloud project, budget alerts and Cloud Run spend cap
- [x] Private build staging storage, Artifact Registry and build/runtime identities
- [x] Successful remote Linux image build and offline CLI/pip smoke checks

### Upcoming implementation and outstanding validation

- [ ] Cloud Run smoke job execution without credentials
- [ ] Configure Secret Manager and least-privilege runtime access
- [ ] Secure cloud-to-MongoDB network connectivity and cost verification
- [ ] Staging archive and image cleanup policies
- [ ] Production task configuration, execution timeouts, logging and monitoring
- [ ] Review WHOOP provider terms, downstream data-use permissions and user authorization before live processing
- [ ] Live OAuth authorization, token refresh and endpoint compatibility validation
- [ ] Controlled live synchronization test and checkpoint recovery verification
- [ ] Cloud Scheduler setup for 30-minute incremental sync and nightly reconciliation; pause procedure
- [ ] Read-only MCP server, bounded query tools and MCP authentication
- [ ] Verify ChatGPT connector compatibility and authorized integration
- [ ] End-to-end production security and cost validation
- [ ] Personalized performance analysis workflows

### Future feature: Android companion app

A future companion is intended to transmit authorized near-real-time workout
metrics from a phone to an authenticated ingestion endpoint, not act as a
separate coach. ChatGPT would remain the primary coaching and analysis
interface where supported and authorized.

- Explore supported Android/Bluetooth data access and wearable permissions
  (e.g. live heart-rate broadcast, if supported by the device and user settings).
- Use authenticated ingestion, per-user ownership, source provenance, timestamps,
  bounded retention and a separate schema/collection for live workout samples.
- Keep ingestion credentials, write permissions and rate limiting independent
  from the regular WHOOP sync job and future read-only MCP query tools.
- Preserve the 30-minute regular WHOOP synchronization schedule; the companion
  would provide a separate live data path rather than poll WHOOP aggressively.
- Determine whether ChatGPT can fetch those recent samples during user-initiated
  interaction. Do not assume continuous automatic monitoring or push coaching
  is available.
- Defer implementation until the standard sync and authenticated data access
  workflow are working, and applicable provider permissions have been reviewed.

## Known Limitations

- WHOOP API compatibility has not been validated against
  live responses.
- OAuth state is stored in process memory.
- Local OAuth cookies are not configured for production HTTPS.
- Token refresh locking is limited to a single process.
- Token rotation and persistence failures require additional
  production safeguards.
- Authorization code exchange requires additional malformed
  response validation.
- Unexpected HTTP 401 responses do not trigger a forced
  token refresh.
- HTTP-date formatted Retry-After headers are not yet handled.
- Linux image building and offline CLI checks have passed, but Cloud Run job
  execution, live database networking and deployed recurring costs are not yet verified.
- The 45-minute distributed lease has no heartbeat or fencing; production
  execution must enforce a shorter runtime and avoid concurrent local OAuth or sync operations.
- Production credentials and Atlas access have not been configured in Cloud Run.
- Secret access, cleanup policies, monitoring and the scheduler pause procedure
  remain to be implemented and tested.
- The MCP package is a placeholder; read-repository access is implemented but
  remote MCP authentication and ChatGPT connectivity are not yet implemented.
- Live downstream AI access to WHOOP-derived data remains
  subject to applicable provider terms and authorization.
- Development and integration testing currently use
  synthetic WHOOP data.

## Privacy Policy

https://tcolem3.github.io/personal-performance-hub-policy/

## Development Workflow

Related implementation changes are grouped into batches rather than validated
one file at a time.

1. Implement a related group of application/configuration changes.
2. Add or adjust associated automated tests.
3. Run targeted tests, then the full regression suite at meaningful checkpoints.
4. Check dependency compatibility and verify Git changes and exclusions.
5. For container-related changes, verify the remote build and smoke checks.
6. Stage explicit files, commit and push to main after validation.
7. Update this README at major stopping points or architectural milestones,
   including every new file and its functions/classes, current cloud resources,
   remaining work and any changed security or cost assumptions.

A source-symbol inventory (generated by parsing Python files with the standard
library AST module without importing application code) can help reconcile file,
function and class names at future documentation checkpoints. Test descriptions
in the new sections summarize the named test coverage in that inventory; the
full test implementations remain the authority for exact assertions.

Do not store real secrets in commits, uploaded build contexts, images, logs,
documentation or shared screenshots. Verify `git status`, review diffs and
preview uploads before deploying. Treat live WHOOP authorization and
downstream analysis as separate gates from successful synthetic tests.

### Resume from this checkpoint

1. Verify a clean local working tree and active Google Cloud project.
2. Recreate the PowerShell variables above if a new shell is used.
3. Complete Step 29: temporary credential-free Cloud Run smoke job and logs.
4. Record the outcome, remove the temporary job, and proceed with secure
   production configuration only after the appropriate validation gates.
