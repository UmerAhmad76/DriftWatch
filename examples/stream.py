"""Run from the repository root with python -m examples.stream."""

import csv
import os
from pathlib import Path
from uuid import uuid4

from sdk import DriftWatch

with Path(__file__).with_name("reference.csv").open() as f:
    rows = list(csv.DictReader(f))[:500]
outcomes = {}
batch = []
for row in rows:
    uid = str(uuid4())
    outcomes[uid] = int(row.pop("label"))
    batch.append({"id": uid, "features": {k: float(v) for k, v in row.items()}})
with DriftWatch(int(os.environ["DW_MODEL"]), os.environ["DW_TOKEN"]) as client:
    print("First score", client.predict(batch[0]["features"]))
    print(client.batch(batch))
    input(
        "Open Performance to see the unlabeled window. Press Enter to submit ground truth. "
    )
    print(client.labels(outcomes))
