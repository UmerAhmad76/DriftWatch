import json

import httpx

from sdk import DriftWatch


def test_producer():
    def receive(request):
        if request.url.path.endswith("/stream"):
            assert request.headers["content-type"] == "application/x-ndjson"
            assert [
                json.loads(row)["id"] for row in request.read().splitlines()
            ] == list(range(10))
        else:
            assert json.loads(request.read())["routing_key"] == "bucket"
        return httpx.Response(200, json={"ok": True})

    with DriftWatch(1, "secret") as sdk:
        base = sdk.api.base_url
        sdk.api.close()
        sdk.api = httpx.Client(base_url=base, transport=httpx.MockTransport(receive))
        assert sdk.stream({"id": i} for i in range(10))["ok"]
        assert sdk.predict({}, "bucket")["ok"]
