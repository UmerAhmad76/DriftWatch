# DriftWatch API

Start the application and open /docs or /redoc. Download /openapi.json for exact body constraints. Except for NDJSON streams, send JSON with a content length on all writes, including an empty object for actions without parameters. Browser mutations must originate from the same origin. The body limit is 16 MB. Times are timezone-aware.

| Route under /api | Access and behavior |
| --- | --- |
| GET /bootstrap | Public installation state |
| POST /setup | Create the first administrator once |
| POST /login | Email, password and optional six-digit code. Save both HttpOnly cookies |
| POST /refresh and /logout | Rotate the refresh credential or end the current session |
| GET /sessions and POST /sessions/{sid}/revoke | List or revoke your sessions |
| POST /mfa/start and /mfa/confirm | Supply password, save the secret, confirm with code |
| POST /verification and /verify | Request an email, then supply token |
| POST /recovery and /reset | Request by email, then submit token and new password |
| POST /users/{i}/role | Admin. Supply the new role. Changed accounts are signed out immediately |
| POST /users and /users/{i}/toggle | Admin account creation and activation |
| GET /state | Authenticated snapshot. Admins also receive accounts, audit events and key prefixes. Auditors receive audit events |
| POST /models | Requires register permission. Supply name, kind, features, x and y. Optional algorithm, categorical, size and reference_scores |
| POST /models/{i}/policy and /simulate | Engineer or admin. Simulation requires sandbox data |
| POST /models/{i}/key and /keys/{prefix}/revoke | Admin. The full bearer key appears only at issuance |
| POST /models/{i}/predict | Scoped model key or producer. Send features and optional routing_key. Returns version and score |
| POST /models/{i}/stream | Bearer key with events scope, NDJSON only. Commits every 250 rows |
| POST /models/{i}/events | Scoped model key or producer. Up to 5,000 events with id and features, optional label, required score for external versions |
| POST /models/{i}/labels | Scoped model key or producer. Send labels keyed by event ID |
| POST /alerts/{i} | Requires incident permission. Supply state and optional note |
| POST /requests/{i}/{action} | Approve or reject with review permission. Only an administrator can stop an active trial. Deploy as admin |
| POST /trials/{i} | Admin. Supply traffic from 0 for shadow to 50 percent for a managed candidate. Reject the request to stop |
| POST /models/{i}/rollback/{v} | Admin. Restore an earlier released version |

The routing key should be stable across requests from the same cohort. Event ingestion always evaluates the champion and records the candidate separately during trials. Do not send managed scores in events. Repeated event IDs preserve the first write. The SDK and examples/stream.py demonstrate batch ingestion and label matching.

The API returns 401 for invalid sign-in, 403 for insufficient privileges, 409 for conflicts, 413 for missing or excessive length, 415 for invalid content type, 422 for invalid payloads and 429 when authentication limits are reached. Retry a protected request once after successful refresh. Avoid automatic retries on non-idempotent writes.

## Permissions

All active users can read the monitoring workspace and manage their own sessions. The user.permissions array in GET /api/state controls which actions appear in the UI. Every operation is also authorized by the API.

| Role | Additional access |
| --- | --- |
| viewer | None |
| auditor | Audit history |
| operator | Prediction, ingestion, labeling and incident response |
| reviewer | Training approval and rejection of requests outside active trials |
| engineer | Operator and reviewer permissions, registration, monitoring policy and simulation |
| admin | All actions, including access management, rollout, promotion and rollback |

POST /api/models/{i}/key accepts a scopes array containing any combination of predict, events and labels, and an optional lifetime in days from 1 to 365. Omitting both retains the original behavior of an unrestricted model key with no expiry. The UI defaults to 30 days. Existing keys retain their scopes and lifetime. Submitting inline outcomes requires both events and labels permissions. The last_used timestamp is updated at most once per minute.

## Streaming events

POST /api/models/{i}/stream requires Content-Type application/x-ndjson and a bearer key with events permission. Send UTF-8 event objects separated by newlines. The limit is 64 KiB per line and 16 MB per request. Chunked transfer is supported. Blank lines are ignored. The caller may send more than 5,000 events within the byte limit.

Each batch of 250 events commits independently. The final partial batch commits at end of input. Responses count committed records, inserted records and duplicates. A validation failure leaves earlier batches intact and returns the committed and inserted counts in detail. A disconnect may lose the response. Retry the original records with unchanged IDs. Each batch uses the active model version at commit time.

```python
import os
from sdk import DriftWatch

with DriftWatch(int(os.environ["DW_MODEL"]), os.environ["DW_TOKEN"]) as client:
    result = client.stream(
        {"id": f"example-{i}", "features": {"value": i / 1000}}
        for i in range(600)
    )
    print(result)
```

This example assumes a managed model with one numeric feature named value. The SDK also accepts an optional routing_key on predict calls.
