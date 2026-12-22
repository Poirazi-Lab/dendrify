"""Physics tests: short simulations checked against analytic results."""
import logging
import os
import subprocess
import sys
import textwrap

import brian2 as b
import numpy as np
import pytest
from brian2.units import mV, ms, nA, nS, pA, pF

from dendrify import Dendrite, NeuronModel, PointNeuronModel, Soma
from helpers import BACKENDS, on_backend

DT = 0.1 * ms


# --------------------------------------------------------------------------- #
# Passive membranes
# --------------------------------------------------------------------------- #
def test_passive_step_response_matches_euler_solution():
    C, gL, EL, I = 100*pF, 10*nS, -65*mV, 100*pA
    g = PointNeuronModel('passive', cm_abs=C, gl_abs=gL, v_rest=EL).make_neurongroup(1, method='euler')
    g.I_ext = I
    M = b.StateMonitor(g, 'V', record=0)
    b.Network(g, M).run(50*ms)
    n = np.arange(len(M.t))
    expected = EL + (I / gL) * (1 - (1 - DT * gL / C) ** n)
    np.testing.assert_allclose(M.V[0] / mV, expected / mV, rtol=1e-12)


def test_two_compartment_steady_state():
    Cs, gLs, Cd, gLd, gc, I = 200*pF, 10*nS, 50*pF, 2.5*nS, 15*nS, 100*pA
    soma = Soma('soma', model='passive', cm_abs=Cs, gl_abs=gLs)
    dend = Dendrite('dend', cm_abs=Cd, gl_abs=gLd)
    g = NeuronModel([(soma, dend, gc)], v_rest=-70*mV).make_neurongroup(1, method='euler')
    g.I_ext_dend = I
    b.Network(g).run(500*ms)
    A = np.array([[float(gLs + gc), -float(gc)], [-float(gc), float(gLd + gc)]])
    dv = np.linalg.solve(A, [0.0, float(I)])
    assert float(g.V_soma[0] + 70*mV) == pytest.approx(dv[0], rel=1e-6)
    assert float(g.V_dend[0] + 70*mV) == pytest.approx(dv[1], rel=1e-6)


# --------------------------------------------------------------------------- #
# Synapses
# --------------------------------------------------------------------------- #
def test_decay_only_synapse_kernel():
    m = PointNeuronModel('passive', cm_abs=100*pF, gl_abs=10*nS, v_rest=-65*mV)
    m.synapse('AMPA', tag='x', g=2*nS, t_decay=5*ms)
    g = m.make_neurongroup(1, method='euler')
    g.s_AMPA_x = 1
    M = b.StateMonitor(g, ['s_AMPA_x', 'I_AMPA_x', 'V'], record=0)
    b.Network(g, M).run(20*ms)
    n = np.arange(len(M.t))
    np.testing.assert_allclose(M.s_AMPA_x[0], (1 - DT / (5*ms)) ** n, rtol=1e-12)
    np.testing.assert_allclose(M.I_AMPA_x[0] / pA,
                               (2*nS * (0*mV - M.V[0]) * M.s_AMPA_x[0]) / pA, rtol=1e-12)


def test_nmda_magnesium_block():
    soma = Soma('soma', cm_abs=100*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=5*nS)
    dend.synapse('NMDA', tag='x', g=1*nS, t_decay=50*ms)
    g = NeuronModel([(soma, dend, 10*nS)], v_rest=-70*mV).make_neurongroup(5)
    V = np.array([-90, -70, -50, -20, 10]) * mV
    g.V_dend = V
    g.s_NMDA_x_dend = 1
    block = 1 / (1 + 1.0 * np.exp(-0.062 * V / mV) / 3.57)  # Jahr & Stevens, defaults
    np.testing.assert_allclose(g.I_NMDA_x_dend[:] / pA,
                               (1*nS * (0*mV - V) * block) / pA, rtol=1e-12)


# --------------------------------------------------------------------------- #
# Dendritic spikes
# --------------------------------------------------------------------------- #
def dspike_neuron(refractory=50*ms, offset_fall=0.2*ms):
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    dend.dspikes('Na', g_rise=30*nS, g_fall=14*nS)
    model = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)
    model.config_dspikes('Na', threshold=-35*mV, duration_rise=1.2*ms,
                         duration_fall=2.4*ms, offset_fall=offset_fall,
                         refractory=refractory, reversal_rise='E_Na',
                         reversal_fall='E_K')
    return model


def windows(model, runs, current=3*nA, after_run=None):
    """Simulate; return (onset, duration) of every rise and fall pulse in ms.

    ``runs`` is a list of (dt, duration). Conductances are recorded right
    before the state update, i.e. the values the integrator actually uses.
    ``after_run`` is called before the monitor is read (see helpers.on_backend).
    """
    g = model.make_neurongroup(1, method='euler')
    M = b.StateMonitor(g, ['g_rise_Na_dend', 'g_fall_Na_dend'], record=0,
                       when='groups', order=-1)
    net = b.Network(g, M)
    g.I_ext_dend = current
    dts = []
    for dt, duration in runs:
        b.defaultclock.dt = dt
        net.run(duration)
        dts += [float(dt / ms)] * int(round(float(duration / dt)))
    if after_run is not None:
        after_run()
    t, dts = np.asarray(M.t / ms), np.array(dts)
    assert len(t) == len(dts)
    rise, fall = M.g_rise_Na_dend[0], M.g_fall_Na_dend[0]

    def pulses(g_values):
        on = (np.array(g_values) > 0).astype(int)
        edges = np.flatnonzero(np.diff(np.r_[0, on, 0]))
        return [(t[a], float(np.sum(dts[a:e]))) for a, e in zip(edges[::2], edges[1::2])]

    return pulses(rise), pulses(fall)


def test_dspike_rise_duration():
    rise, _ = windows(dspike_neuron(), [(DT, 20*ms)])
    assert len(rise) == 1
    assert rise[0][1] == pytest.approx(1.2)


def test_dspike_fall_duration_and_offset():
    rise, fall = windows(dspike_neuron(), [(DT, 20*ms)])
    assert fall[0][1] == pytest.approx(2.4)
    assert fall[0][0] - rise[0][0] == pytest.approx(0.2)


def test_dspike_refractoriness():
    rise, _ = windows(dspike_neuron(refractory=5*ms), [(DT, 40*ms)], current=6*nA)
    onsets = np.array([r[0] for r in rise])
    intervals = np.diff(onsets)
    assert len(onsets) >= 3
    assert intervals.min() == pytest.approx(5.0)


def test_dspike_windows_with_dt_set_after_configuration():
    model = dspike_neuron()
    b.defaultclock.dt = 0.025*ms
    rise, fall = windows(model, [(0.025*ms, 20*ms)])
    assert rise[0][1] == pytest.approx(1.2)
    assert fall[0][1] == pytest.approx(2.4)


@pytest.mark.parametrize('backend', BACKENDS)
def test_dspike_windows_across_dt_switch(backend, tmp_path):
    with on_backend(backend, tmp_path) as after_run:
        model = dspike_neuron(refractory=5*ms)
        rise, fall = windows(model, [(0.1*ms, 8.7*ms), (0.025*ms, 12*ms), (0.1*ms, 10*ms)],
                             after_run=after_run)
    end = 8.7 + 12 + 10
    complete_rise = [r for r in rise if r[0] + 1.2 <= end]   # skip pulses cut by the end
    complete_fall = [f for f in fall if f[0] + 2.4 <= end]
    assert len(complete_rise) >= 5
    for onset, duration in complete_rise:
        assert duration == pytest.approx(1.2), onset
    for onset, duration in complete_fall:
        assert duration == pytest.approx(2.4), onset
    for r, f in zip(complete_rise, complete_fall):
        assert f[0] - r[0] == pytest.approx(0.2)


@pytest.mark.parametrize('backend', BACKENDS)
@pytest.mark.parametrize('dtype', [None, np.float32, {'V_dend': np.float64}])
def test_dspike_windows_in_single_precision(dtype, backend, tmp_path):
    """Late in a single-precision simulation (here after 60 s) the windows still
    have the right number of steps, because the onset is computed and stored in
    double precision."""
    b.prefs.core.default_float_dtype = np.float32
    try:
        with on_backend(backend, tmp_path) as after_run:
            g = dspike_neuron(refractory=5*ms).make_neurongroup(1, dtype=dtype)
            assert g.variables['spiketime_Na_dend'].dtype == np.float64
            assert g.variables['V_soma'].dtype == np.float32
            M = b.StateMonitor(g, ['g_rise_Na_dend', 'g_fall_Na_dend'], record=0,
                               when='groups', order=-1)
            clock = b.NeuronGroup(1, 'x : 1', dt=1*b.second)   # only advances the time
            net = b.Network(clock)
            net.run(60*b.second)
            net.remove(clock)
            net.add(g, M)
            g.I_ext_dend = 3*nA
            net.run(200*ms)
            after_run()
            assert M.t[0] == 60*b.second
            for values, steps in ((M.g_rise_Na_dend[0], 12), (M.g_fall_Na_dend[0], 24)):
                edges = np.flatnonzero(np.diff(np.r_[0, values > 0, 0].astype(int)))
                durations = (edges[1::2] - edges[::2])[:-1]    # the last may be cut
                assert len(durations) >= 35 and set(durations) == {steps}
    finally:
        b.prefs.core.default_float_dtype = np.float64


def test_dspike_zero_offset():
    rise, fall = windows(dspike_neuron(offset_fall=0*ms), [(DT, 20*ms)])
    assert fall[0][0] == pytest.approx(rise[0][0])


def test_two_dspike_types_in_one_dendrite():
    """Na and Ca dSpikes in the same dendrite: each type has its own event and
    action, and each of its events opens its own conductance one step later."""
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    dend.dspikes('Na', g_rise=30*nS, g_fall=14*nS)
    dend.dspikes('Ca', g_rise=5*nS, g_fall=5*nS)
    model = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)
    model.config_dspikes('Na', threshold=-35*mV, duration_rise=1.2*ms,
                         duration_fall=2.4*ms, offset_fall=0.2*ms, refractory=5*ms,
                         reversal_rise='E_Na', reversal_fall='E_K')
    model.config_dspikes('Ca', threshold=-20*mV, duration_rise=10*ms,
                         duration_fall=20*ms, offset_fall=5*ms, refractory=30*ms,
                         reversal_rise='E_Ca', reversal_fall='E_K')
    assert sorted(model.event_actions) == ['spike_Ca_dend', 'spike_Na_dend']
    g = model.make_neurongroup(1, method='euler')
    events = {x: b.EventMonitor(g, f'spike_{x}_dend') for x in ('Na', 'Ca')}
    M = b.StateMonitor(g, ['g_rise_Na_dend', 'g_rise_Ca_dend'], record=0)
    g.I_ext_dend = 3*nA
    b.Network(g, M, *events.values()).run(100*ms)
    for x, monitor in events.items():
        is_open = getattr(M, f'g_rise_{x}_dend')[0] > 0
        onsets = M.t[np.flatnonzero(np.diff(np.r_[0, is_open.astype(int)]) == 1)]
        assert len(monitor.t) >= 2, x
        np.testing.assert_allclose(onsets / ms, (monitor.t + DT) / ms, err_msg=x)


# --------------------------------------------------------------------------- #
# Noise
# --------------------------------------------------------------------------- #
def noisy_point(sigma=10*pA, mean=2*pA, tau=5*ms):
    m = PointNeuronModel('passive', cm_abs=100*pF, gl_abs=5*nS, v_rest=-65*mV)
    m.noise(tau=tau, sigma=sigma, mean=mean)
    return m


@pytest.mark.parametrize('backend', BACKENDS)
def test_noise_stationary_statistics(backend, tmp_path):
    with on_backend(backend, tmp_path) as after_run:
        b.seed(11)
        g = noisy_point().make_neurongroup(4000, method='euler')
        b.Network(g).run(60*ms)
        after_run()
        values = g.I_noise[:] / pA
    assert np.std(values) == pytest.approx(10, rel=0.05)
    assert np.mean(values) == pytest.approx(2, abs=0.5)


def test_noise_with_rk4_warns_and_runs(caplog):
    with caplog.at_level(logging.WARNING, logger='dendrify'):
        g = noisy_point().make_neurongroup(10, method='rk4')
    assert any("method='rk4'" in r.getMessage() and '1.9' in r.getMessage()
               for r in caplog.records)
    b.Network(g).run(1*ms)


def test_noise_with_custom_method_warns_and_runs(caplog):
    method = b.ExplicitStateUpdater('x_new = x + dt*f(x,t)')   # a custom euler
    with caplog.at_level(logging.WARNING, logger='dendrify'):
        g = noisy_point().make_neurongroup(10, method=method)
    assert any('custom integration method' in r.getMessage() for r in caplog.records)
    b.Network(g).run(1*ms)


def test_rk4_noise_amplitude_and_its_compensation():
    """rk4 reduces the noise SD to sqrt(10)/6 = 0.53 of sigma; multiplying
    sigma by 6/sqrt(10), as the warning suggests, restores it."""
    factor = 6 / np.sqrt(10)
    measured = []
    for sigma in [10*pA, 10*pA*factor]:
        b.start_scope()
        b.seed(11)
        g = noisy_point(sigma=sigma).make_neurongroup(4000, method='rk4')
        b.Network(g).run(60*ms)
        measured.append(np.std(g.I_noise[:] / pA))
    assert measured[0] == pytest.approx(10 / factor, rel=0.05)
    assert measured[1] == pytest.approx(10, rel=0.05)


NOISE_SCRIPT = textwrap.dedent("""
    import brian2 as b
    from brian2.units import ms, mV, nS, pA, pF
    from dendrify import Dendrite, NeuronModel, Soma
    b.prefs.codegen.target = 'numpy'
    comps = [Soma('soma', cm_abs=100*pF, gl_abs=5*nS)] + [
        Dendrite(f'd{i}', cm_abs=50*pF, gl_abs=2*nS) for i in range(3)]
    for c in comps:
        c.noise(tau=5*ms, sigma=10*pA)
    model = NeuronModel([(comps[0], c, 5*nS) for c in comps[1:]], v_rest=-65*mV)
    g = model.make_neurongroup(1, method='euler')
    b.seed(42)
    b.Network(g).run(1*ms)
    print(' '.join(repr(float(getattr(g, f'I_noise_{c.name}')[0])) for c in comps))
""")


@pytest.mark.slow
def test_noise_assignment_reproducible_across_processes():
    outputs = set()
    for hash_seed in ['1', '2', '3']:
        env = {**os.environ, 'PYTHONHASHSEED': hash_seed, 'MPLBACKEND': 'Agg'}
        result = subprocess.run([sys.executable, '-c', NOISE_SCRIPT], capture_output=True,
                                text=True, env=env, check=True)
        outputs.add(result.stdout.strip().splitlines()[-1])
    assert len(outputs) == 1


# --------------------------------------------------------------------------- #
# Second reset
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize('refractory', [4*ms, 0.9*ms])   # 0.9 ms: one step longer than spike_width
def test_second_reset_shapes_the_somatic_spike(refractory):
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    model = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)
    g = model.make_neurongroup(1, method='euler', threshold='V_soma > -40*mV',
                               reset='V_soma = 40*mV', second_reset='V_soma = -50*mV',
                               spike_width=0.8*ms, refractory=refractory)
    M = b.StateMonitor(g, 'V_soma', record=0)
    S = b.SpikeMonitor(g)
    g.I_ext_soma = 600*pA
    b.Network(g, M, S).run(60*ms)    # the second reset is part of the group
    assert S.num_spikes >= 3
    for t_spike in S.t[:-1]:
        step = int(round(t_spike / DT))
        assert M.V_soma[0][step + 1] == 40*mV          # first reset
        assert M.V_soma[0][step + 9] == -50*mV         # second reset, 0.8 ms later
    assert np.diff(S.t / ms).min() > 0.8               # one spike per action potential
    assert np.diff(S.t / ms).min() >= refractory / ms


def test_second_reset_with_a_refractory_expression():
    """Brian also takes refractory as an expression. Dendrify cannot check its
    length when it builds the group, and the second reset works the same."""
    traces = []
    for refractory in (4*ms, '4*ms'):
        b.start_scope()
        soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
        dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
        model = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)
        g = model.make_neurongroup(1, method='euler', threshold='V_soma > -40*mV',
                                   reset='V_soma = 40*mV', second_reset='V_soma = -50*mV',
                                   spike_width=0.8*ms, refractory=refractory)
        M = b.StateMonitor(g, 'V_soma', record=0)
        g.I_ext_soma = 600*pA
        b.Network(g, M).run(60*ms)
        traces.append(M.V_soma[0][:])
    assert np.sum(traces[0] == -50*mV) >= 3
    np.testing.assert_array_equal(traces[1], traces[0])


@pytest.mark.parametrize('refractory,interval', [(50*ms, 500.0), (550*ms, 550.0)])
def test_long_dspike_is_not_retriggered_while_active(refractory, interval):
    """A 500 ms Ca-like dSpike under constant suprathreshold drive: it cannot
    restart while active, so it re-fires after max(refractory, 500 ms)."""
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    dend.dspikes('Ca', g_rise=3*nS, g_fall=0*nS)
    model = NeuronModel([(soma, dend, 15*nS)], v_rest=-65*mV)
    model.config_dspikes('Ca', threshold=-35*mV, duration_rise=500*ms,
                         duration_fall=1*ms, offset_fall=0*ms, refractory=refractory,
                         reversal_rise='E_Ca', reversal_fall='E_K')
    g = model.make_neurongroup(1, method='euler')
    E = b.EventMonitor(g, 'spike_Ca_dend')
    g.I_ext_dend = 2*nA
    b.Network(g, E).run(1700*ms)
    intervals = np.diff(E.t / ms)
    assert len(intervals) >= 2
    np.testing.assert_allclose(intervals, interval)


def test_recorded_dspike_conductance_matches_integrated():
    """A default StateMonitor (when='start') must show the conductance values
    that the integrator uses in that step (no one-step lag)."""
    g = dspike_neuron().make_neurongroup(1, method='euler')
    start = b.StateMonitor(g, 'g_rise_Na_dend', record=0)
    used = b.StateMonitor(g, 'g_rise_Na_dend', record=0, when='groups', order=-1)
    g.I_ext_dend = 3*nA
    b.Network(g, start, used).run(20*ms)
    assert np.max(used.g_rise_Na_dend[0]) > 0
    np.testing.assert_array_equal(start.g_rise_Na_dend[0], used.g_rise_Na_dend[0])
