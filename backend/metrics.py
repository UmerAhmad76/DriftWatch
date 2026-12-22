"""Numeric feature monitoring and portable, data-only linear model artifacts."""

import numpy as np
from scipy.special import expit
from scipy.stats import ks_2samp, wasserstein_distance
from sklearn import metrics as sk
from sklearn.linear_model import LogisticRegression, Ridge

from .learning import category, detectors, score, train_tree


def fit(x, y, kind, algorithm="linear"):
    if algorithm != "linear":
        return train_tree(x, y, kind, algorithm)
    mean = x.mean(axis=0)
    scale = x.std(axis=0)
    scale[scale < 1e-10] = 1
    clf = kind == "classification"
    if clf and set(y) != {0, 1}:
        raise ValueError("Training requires both binary classes")
    est = LogisticRegression(max_iter=500) if clf else Ridge()
    est.fit((x - mean) / scale, y)
    return dict(
        mean=mean.tolist(),
        scale=scale.tolist(),
        coef=est.coef_.ravel().tolist(),
        bias=float(np.ravel(est.intercept_)[0]),
        binary=clf,
    )


def predict(weights, x):
    if "algorithm" in weights:
        return score(weights, x)
    z = (x - weights["mean"]) / weights["scale"] @ weights["coef"] + weights["bias"]
    return expit(z) if weights["binary"] else z


def performance(kind, y, p):
    if not len(y):
        return {}
    if kind == "regression":
        return dict(
            MAE=sk.mean_absolute_error(y, p),
            RMSE=sk.root_mean_squared_error(y, p),
            R2=sk.r2_score(y, p) if len(y) > 1 else None,
        )
    h = p >= 0.5
    return dict(
        F1=sk.f1_score(y, h, zero_division=0),
        precision=sk.precision_score(y, h, zero_division=0),
        recall=sk.recall_score(y, h, zero_division=0),
        accuracy=sk.accuracy_score(y, h),
        Brier=sk.brier_score_loss(y, p),
        log_loss=sk.log_loss(y, p, labels=[0, 1]),
        ROC_AUC=sk.roc_auc_score(y, p) if len(set(y)) == 2 else None,
        PR_AUC=sk.average_precision_score(y, p) if len(set(y)) == 2 else None,
    )


def shift(a, b):
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    missing = int(np.isnan(b).sum())
    b = b[np.isfinite(b)]
    if not len(b):
        return dict(
            missing=missing,
            psi=None,
            ks=None,
            p=None,
            distance=None,
            outside=0,
            ref=[],
            cur=[],
            edges=[],
        )
    u = np.unique(a)
    if len(u) <= 10:
        edges = np.r_[
            np.nextafter(u[0], -np.inf),
            (u[:-1] + u[1:]) / 2,
            np.nextafter(u[-1], np.inf),
        ]
    else:
        edges = np.unique(np.quantile(a, np.arange(0.1, 1, 0.1)))

    def hist(v):
        counts = np.histogram(v, np.r_[-np.inf, edges, np.inf])[0] + 0.5
        return counts / counts.sum()

    r, c = hist(a), hist(b)
    ks = ks_2samp(a, b, method="asymp" if len(b) > 1 else "exact")
    return dict(
        missing=missing,
        outside=int(((b < a.min()) | (b > a.max())).sum()),
        psi=float(((c - r) * np.log(c / r)).sum()),
        ks=float(ks.statistic),
        p=float(ks.pvalue) if len(b) > 1 else None,
        distance=float(wasserstein_distance(a, b)),
        ref=r.tolist(),
        cur=c.tolist(),
        edges=edges.tolist(),
    )


def summarize(model, ver, rows):
    ref = np.asarray(ver["reference_rows"])
    x = np.array([r["x"] for r in rows], float)
    y = np.array([r["label"] for r in rows], float)
    score = np.array([r["score"] for r in rows])
    valid = np.isfinite(y)
    fields = {
        f: (category if f in model.get("categorical", []) else shift)(
            ref[:, i], x[:, i]
        )
        for i, f in enumerate(model["features"])
    }
    expected = ver["weights"].get("external")
    output = shift(
        expected if expected is not None else predict(ver["weights"], ref), score
    )
    perf = performance(model["kind"], y[valid], score[valid])
    coverage = float(valid.mean())
    missing = sum(r["missing"] for r in fields.values())
    data = max(s["psi"] or 0 for s in fields.values())
    high = max(data, output["psi"])
    critical = high >= model["critical"]
    warning = high >= model["warn"]
    ks_hits = [
        name
        for name, t in list(fields.items()) + [("Output", output)]
        if (t["ks"] or 0) >= 0.15
        and (1 if t["p"] is None else t["p"]) < 0.01 / (len(fields) + 1)
    ]
    loss = None
    if coverage >= 0.8 and valid.sum() >= 80:
        base = ver["baseline"]
        loss = (
            base["F1"] - perf["F1"]
            if "F1" in perf
            else (perf["MAE"] - base["MAE"]) / max(base["MAE"], 1e-8)
        )
    degraded = loss is not None and loss >= model["loss"]
    reason = (
        "Missing features"
        if missing
        else "Performance loss"
        if degraded
        else "Distribution shift"
        if warning or ks_hits
        else ""
    )
    status = (
        "Critical"
        if missing or degraded or critical
        else "Warning"
        if reason
        else "Healthy"
    )
    return dict(
        detectors=detectors(abs(y[valid] - score[valid])) if valid.any() else {},
        fields=fields,
        output=output,
        data=data,
        pred=output["psi"],
        metrics=perf,
        coverage=coverage,
        loss=loss,
        degraded=degraded,
        missing=missing,
        n=len(rows),
        reason=reason,
        status=status,
        ks_hits=ks_hits,
        mean_score=float(score.mean()),
        positive_rate=float((score >= 0.5).mean()) if "F1" in ver["baseline"] else None,
    )
