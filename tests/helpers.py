"""Small helpers shared by the tests."""
import json
from contextlib import contextmanager
from pathlib import Path

import brian2 as b
import numpy as np
import pytest
from brian2.devices.device import reset_device
from brian2.units.fundamentalunits import have_same_dimensions

GOLDEN_DIR = Path(__file__).parent / "data" / "golden"

# Brian2 code-generation backends. numpy is used everywhere in the tests;
# the others compile code, so their tests are slow.
BACKENDS = ["numpy",
            pytest.param("cython", marks=pytest.mark.slow),
            pytest.param("cpp_standalone", marks=pytest.mark.slow)]


def assert_quantity_close(actual, expected, rtol=1e-12):
    """Unit-aware closeness check (pytest.approx does not handle Brian2 units)."""
    assert have_same_dimensions(actual, expected), f"{actual!r} vs {expected!r}: units differ"
    np.testing.assert_allclose(np.asarray(actual), np.asarray(expected), rtol=rtol, atol=0)


def load_golden(name):
    """The stored reference of a golden case: (models, arrays)."""
    with open(GOLDEN_DIR / f"{name}.json") as f:
        models = json.load(f)
    with np.load(GOLDEN_DIR / f"{name}.npz") as data:
        arrays = {k: data[k] for k in data.files}
    return models, arrays


def assert_arrays_match(arrays, expected):
    """Simulation output equals a reference: spike indices exactly, everything
    else within rtol 1e-9 (relative to the largest value of each array)."""
    assert arrays.keys() == expected.keys()
    for key, exp in expected.items():
        actual = arrays[key]
        assert actual.shape == exp.shape, f"{key}: shape changed"
        if key.endswith("spike_i"):
            np.testing.assert_array_equal(actual, exp, err_msg=key)
        else:
            scale = np.max(np.abs(exp)) if exp.size else 0.0
            np.testing.assert_allclose(actual, exp, rtol=1e-9, atol=1e-9 * scale,
                                       err_msg=key)


@contextmanager
def on_backend(backend, directory):
    """Run Brian2 code with a backend ('numpy', 'cython' or 'cpp_standalone').

    Yields the function to call after the last run: for C++ standalone it
    compiles and runs the project in ``directory``, which fills the monitors
    (they cannot be read earlier); for the other backends it does nothing.
    Read the results inside the ``with`` block.
    """
    if backend != "cpp_standalone":
        b.prefs.codegen.target = backend
        yield lambda: None
        return
    b.set_device("cpp_standalone", directory=str(directory), build_on_run=False)
    try:
        yield lambda: b.device.build(directory=str(directory), compile=True, run=True)
    finally:
        b.device.reinit()
        reset_device()
