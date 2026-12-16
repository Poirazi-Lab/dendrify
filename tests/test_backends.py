"""Dendrify models must give the same results on every Brian2 code-generation
backend: numpy (used everywhere else in the tests), Cython and C++ standalone.
Every golden case runs with Cython and C++ standalone and is compared with its
stored reference, which was recorded with numpy."""
import brian2 as b
import numpy as np
import pytest

from helpers import assert_arrays_match, load_golden, on_backend
from regression_cases import CASES, run_case

pytestmark = pytest.mark.slow

# For connect(p < 0.25), Cython and C++ standalone draw the synapses with a
# jump algorithm, while numpy does so only for more than 1000 candidates
# (Brian's synapses_create_generator templates). These cases therefore get
# other synapses than their numpy references; the two compiled backends must
# agree with each other instead.
RANDOM_WIRING = {"network", "point_lif_inhibition"}


@pytest.mark.parametrize("name", sorted(CASES))
@pytest.mark.parametrize("backend", ["cython", "cpp_standalone"])
def test_golden_case(backend, name, tmp_path):
    with on_backend(backend, tmp_path) as after_run:
        arrays = run_case(name, after_run)["arrays"]
    _, expected = load_golden(name)
    if name not in RANDOM_WIRING:
        assert_arrays_match(arrays, expected)
        return
    # Other synapses: the same quantities are recorded for the same time, and
    # the simulation stays finite.
    assert arrays.keys() == expected.keys()
    for key, values in arrays.items():
        if not key.endswith(("spike_i", "spike_t")):
            assert values.shape == expected[key].shape, key
        assert np.all(np.isfinite(values)), key


@pytest.mark.parametrize("name", sorted(RANDOM_WIRING))
def test_random_wiring_cases_agree_between_compiled_backends(name, tmp_path):
    arrays = {}
    for backend in ("cython", "cpp_standalone"):
        b.start_scope()
        with on_backend(backend, tmp_path / backend) as after_run:
            arrays[backend] = run_case(name, after_run)["arrays"]
    assert_arrays_match(arrays["cpp_standalone"], arrays["cython"])
