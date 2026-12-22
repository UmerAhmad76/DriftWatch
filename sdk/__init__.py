"""Synchronous client. Copy this module to a producer with httpx installed."""

import json

import httpx


class DriftWatch:
    def __init__(self, model_id: int, token: str, url: str = "http://127.0.0.1:8000"):
        self.api = httpx.Client(
            base_url=f"{url.rstrip('/')}/api/models/{int(model_id)}/",
            headers={"Authorization": "Bearer " + token},
            timeout=90,
            trust_env=False,
        )

    def _post(self, resource, **body):
        result = self.api.post(resource, json=body)
        result.raise_for_status()
        return result.json()

    def predict(self, features, routing_key=None):
        return self._post("predict", features=features, routing_key=routing_key)

    def stream(self, events):
        """Send an iterable of event dictionaries without materializing a batch."""
        body = (
            (json.dumps(row, allow_nan=False, separators=(",", ":")) + "\n").encode()
            for row in events
        )
        response = self.api.post(
            "stream", headers={"Content-Type": "application/x-ndjson"}, content=body
        )
        response.raise_for_status()
        return response.json()

    def log(self, event_id, features, score=None, label=None):
        return self.batch(
            [
                {
                    "id": str(event_id),
                    "features": features,
                    "score": score,
                    "label": label,
                }
            ]
        )

    def batch(self, events):
        return self._post("events", events=list(events))

    def labels(self, outcomes):
        return self._post("labels", labels={str(k): v for k, v in outcomes.items()})

    def close(self):
        self.api.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
