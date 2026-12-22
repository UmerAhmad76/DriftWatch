"""Bounded chronological search and portable tree artifacts. No pickle loading."""

import base64
import hashlib
from functools import lru_cache

import numpy as np
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor


def fingerprint(x, y):
    h = hashlib.sha256()
    for a in (x, y):
        h.update(str(a.shape).encode())
        h.update(np.ascontiguousarray(a, dtype="<f8").tobytes())
    return h.hexdigest()


def train_tree(x, y, kind, algorithm):
    binary = kind == "classification"
    if binary and set(y) != {0, 1}:
        raise ValueError("Both classes required")
    try:
        import optuna

        if algorithm == "xgboost":
            import xgboost as xgb

            cls = xgb.XGBClassifier if binary else xgb.XGBRegressor
        elif algorithm == "lightgbm":
            import lightgbm as lgb

            cls = lgb.LGBMClassifier if binary else lgb.LGBMRegressor
        else:
            cls = RandomForestClassifier if binary else RandomForestRegressor
    except ImportError as exc:
        raise ValueError("Install requirements-ml.txt for tree training") from exc

    def build(params):
        opts = {"verbosity": -1} if algorithm == "lightgbm" else {}
        return cls(random_state=42, n_jobs=1, **params, **opts)

    split = int(len(y) * 0.8)
    if binary and len(set(y[:split])) < 2:
        raise ValueError("Training prefix requires both classes")

    def objective(t):
        est = build(
            dict(
                max_depth=t.suggest_int("max_depth", 2, 6),
                n_estimators=t.suggest_int("n_estimators", 24, 72, step=24),
            )
        )
        est.fit(x[:split], y[:split])
        pred = est.predict_proba(x[split:])[:, 1] if binary else est.predict(x[split:])
        return float(np.mean((pred - y[split:]) ** 2))

    study = optuna.create_study(
        sampler=optuna.samplers.TPESampler(seed=42, n_startup_trials=3)
    )
    study.optimize(objective, n_trials=5)
    est = build(study.best_params).fit(x, y)
    if algorithm == "forest":
        artifact = []
        for tree in est.estimators_:
            a = tree.tree_
            vals = a.value[:, 0, -1]
            if binary:
                vals = vals / a.value[:, 0, :].sum(axis=1)
            artifact.append(
                [
                    v.tolist()
                    for v in [
                        a.children_left,
                        a.children_right,
                        a.feature,
                        a.threshold,
                        vals,
                    ]
                ]
            )
    elif algorithm == "lightgbm":
        artifact = est.booster_.model_to_string()
    else:
        artifact = base64.b64encode(est.get_booster().save_raw()).decode()
    result = dict(
        algorithm=algorithm,
        artifact=artifact,
        binary=binary,
        mean=x.mean(axis=0).tolist(),
        params=study.best_params,
        validation_mse=study.best_value,
    )
    try:
        import shap
    except ImportError:
        return result
    values = np.asarray(shap.TreeExplainer(est).shap_values(x[:128]))
    if values.ndim == 3:
        values = values[:, :, -1]
    result["shap"] = np.abs(values).mean(axis=0).tolist()
    return result


@lru_cache(maxsize=12)
def booster(name, artifact):
    if name == "lightgbm":
        import lightgbm

        return lightgbm.Booster(model_str=artifact)
    import xgboost

    model = xgboost.Booster()
    model.load_model(bytearray(base64.b64decode(artifact)))
    model.set_param({"nthread": 1})
    return model


def score(w, x):
    data = np.atleast_2d(x)
    name = w["algorithm"]
    if name == "forest":
        data = data.astype(np.float32)
        rows = np.arange(len(data))
        scores = np.zeros(len(data))
        for tree in w["artifact"]:
            left, right, feature, threshold, value = map(np.asarray, tree)
            nodes = np.zeros(len(data), dtype=int)
            while (active := left[nodes] >= 0).any():
                n = nodes[active]
                nodes[active] = np.where(
                    data[rows[active], feature[n]] <= threshold[n], left[n], right[n]
                )
            scores += value[nodes]
        scores /= len(w["artifact"])
    else:
        model = booster(name, w["artifact"])
        scores = (
            model.inplace_predict(data)
            if name == "xgboost"
            else model.predict(data, num_threads=1)
        )
    return scores[0] if np.ndim(x) == 1 else scores


def detectors(errors):
    from river.drift import ADWIN, PageHinkley

    hits = {}
    for name, detector in [("ADWIN", ADWIN()), ("Page-Hinkley", PageHinkley())]:
        for i, value in enumerate(errors):
            detector.update(float(value))
            if detector.drift_detected:
                hits[name] = i + 1
                break
    return hits


def category(a, b):
    clean = b[np.isfinite(b)]
    levels = np.union1d(a, clean)

    def freq(v):
        counts = np.zeros(len(levels))
        np.add.at(counts, np.searchsorted(levels, v), 1)
        return (counts + 0.5) / (len(v) + 0.5 * len(levels))

    r, c = freq(a), freq(clean)
    return dict(
        missing=len(b) - len(clean),
        outside=int((~np.isin(clean, a)).sum()),
        psi=float(((r - c) * np.log(r / c)).sum()) if len(clean) else None,
        ks=None,
        p=None,
        distance=float(abs(r - c).sum() / 2),
        ref=r.tolist(),
        cur=c.tolist(),
        edges=levels.tolist(),
        categorical=True,
    )
