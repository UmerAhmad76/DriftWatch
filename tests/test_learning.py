import json

import numpy as np
import pytest
from sklearn.datasets import load_breast_cancer

from backend.learning import category, detectors, fingerprint
from backend.metrics import fit, predict


@pytest.mark.parametrize("algorithm", ["forest", "xgboost", "lightgbm"])
@pytest.mark.parametrize("kind", ["classification", "regression"])
def test_artifacts(algorithm, kind):
    pytest.importorskip("optuna")
    if algorithm != "forest":
        pytest.importorskip(algorithm)
    x, y = load_breast_cancer(return_X_y=True)
    if kind == "regression":
        y = x[:, 0]
        x = x[:, 1:]
    w = fit(x[:400], y[:400], kind, algorithm)
    artifact = json.loads(json.dumps(w))
    pred = predict(w, x[400:])
    np.testing.assert_allclose(pred, predict(artifact, x[400:]))
    assert predict(artifact, x[400]) == pytest.approx(pred[0])
    assert np.mean(abs(pred - y[400:])) < (0.2 if kind == "classification" else 2)
    assert len(w.get("shap", w["mean"])) == x.shape[1]


def test_category():
    a = np.array([0, 1] * 80)
    assert category(a, a)["psi"] == 0
    b = np.array([0, 5, np.nan])
    result = category(a, b)
    assert result["outside"] == result["missing"] == 1
    assert result["psi"] > 1
    assert category(a, np.array([np.nan]))["psi"] is None
    assert fingerprint(a, b) != fingerprint(a, b[::-1])


def test_detectors():
    assert not detectors(np.zeros(500))
    assert set(detectors(np.repeat([0.0, 1.0], 500))) == {"ADWIN", "Page-Hinkley"}
