# Verification on Windows

The upgrade was tested with Python 3.14.2, PostgreSQL 19, Node 24 and Edge through Playwright. All database tests used a disposable loopback cluster.

| Check | Observed result |
| --- | --- |
| Backend | 37 tests passed, 7 warnings, 93.40% backend statement coverage (1,174 of 1,257 statements) |
| Permissions | Role changes, session invalidation, operator and reviewer boundaries, audit visibility, key scopes and key expiry passed. Database startup refused a mismatched tenant. |
| Authentication | Access and refresh rotation, TOTP replay, scoped sessions, rate limits and recovery passed with mocked SMTP |
| Model lifecycle | Approval, shadow scoring, keyed routing, automatic trial termination and manual rollback passed |
| Learning | Six tree model and task combinations, JSON round trips, categorical shifts and abrupt error changes passed |
| MLflow | Local SQLite test store, model registration, champion alias reload, prediction parity and simulated publish retry passed |
| Failure recovery | Webhook retry and worker error persistence passed |
| Frontend | TypeScript and Vite production build passed. Desktop and mobile navigation, training, deployment, CSV upload, PDF and CSV downloads session management and key creation and revocation passed in Edge |
| PostgreSQL recovery | Native archive restored to an empty database with 113,000 prediction rows before revision 003 |
| Read benchmark | 800 bootstrap requests with 40 clients averaged 286 requests per second. Median 124.5 ms and p95 186.1 ms |
| Streaming | Eight concurrent producers sent 8,000 records in 3.71 seconds against one external model. Exactly 4,000 inserted and 4,000 counted as duplicates. A revoked key was rejected. A separate test verified replay after malformed input. |
| Static checks | Ruff passed for backend, ops, tests, examples and launcher. pip check found no broken requirements |

The read benchmark covers only bootstrap. The streaming run used a single numeric input and immediate labels. Neither establishes sustained capacity. The Prometheus rules passed YAML parsing. Live rule evaluation and Alertmanager delivery remain untested. The browser run used a single workspace. Live SMTP, remote MLflow, cross-tenant deployment, long-running workloads, hosted CI and live observability services were not validated. Coverage is line coverage, not branch coverage.

# Verification history

The following notes describe the earlier release. Use the current README and docs/operations.md for the new test commands.

# Verification record

Test environment used Python 3.12, PostgreSQL 17.6, Node.js 24 and Chromium on Linux. All examples contain synthetic data.

| Check | Result |
| --- | --- |
| Clean Python installation | Installed runtime dependencies from requirements.txt |
| Windows dependency availability | Downloaded the binary dependencies targeting CPython 3.12 on win_amd64 |
| TypeScript and Vite production build | Passed |
| Statistical and PostgreSQL API tests | 15 passed. Starlette reported a test client deprecation warning |
| Chromium flow | First administrator setup, all 14 authenticated views at 1440 and 390 px, theme toggling, approval, deployment, delayed labels, CSV registration and report export passed |
| Initial data | 8 seeded models, 224 complete windows and 112,000 predictions |
| Churn replay | In one browser run, deployed version 2 scored 0.886 F1 on a fresh synthetic window with combined shift |
| MLflow | Local experiment tracking recorded both models on the same regression holdout. MAE was 3.849 for the champion and 0.336 for the candidate in this synthetic check |
| Notifications | Mock receiver verified one successful webhook delivery and deduplication |
| Grafana source | Queried the PostgreSQL view in the integration suite |

The browser replay uses new random samples and the score will vary. The original churn incident uses intensity 0.8 and the default replay uses 1.0. Use the paired comparison in Retraining to compare models under identical conditions.

The Windows command file, hosted MLflow, an actual webhook destination and live Grafana and Prometheus servers were not exercised. No security certification, sustained load test or production availability guarantee is implied.
