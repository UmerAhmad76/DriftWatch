"""Asynchronously mirror immutable PostgreSQL model versions to MLflow."""

import logging
import os
from pathlib import Path

from . import engine as e


def publish(mlflow, name, item):
    import numpy as np
    import pandas as pd

    from .metrics import predict

    features = item["features"]
    weights = item["weights"]

    class Scorer(mlflow.pyfunc.PythonModel):
        def predict(self, context, model_input, params=None):
            return predict(weights, model_input[features].to_numpy(dtype=float))

    sample = pd.DataFrame(np.zeros((1, len(features))), columns=features, dtype=float)
    mlflow.set_experiment("DriftWatch")
    with mlflow.start_run(run_name=f"{name} v{item['v']}"):
        mlflow.log_params(
            dict(
                model=item["model"],
                version=item["v"],
                dataset=item["dataset"] or "legacy",
                **weights.get("params", {}),
            )
        )
        for group, metrics in [
            ("baseline", item["baseline"]),
            *(
                (k, (item["review"] or {}).get(k, {}))
                for k in ("champion", "challenger")
            ),
        ]:
            mlflow.log_metrics(
                {group + "_" + k: float(v) for k, v in metrics.items() if v is not None}
            )
        requirements = [
            "numpy==" + np.__version__,
            "scipy",
            "scikit-learn",
            "pandas",
            "mlflow-skinny==3.19.0",
        ]
        if weights.get("algorithm") in ("lightgbm", "xgboost"):
            requirements.append(weights["algorithm"])
        info = mlflow.pyfunc.log_model(
            name="scorer",
            python_model=Scorer(),
            input_example=sample,
            code_paths=[str(Path(__file__).parent)],
            pip_requirements=requirements,
            registered_model_name=name,
        )
        return int(info.registered_model_version)


def sync():
    import mlflow

    prefix = os.getenv("DW_REGISTRY_PREFIX", "driftwatch")
    with e.pool.connection() as db:
        item = e.one(
            db,
            """SELECT v.model,v.v,v.weights,v.baseline,v.dataset,m.features,q.review FROM versions v JOIN models m ON v.model=m.id
        LEFT JOIN requests q ON q.model=v.model AND q.candidate=v.v
        WHERE v.registry_version IS NULL AND v.retry_at<=now() AND NOT (v.weights ? 'external')
        ORDER BY v.retry_at LIMIT 1 FOR UPDATE OF v SKIP LOCKED""",
        )
        if item:
            try:
                version = publish(mlflow, f"{prefix}-{item['model']}", item)
            except Exception:
                logging.exception("Registry publish failed")
                db.execute(
                    "UPDATE versions SET retry_at=now()+interval '5 minutes' WHERE model=%s AND v=%s",
                    (item["model"], item["v"]),
                )
            else:
                db.execute(
                    "UPDATE versions SET registry_version=%s WHERE model=%s AND v=%s",
                    (version, item["model"], item["v"]),
                )
    with e.pool.connection() as db:
        row = e.one(
            db,
            """SELECT m.id,m.current_v,v.registry_version FROM models m JOIN versions v ON m.id=v.model AND m.current_v=v.v
        WHERE v.registry_version IS NOT NULL AND m.registry_active IS DISTINCT FROM m.current_v
        ORDER BY m.id LIMIT 1 FOR UPDATE OF m SKIP LOCKED""",
        )
        if row:
            mlflow.MlflowClient().set_registered_model_alias(
                f"{prefix}-{row['id']}", "champion", str(row["registry_version"])
            )
            db.execute(
                "UPDATE models SET registry_active=current_v WHERE id=%s", (row["id"],)
            )
