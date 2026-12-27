# WHOOP Athlete Performance

A personal athletic performance data platform designed to
retrieve, store, and analyze WHOOP fitness and recovery data.

The project separates data synchronization from data analysis
through independent services and restricted database credentials.

## Project Objectives

- Retrieve WHOOP recovery, cycle, sleep, and workout data.
- Maintain a historical performance database.
- Automatically synchronize new and updated records.
- Provide read-only access through an MCP server.
- Support personalized athletic performance analysis.
- Minimize infrastructure and recurring hosting costs.
- Protect credentials and sensitive performance data.

## Architecture

Planned production architecture:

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
| MCP SDK | Planned MCP server implementation |
| Git / GitHub | Source control |
| Google Cloud Run | Planned application hosting |
| Google Cloud Scheduler | Planned synchronization scheduling |
| Google Secret Manager | Planned production secret storage |

## Project Structure

    whoop-athlete-performance/
    |-- app/
    |   |-- __init__.py
    |   |-- config.py
    |   |-- main.py
    |   |-- database/
    |   |   |-- __init__.py
    |   |   |-- mongodb.py
    |   |   |-- mcp_mongodb.py
    |   |   `-- token_store.py
    |   |-- mcp/
    |   |   `-- __init__.py
    |   `-- sync/
    |       |-- __init__.py
    |       |-- token_manager.py
    |       |-- whoop_auth.py
    |       |-- whoop_routes.py
    |       |-- whoop_client.py
    |       |-- whoop_endpoints.py
    |       `-- whoop_exceptions.py
    |-- tests/
    |   |-- test_mongodb.py
    |   |-- test_mcp_mongodb.py
    |   |-- test_token_store.py
    |   |-- test_token_manager.py
    |   |-- test_whoop_auth.py
    |   |-- test_whoop_refresh.py
    |   |-- test_whoop_routes.py
    |   |-- test_whoop_client.py
    |   `-- test_whoop_endpoints.py
    |-- .env.example
    |-- .gitignore
    |-- requirements-local.txt
    `-- README.md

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

A portable production dependency configuration will be
prepared before cloud deployment.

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
- Unapproved collections
- Clocktower database
- Database write and deletion operations

The synchronization and Clocktower accounts are isolated
from each other's databases.

OAuth access and refresh tokens are encrypted using Fernet
before being persisted.

Actual permission enforcement is performed by MongoDB.

## Development Roadmap

### Completed Implementation

- [x] Private source repository
- [x] Local Python development environment
- [x] FastAPI application
- [x] MongoDB connectivity
- [x] WHOOP developer application registration
- [x] Public privacy policy
- [x] OAuth authorization implementation
- [x] Encrypted OAuth token persistence
- [x] Automatic token refresh implementation
- [x] Database credential isolation
- [x] Dedicated read-only MCP database connection
- [x] WHOOP HTTP client implementation
- [x] WHOOP collection retrieval implementation

### Upcoming Implementation

- [ ] Data models and normalization
- [ ] Collection repositories and indexes
- [ ] Historical data synchronization
- [ ] Incremental synchronization
- [ ] Synchronization state management
- [ ] MCP server and query tools
- [ ] MCP authentication
- [ ] Production secret management
- [ ] Cloud deployment
- [ ] Automated synchronization scheduling
- [ ] Authorized analysis client integration
- [ ] Advanced athletic performance analysis

### Outstanding Validation

- [ ] Live WHOOP OAuth authorization
- [ ] Live token refresh
- [ ] Live WHOOP endpoint compatibility
- [ ] Production security validation
- [ ] End-to-end deployment testing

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
- Cloud hosting and networking costs remain unverified.
- Live downstream AI access to WHOOP-derived data remains
  subject to applicable provider terms and authorization.
- Development and integration testing currently use
  synthetic WHOOP data.

## Privacy Policy

https://tcolem3.github.io/personal-performance-hub-policy/

## Development Workflow

Related implementation changes are grouped into batches.

Each batch includes:

1. Application implementation.
2. Associated automated tests.
3. README documentation updates.
4. Full regression testing.
5. Dependency and Git security checks.
6. Git commit and push.

The README should be updated whenever files, functions,
classes, configuration, or architectural behavior change.
