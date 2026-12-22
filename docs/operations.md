# Operating DriftWatch

## Installation and upgrade

Back up the database and account secrets before upgrading. Run start.cmd for a packaged Windows release. When building from source, run npm ci and npm run build in frontend first. Install requirements-ml.txt in the API and worker environments before creating tree models. Keep the same library versions on all hosts. PostgreSQL and pgAdmin work independently of the Python environment.

The API and worker run Alembic upgrade head on startup. Revision 001 adopts the original schema, 002 adds account and rollout state and 003 adds dataset snapshots and registry synchronization. Existing sessions require a new sign-in. Older versions retain their reference rows but do not retroactively acquire training labels.

## Account protection

Keep .env and .dw-secret private and outside source control. Restrict Windows ACLs to the service user. DW_SECRET can supply a stable Fernet key instead of the generated file. All replicas for one database must share that key. Losing it prevents decryption of enrolled authenticators. Back it up separately. Session cookies contain short-lived signed JWTs and opaque rotating credentials. Refresh invalidates the previous credential and access generation. Login, email requests and MFA enrollment each have an IP-based allowance of 12 per minute. Use HTTPS before crossing a network boundary.

Account supports TOTP enrollment, session revocation and email verification. Configure SMTP_HOST, SMTP_FROM and optionally SMTP_PORT (default 465), SMTP_USER and SMTP_PASSWORD for implicit TLS. Password recovery requires a verified address. Codes expire in 15 minutes and are consumed once. Recovery retains the authenticator requirement. There is no self-service lost-authenticator reset. Database rows, training snapshots and dumps can contain sensitive data. Use encrypted storage and restricted backup access.

## Isolation and scaling

Run one API and worker group per tenant. Each tenant needs a separate database, least-privilege PostgreSQL role, distinct key and port. For example, set DW_TENANT to north and supply DW_NORTH_DATABASE_URL and DW_NORTH_SECRET in the process environment. Optional SMTP, registry URI and webhook settings for that process use the same DW_NORTH_ prefix. Avoid giving one process other tenants' credentials. Start the API with python launch.py --empty --port 8011. Set INLINE_WORKER=0 and run python -m backend.worker separately under the same tenant configuration. Never select a database from an incoming header. Use separate origins and browser profiles for mutually untrusted environments. There is no cross-tenant control plane.

Budget up to ten synchronous connections and five async read connections per API process plus migration connections. Workers claim queued models with PostgreSQL row locks and SKIP LOCKED. CPU training still locks the affected model. Monitor lock waits and pool saturation before increasing concurrency. Capture standard output and error with your host log collector. Grafana and Prometheus configuration lives under ops. Dashboard history is limited to 4,000 recent windows over 30 days and updates by polling.

## Model lifecycle

Training uses the first 75 percent in chronological order. Each tree search runs five Optuna trials inside the training partition. The last 20 percent of that partition supplies validation MSE. The final quarter remains held out for champion comparison. Tree explanations report mean absolute SHAP over up to 128 training rows when SHAP is available. Categorical columns require consistent numeric codes. Their PSI uses category counts with smoothing. ADWIN and Page-Hinkley report changes in absolute error within each completed window. They reset at window boundaries and do not independently trigger deployment.

Versions capture numeric training arrays, split index and a digest of the feature and label arrays. Performance baselines update on training. Reference distributions remain fixed to preserve the original drift comparison. Administrator approval controls final deployment. Shadow scores are recorded beside champion scores for incoming events. A canary routes keyed prediction calls only. At 80 or more paired labels, trial mean absolute error beyond the configured loss margin stops the trial. Classification uses an absolute margin and regression a relative margin. Full deployments support manual rollback. Monitor delayed labels and sample selection during every trial.

MLflow is optional. Use a dedicated trusted store per installation. The worker mirrors one managed version per tick, logs metrics and publishes a Python scorer with ordered input columns. It retries failed publishes after five minutes. The champion alias follows the local active version. External scorers are excluded. Publish operations can duplicate a remote version if the process stops after upload and before local commit. Retain the original tracking store when moving installations.

## Backup and recovery

Run python ops/backup.py backup daily.dump with PostgreSQL client tools available. The destination must be new. Store successful archives off the server with encryption, access controls and retention appropriate to your data. Schedule this command with Windows Task Scheduler. Back up the secret separately.

For a restore drill, create an empty database with pgAdmin and set RESTORE_DATABASE_URL to its connection URI. Run python ops/backup.py restore daily.dump. The script refuses a populated target and restores in one transaction without original owners or grants. Recreate reporting grants, verify tenant configuration and keys, and compare version counts and recent predictions. Disable outbound integrations in drills. Stop producers and workers before cutover. Start the restored server, check /api/bootstrap and sign in before resuming producers. Keep the original database until validation succeeds.

## Verification

Run python ops/benchmark.py --workers 8 --requests 300 against a disposable running server. Increase concurrency in steps to explore saturation. This measures only bootstrap reads. Use tests/browser_flow.py with DW_DISPOSABLE_URL pointing to a freshly seeded instance. The browser test creates an administrator and changes the active version. Never run it against production.

## Tenant binding and upgrades

Revision 004 records the configured tenant name in workspace_identity. Before first upgrade, verify that DW_TENANT and the selected database match the intended installation. Existing unbound databases are associated with the first process that applies this migration. Future startup and migrations fail on any mismatch, including a named tenant attempting to use a default workspace. Run Alembic from the repository root with the same tenant environment as the service. Keep role credentials separate across tenants. A database owner can modify this binding.

## Request telemetry

Set DW_JSON_LOGS=1 to emit one JSON record per routed request on standard error. The fields include the request ID, method, route template, tenant, status, elapsed milliseconds and timestamp. Match X-Request-ID with the central collector. The JSON summaries exclude request bodies, authorization headers, raw paths and query parameters. Configure the host collector to forward these records to your logging destination. Uvicorn and worker diagnostic logs are separate streams and can contain operational details.

## Prometheus alerts

The native Prometheus configuration loads alerts.yml from the ops directory. It evaluates target availability, overdue labels, exhausted webhooks and repeated server errors. Scrapes also report dw_training_wait_seconds, measured from request creation for the oldest queued job. This includes time spent waiting for approval. The metric dw_webhook_failures counts outstanding undelivered jobs with five attempts. Verify the receiver before requeuing a job and account for possible duplicate delivery.

Start Prometheus with --config.file=ops/prometheus.yml and validate the configuration with promtool check config ops/prometheus.yml when installed. Configure Alertmanager and its receiver separately for outbound delivery. The existing ALERT_WEBHOOK integration handles model incidents independently.
