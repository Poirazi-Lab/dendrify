"""Golden-master tests: the generated models and simulation output must not
change unless a reference is deliberately regenerated for an agreed fix.

Regenerate (only for an intended, documented change):
    pytest tests/test_regression.py --update-golden
"""
import json
from pathlib import Path

import numpy as np
import pytest

from regression_cases import CASES

GOLDEN_DIR = Path(__file__).parent / "data" / "golden"


def _save(name, result):
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    with open(GOLDEN_DIR / f"{name}.json", "w") as f:
        json.dump(result["models"], f, indent=1, sort_keys=True)
    np.savez_compressed(GOLDEN_DIR / f"{name}.npz", **result["arrays"])


def _load(name):
    with open(GOLDEN_DIR / f"{name}.json") as f:
        models = json.load(f)
    with np.load(GOLDEN_DIR / f"{name}.npz") as data:
        arrays = {k: data[k] for k in data.files}
    return models, arrays


def _assert_param_equal(key, expected, actual):
    if isinstance(expected, dict):
        assert isinstance(actual, dict), f"{key}: expected a quantity, got {actual!r}"
        assert actual["dim"] == expected["dim"], f"{key}: dimension changed"
        np.testing.assert_allclose(actual["value"], expected["value"],
                                   rtol=1e-12, err_msg=key)
    elif isinstance(expected, float):
        assert actual == pytest.approx(expected, rel=1e-12), key
    else:
        assert actual == expected, key


@pytest.mark.parametrize("name", sorted(CASES))
def test_golden(name, request):
    result = CASES[name]()
    # Round-trip through JSON so that the comparison sees the stored types.
    models = json.loads(json.dumps(result["models"], sort_keys=True))
    if request.config.getoption("--update-golden"):
        _save(name, result)
        pytest.skip(f"golden reference for '{name}' regenerated")

    exp_models, exp_arrays = _load(name)

    # 1) Generated code and parameters
    assert models.keys() == exp_models.keys()
    for model_name, exp in exp_models.items():
        got = models[model_name]
        assert got["equations"] == exp["equations"], f"{model_name}: equations changed"
        assert got.get("events") == exp.get("events"), f"{model_name}: events changed"
        assert got.get("event_actions") == exp.get("event_actions"), \
            f"{model_name}: event actions changed"
        assert got["parameters"].keys() == exp["parameters"].keys(), \
            f"{model_name}: parameter names changed"
        for key, value in exp["parameters"].items():
            _assert_param_equal(f"{model_name}.{key}", value, got["parameters"][key])

    # 2) Simulation output
    arrays = result["arrays"]
    assert arrays.keys() == exp_arrays.keys()
    for key, expected in exp_arrays.items():
        actual = arrays[key]
        assert actual.shape == expected.shape, f"{key}: shape changed"
        if key.endswith("spike_i"):
            np.testing.assert_array_equal(actual, expected, err_msg=key)
        else:
            scale = np.max(np.abs(expected)) if expected.size else 0.0
            np.testing.assert_allclose(actual, expected, rtol=1e-9,
                                       atol=1e-9 * scale, err_msg=key)
