"""Dendrify models must give the same results on every Brian2 code-generation
backend: numpy (used everywhere else in the tests), Cython and C++ standalone."""
import brian2 as b
import numpy as np
import pytest
from brian2.devices.device import reset_device
from brian2.units import ms, pA

from regression_cases import build_backprop_model, case_backprop

TRACES = ["V_soma", "V_trunk", "V_prox", "V_dist"]


@pytest.mark.slow
def test_cython_matches_numpy():
    ref = case_backprop()["arrays"]
    b.start_scope()
    b.prefs.codegen.target = "cython"
    got = case_backprop()["arrays"]
    np.testing.assert_array_equal(got["spike_i"], ref["spike_i"])
    for key in TRACES + ["spike_t"]:
        np.testing.assert_allclose(got[key], ref[key], rtol=1e-9, atol=1e-12, err_msg=key)


@pytest.mark.slow
@pytest.mark.xfail(reason="A15: make_neurongroup evaluates bool(Synapses), "
                          "which fails in standalone mode when a second reset is used")
def test_cpp_standalone_matches_numpy(tmp_path):
    ref = case_backprop()["arrays"]
    b.start_scope()
    b.set_device("cpp_standalone", directory=str(tmp_path), build_on_run=False)
    try:
        _, neuron, ap_reset = build_backprop_model()
        # Same protocol as case_backprop (0 / 115 / 0 pA for 10 / 60 / 20 ms),
        # driven by a TimedArray because standalone code cannot be changed
        # from Python between runs.
        drive = b.TimedArray(np.r_[np.zeros(100), np.full(600, 115.0), np.zeros(200)] * pA,
                             dt=0.1*ms)
        neuron.run_regularly("I_ext_soma = drive(t)", when="start")
        M = b.StateMonitor(neuron, TRACES, record=True)
        b.Network(neuron, ap_reset, M).run(90*ms, namespace={"drive": drive})
        b.device.build(directory=str(tmp_path), compile=True, run=True)
        got = {key: np.array(getattr(M, key), copy=True) for key in TRACES}
    finally:
        b.device.reinit()
        reset_device()
    for key in TRACES:
        np.testing.assert_allclose(got[key], ref[key], rtol=1e-9, atol=1e-12, err_msg=key)
