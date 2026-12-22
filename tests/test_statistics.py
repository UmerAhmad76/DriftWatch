import numpy as np
import pytest

from backend.metrics import fit, performance, predict, shift


def test_identity():
    x = np.arange(1000)
    s = shift(x, x)
    assert s["psi"] == 0 and s["ks"] == 0 and s["p"] == 1
    assert sum(s["cur"]) == pytest.approx(1)


def test_shift_and_missing():
    x = np.arange(2000)
    s = shift(x, np.r_[x + 900, np.nan])
    assert s["psi"] > 0.25 and s["p"] < 0.01 and s["ks"] == pytest.approx(0.45)
    assert s["missing"] == 1 and s["outside"] == 900
    assert shift(x, [None, None])["psi"] is None


def test_constant():
    assert shift([1] * 500, [2] * 500)["psi"] > 1


@pytest.mark.parametrize("kind", ["regression", "classification"])
def test_model_roundtrip(kind):
    x = np.arange(-100, 100).reshape(-1, 1)
    y = x.flatten() if kind == "regression" else (x.flatten() > 0).astype(int)
    p = predict(fit(x, y, kind), x)
    score = performance(kind, y, p)
    assert score["R2"] > 0.99 if kind == "regression" else score["F1"] > 0.98
