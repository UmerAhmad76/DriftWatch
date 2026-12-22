# DriftWatch

DriftWatch monitors tabular models from prediction through delayed outcomes, drift detection, retraining and release. The native Windows application includes a prebuilt dashboard and a Python producer SDK.

[Operations and recovery](docs/operations.md) | [API guide](docs/api.md) | [Interactive API](http://127.0.0.1:8000/docs)

FastAPI and native PostgreSQL run locally. Alembic applies schema changes at startup. React, TypeScript and Tailwind provide a polling dashboard, experiment details, report filters, PDF and CSV export, and per-device access controls. No container daemon or hosted database is required.

## Start on Windows

Install Python 3.12 to 3.14 x64 with the Python launcher and an existing local PostgreSQL server. pgAdmin can manage that server. Use an empty, dedicated database owned by your application role. The first run needs internet access to install Python dependencies.

Extract the ZIP, open PowerShell in the folder containing start.cmd and run

```powershell
.\start.cmd
```

Enter the PostgreSQL port, username and password. These are the database role credentials, separate from the pgAdmin master password. Use the default database name driftwatch or your own dedicated database. The launcher can create the database with permission. If the role has no database creation privilege, create the database in pgAdmin with that role as owner first.

The launcher can save the connection in .env. That file holds the database password in plain text. Keep it private. You can decline and enter credentials on each launch, or provide DATABASE_URL through your environment. The server initializes the tables and generates eight example models when the registry is empty. This can take a minute or more.

Visit [the application](http://127.0.0.1:8000) and create the first administrator account. Choose a password of at least 12 characters. No default login exists. Use Team to add engineers and viewers. Leave the terminal open. Press Ctrl+C to stop.

- To skip starter data, pass `--empty` on every launch while the registry is empty.
- Use `--no-browser` to suppress automatic opening or `--port 8010` to change the port.
- A missing py command means the Windows Python launcher needs to be installed. With Python 3.12 on PATH, the manual steps below also work using the Windows virtual environment executable.
- A database connection failure usually means the PostgreSQL service, port or saved credentials need attention. Move .env aside to rerun setup. Use the same database to keep existing data.
- If uploading the source to Git, frontend/dist is ignored. Build it again after cloning. No Node.js installation is required for the bundled release.

## Run the three-minute demo

1. Visit Overview, then Customer churn. The distribution and performance have both changed. Inspect Data drift and select Prediction output to compare score distributions.
2. Open Retraining. The starter incident already has two eligible windows. Approve training and wait for the next refresh. Read the paired comparison. If the candidate passes, select Deploy candidate as administrator. This changes the active local version.
3. Open Simulation lab, choose Customer churn and run the default combined shift. Watch the pending count, then check Performance after the configured delay and refresh. The new version should recover quality. PSI can stay high because the original feature reference is retained.
4. To demonstrate the full trigger from scratch, choose an unused healthy sandbox such as Fraud detection and run two windows of combined shift with a ten-second delay. Check Alerts before the labels arrive. After both windows qualify, review the new request. Simulating missing features instead blocks retraining.
5. To roll back, open Models, choose the model and use Version history. Only earlier released versions are eligible. A rollback restores that version's existing history.

Starter datasets and model names are synthetic teaching examples. Activity, tenure, spend and frequency are standardized synthetic features. Use a separate database for real monitoring.

## Access and streaming

Open Team to assign a viewer, operator, reviewer, engineer, auditor or administrator role. Role changes end the affected member?s sessions. The [permission matrix](docs/api.md#permissions) lists each role?s operations. In Integrations, choose the smallest set of model permissions your producer needs. Newly created keys default to a 30-day lifetime in the UI.

For continuous sources, stream newline-delimited events through the Python SDK. Each block of 250 records commits independently and supports replay by event ID. See the [streaming example](docs/api.md#streaming-events). An ingestion-only key cannot submit inline outcomes.

## Connect your data

Open Add model and upload examples/reference.csv or your own simple comma-separated numeric CSV. Include 500 to 20,000 rows and 1 to 50 distinct features. Feature names begin with a letter and may contain letters, digits, underscores, dots and hyphens. Finish with label. Binary labels use 0 and 1. Both the training and holdout partitions must include both classes. Regression accepts numeric labels. The first 75 percent trains the model and the last quarter estimates baseline quality. All reference rows define the distribution.

For an existing external service, check External predictions and finish the CSV with score,label. Provide your historical service outputs in score and send a score on each live event. For classifiers, send the probability of class 1. For managed models omit the score field. The default scorer uses logistic regression or ridge. Install the optional tree dependencies before selecting Random Forest, XGBoost or LightGBM. Once an external candidate is promoted locally, switch the producer to the managed format. Deployment never updates an external service.

Create a model-specific bearer key in Integrations and copy it before leaving the page. The numeric model ID appears in the API path. To replay the included managed CSV example, register it with a window of 500, then run in the project directory

```powershell
$env:DW_MODEL = '9'
$env:DW_TOKEN = Read-Host 'Paste model key'
.\.venv\Scripts\python.exe -m examples.stream
Remove-Item Env:DW_TOKEN
```

Replace 9 with your actual ID. This example demonstrates ingestion and matching using reference rows. It provides no independent measure of generalization. The SDK in sdk/__init__.py supports scoring, batches, single events and delayed labels. See the [OpenAPI interface](http://127.0.0.1:8000/docs) for all payloads.

| Operation | Endpoint |
| --- | --- |
| Score one managed input without storing it | POST /api/models/{id}/predict |
| Store up to 5,000 events | POST /api/models/{id}/events |
| Match up to 5,000 outcomes | POST /api/models/{id}/labels |
| View the signed-in workspace | GET /api/state |
| Inspect runtime metrics | GET /metrics |

Each event contains id and features. Include label when known. Use an ID unique within a model across all versions. Retries keep the first event. Submit later outcomes through labels as a mapping of IDs to numeric outcomes. Unknown IDs and previously labeled rows are ignored. Labels must follow predictions. An incomplete window remains buffered.

## Monitoring policy

- Monitoring uses non-overlapping count windows in ingestion order. Dashboard charts show completed windows. Overview groups the most recent 4,000 windows within 30 days into two-hour buckets and averages their PSI values. The date selector limits charts and report history. Health indicators use the latest active version. The client refreshes every six seconds.
- PSI uses fixed reference quantile bins with a half-count smoothing correction. Low-cardinality inputs use midpoint boundaries. Data PSI is the maximum feature PSI. Prediction PSI compares the output distribution. The feature table includes Wasserstein distance, KS statistic and p-value.
- Default warning and critical PSI thresholds are 0.10 and 0.25. A KS warning requires D of at least 0.15 and p below 0.01 divided by the number of simultaneous tests. KS p-values are approximate for tied or dependent data. Calibrate all thresholds for your own traffic. Observed drift alone does not prove performance loss or concept drift.
- The schema rejects missing feature names, extra fields and nonfinite numbers. Explicit null feature values trigger a quality incident. Local scoring substitutes the training mean for that entry. Missing-feature windows cannot trigger training.
- Once 80 percent of labels and at least 80 outcomes arrive, compare F1 or MAE with the stored version baseline. Default loss means a 0.10 absolute F1 decline or a 10 percent MAE increase. Threshold changes affect subsequent evaluations.
- Two consecutive qualifying windows open a system request. Engineers or administrators can approve or reject it. A worker trains on the first 75 percent of eligible labeled observations and compares with logged scores on the last quarter. The candidate needs an F1 gain of at least 0.02 or an MAE reduction greater than 2 percent. An administrator makes a separate deployment decision. The same administrator can perform both steps. A new window can supersede pending evidence.
- PostgreSQL stores immutable version parameters as numeric JSON. The API never loads user-provided pickle files. Activating a version changes local scoring. It does not redeploy another application.

## Optional integrations

The core application works with PostgreSQL alone.

- **Grafana** — Connect a PostgreSQL data source to the same database using a read-only role with schema access and SELECT on dw_monitoring. Import ops/grafana.json and select the data source. Six panels cover input and prediction shift, performance loss, coverage, missing values and volume.
- **Prometheus** — Use ops/prometheus.yml as the scrape configuration and adjust the port if necessary. The API exports dw_http_seconds and standard Python metrics.
- **MLflow** — Install requirements-registry.txt and set MLFLOW_TRACKING_URI to a trusted registry. The worker publishes managed models and metrics and reconciles the champion alias. PostgreSQL controls serving and approval.
- **Notifications** — Set ALERT_WEBHOOK to a trusted HTTP endpoint accepting a JSON object with a text field. New incidents enqueue notifications. The worker retries up to five times at one-minute intervals. Outbound notifications include model name, severity and reason. Clear the setting to disable delivery.
- **Worker** — The API starts an inline worker by default. To run a separate process set INLINE_WORKER=0 and run `python -m backend.worker` in the same virtual environment. Start it alongside the API. Delayed simulation labels, approved jobs and webhook deliveries require a running worker.

Restart the app after editing .env.

## Development and verification

For a manual installation on Linux or macOS with Python 3.12

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python launch.py
```

For frontend development use Node 22.12+ or 24. Run `npm ci` and `npm run build` inside frontend. For live development use `npm run dev` with the API running on port 8000. The Vite proxy passes through /api.

Install requirements-dev.txt. Set TEST_DATABASE_URL to a dedicated local test database with permission to create schemas. Run `python -m pytest -q`. Without that URL only the statistics tests run. The integration suite creates and drops an isolated random schema. Use a regular PostgreSQL URI without custom search path overrides.

For the browser test, install Chromium using `python -m playwright install chromium`. Start a separate freshly seeded database with no accounts. Set DW_DISPOSABLE_URL to its loopback URL and run `python tests/browser_flow.py`. This test creates the first account, approves a training run, deploys a candidate and imports data. Only use a disposable instance.

See [verification notes](docs/verification.md) and the [interface review guide](docs/frontend-review.md).

## Operating boundaries

Use a trusted local workstation and a separate database for each tenant. Access cookies expire after 15 minutes. Refresh sessions expire after 12 hours. Database-backed sessions and model keys store token digests, and passwords use Argon2id. The launcher binds to loopback. Keep .env private, avoid raw personal data and configure backups and data retention. Stored rows are retained until you manage them in PostgreSQL. The six workspace roles, ingestion limits and bounded dashboard history are intended for local operations. Before public deployment review access controls, TLS, migrations, queue throughput, job recovery and retention with your own load and data. The included tests do not establish production readiness.


## Extended installation

The default install includes linear training and monitoring. From the project directory, enable tree models, registry synchronization and the full test suite with

```powershell
.\.venv\Scripts\python -m pip install -r requirements-ml.txt -r requirements-registry.txt -r requirements-dev.txt
.\.venv\Scripts\python -m examples.real_data | Set-Content -Encoding ascii wisconsin.csv
.\.venv\Scripts\python -m pytest --cov=backend --cov-fail-under=90
```

Set TEST_DATABASE_URL to a disposable PostgreSQL database before testing. The generated CSV uses scikit-learn's Wisconsin diagnostic dataset for software validation. Use UTF-8 output when redirecting in Windows PowerShell. See [operations](docs/operations.md) for migration, isolation, recovery and security limits.

## 🖥️ Application Preview

### Dashboard Overview

Real-time model monitoring, prediction analytics, drift trends, and overall model health.

![Dashboard Overview](docs/screenshots/01-overview.webp)

---

### Model Registry

Manage registered machine learning models, monitor active versions, and evaluate model health.

![Model Registry](docs/screenshots/02-model-registry.webp)

---

### Data Drift Detection

Feature distribution comparison using PSI, Kolmogorov-Smirnov tests, and Wasserstein distance.

![Data Drift](docs/screenshots/03-data-drift.webp)

---

### Model Performance

Track model degradation, classification metrics, baseline comparisons, and ground truth coverage.

![Model Performance](docs/screenshots/04-performance.webp)

---

### Data Quality Monitoring

Monitor missing values, feature completeness, reference range violations, and label coverage.

![Data Quality](docs/screenshots/05-data-quality.webp)

---

### Alerts and Incident Management

Track critical incidents, distribution shifts, performance degradation, and alert resolution.

![Alerts](docs/screenshots/06-alerts.webp)

---

### Drift Simulation Lab

Simulate data drift and concept drift to evaluate model behavior and monitoring responses.

![Simulation Lab](docs/screenshots/07-simulation-lab.webp)

---

### Monitoring Reports

Explore historical monitoring results with advanced filtering and PDF and CSV export options.

![Reports](docs/screenshots/08-reports.webp)

---

### API and Integrations

Manage model API keys, access permissions, expiration policies, and monitoring integrations.

![Integrations](docs/screenshots/09-integrations.webp)

---

### Team and Access Management

Manage workspace members, administrative privileges, roles, and access permissions.

![Team Management](docs/screenshots/10-team.webp)

---