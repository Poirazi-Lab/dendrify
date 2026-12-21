"""GABA_A (the 'GABA' channel of Dendrify 2, renamed) and GABA_B (Gerstner et al.
2014, Neuronal Dynamics, Eq. 3.3)."""
import brian2 as b
import numpy as np
import pytest
from brian2 import Equations
from brian2.units import mV, ms, nS, pA, pF

from helpers import BACKENDS, assert_quantity_close, on_backend

from dendrify import Dendrite, NeuronModel, PointNeuronModel, Soma
from dendrify.compartment import gaba_b_kernel, gaba_b_peak

T_RISE, T_FAST, T_SLOW = 40*ms, 200*ms, 750*ms


def soma():
    return Soma('soma', cm_abs=100*pF, gl_abs=5*nS, v_rest=-70*mV)


def analytic(t, t_slow=None, a=0.8):
    """Eq. 3.3 written out independently of the package."""
    t = np.asarray(t / ms)
    tr, tf = T_RISE / ms, T_FAST / ms
    decay = np.exp(-t / tf)
    if t_slow is not None:
        decay = a * decay + (1 - a) * np.exp(-t / (t_slow / ms))
    return np.where(t >= 0, (1 - np.exp(-t / tr)) * decay, 0.0)


def conductance_trace(owner_soma, method, dt, t_slow, spikes_ms=(0, 100),
                      duration=3000*ms, tag='x', after_run=None):
    """Integrate only the GABA_B equations and return (t, g/g_max).
    ``after_run`` is called before the monitor is read (see helpers.on_backend)."""
    b.defaultclock.dt = dt
    sfx = '_soma' if owner_soma else ''
    holder = soma() if owner_soma else PointNeuronModel(
        'passive', cm_abs=100*pF, gl_abs=5*nS, v_rest=-70*mV)
    holder.synapse('GABA_B', tag=tag, g=1*nS, t_rise=T_RISE, t_decay=T_FAST,
                   t_decay_slow=t_slow)
    eqs = [l for l in holder.equations.split('\n')
           if l.startswith('d') and 'GABA_B' in l]
    n = f'{tag}{sfx}'
    if t_slow is None:
        eqs.append(f'g = x_GABA_B_{n} : 1')
    else:
        eqs.append(f'g = frac_GABA_B_{n}*x_GABA_B_{n} + '
                   f'(1-frac_GABA_B_{n})*(y_GABA_B_{n} - z_GABA_B_{n}) : 1')
    G = b.NeuronGroup(1, '\n'.join(eqs), method=method,
                      namespace=holder.parameters)
    M = b.StateMonitor(G, 'g', record=0)
    net = b.Network(G, M)
    t_now = 0*ms
    for t_spike in spikes_ms:
        if t_spike*ms > t_now:
            net.run(t_spike*ms - t_now)
        setattr(G, f's_GABA_B_{n}', f's_GABA_B_{n} + 1')   # a presynaptic spike
        t_now = t_spike*ms
    net.run(duration - t_now)
    if after_run is not None:
        after_run()
    return M.t[:].copy(), M.g[0][:].copy()   # owned copies outlive the device


# --------------------------------------------------------------------------- #
# The kernel
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize('t_slow', [None, T_SLOW])
def test_package_kernel_matches_eq_3_3(t_slow):
    t = np.linspace(0, 3000, 3001) * ms
    np.testing.assert_allclose(
        gaba_b_kernel(t, T_RISE, T_FAST, t_slow), analytic(t, t_slow),
        rtol=1e-13, atol=1e-15)


def test_single_decay_peak_matches_closed_form():
    tr, tf = float(T_RISE), float(T_FAST)
    t_peak = tr * np.log(1 + tf / tr)
    expected = (1 - np.exp(-t_peak / tr)) * np.exp(-t_peak / tf)
    assert gaba_b_peak(T_RISE, T_FAST) == pytest.approx(expected, rel=1e-12)


def test_two_decay_peak_is_the_maximum():
    t = np.linspace(0, 3000, 3_000_001) * ms
    assert gaba_b_peak(T_RISE, T_FAST, T_SLOW) == pytest.approx(
        analytic(t, T_SLOW).max(), rel=1e-9)


@pytest.mark.parametrize('backend', BACKENDS)
@pytest.mark.parametrize('owner_soma', [True, False])
@pytest.mark.parametrize('t_slow', [None, T_SLOW])
def test_equations_reproduce_kernel_exactly(owner_soma, t_slow, backend, tmp_path):
    """Exact integration of the generated linear filters equals Eq. 3.3,
    including the superposition of two spikes."""
    with on_backend(backend, tmp_path) as after_run:
        t, g = conductance_trace(owner_soma, 'exact', 0.1*ms, t_slow, after_run=after_run)
    expected = analytic(t, t_slow) + analytic(t - 100*ms, t_slow)
    np.testing.assert_allclose(g, expected, rtol=0, atol=1e-12)


@pytest.mark.parametrize('t_slow', [None, T_SLOW])
def test_euler_converges_to_kernel(t_slow):
    errors = []
    for dt in (0.1*ms, 0.025*ms):
        t, g = conductance_trace(True, 'euler', dt, t_slow)
        expected = analytic(t, t_slow) + analytic(t - 100*ms, t_slow)
        errors.append(np.abs(g - expected).max() / expected.max())
    assert errors[0] < 1e-3                         # measured 5.4e-4
    assert errors[0] / errors[1] == pytest.approx(4, rel=0.05)   # first order


# --------------------------------------------------------------------------- #
# Equations, parameters, scale_g
# --------------------------------------------------------------------------- #
def test_gaba_b_equations_and_parameters():
    s = soma()
    s.synapse('GABA_B', tag='x', g=2*nS, t_rise=T_RISE, t_decay=T_FAST,
              t_decay_slow=T_SLOW)
    Equations(s.equations)
    assert 'I_soma = I_ext_soma + I_GABA_B_x_soma' in s.equations
    p = s.parameters
    assert p['g_GABA_B_x_soma'] == 2*nS
    assert p['t_GABA_B_rise_x_soma'] == T_RISE
    assert p['t_GABA_B_decay_x_soma'] == T_FAST
    assert p['t_GABA_B_decay_slow_x_soma'] == T_SLOW
    assert p['frac_GABA_B_x_soma'] == 0.8
    assert p['w_GABA_B_x_soma'] == 1.0
    assert p['E_GABA_B'] == -89*mV


def test_single_decay_has_no_slow_states():
    s = soma()
    s.synapse('GABA_B', tag='x', g=1*nS, t_rise=T_RISE, t_decay=T_FAST)
    assert 'dy_GABA_B' not in s.equations and 'dz_GABA_B' not in s.equations
    assert 'frac_GABA_B_x_soma' not in s.parameters


def test_custom_fast_fraction():
    s = soma()
    s.synapse('GABA_B', tag='x', g=1*nS, t_rise=T_RISE, t_decay=T_FAST,
              t_decay_slow=T_SLOW, fast_fraction=0.6)
    assert s.parameters['frac_GABA_B_x_soma'] == 0.6


@pytest.mark.parametrize('t_slow, a', [(None, 0.8), (T_SLOW, 0.8), (T_SLOW, 0.5)])
def test_scale_g_sets_peak_to_g(t_slow, a):
    s = soma()
    kwargs = dict(t_decay_slow=t_slow, fast_fraction=a) if t_slow else {}
    s.synapse('GABA_B', tag='x', g=2*nS, t_rise=T_RISE, t_decay=T_FAST,
              scale_g=True, **kwargs)
    t = np.linspace(0, 3000, 3_000_001) * ms
    peak = analytic(t, t_slow, a).max()
    assert float(s.parameters['g_GABA_B_x_soma'] * peak / nS) == \
        pytest.approx(2.0, rel=1e-9)


def test_scale_g_without_g_warns(caplog):
    s = soma()
    s.synapse('GABA_B', tag='x', t_rise=T_RISE, t_decay=T_FAST, scale_g=True)
    assert 'scale_g=True has no effect' in caplog.text
    assert 'g_GABA_B_x_soma' not in s.parameters


@pytest.mark.parametrize('kwargs, message', [
    (dict(t_decay=T_FAST), "needs both 't_rise' and 't_decay'"),
    (dict(t_rise=T_RISE), "needs both 't_rise' and 't_decay'"),
    (dict(t_rise=0*ms, t_decay=T_FAST), "'t_rise' must be positive"),
    (dict(t_rise=T_RISE, t_decay=T_FAST, t_decay_slow=T_FAST),
     "must be longer than 't_decay'"),
    (dict(t_rise=T_RISE, t_decay=T_FAST, fast_fraction=0.5),
     "'fast_fraction' needs 't_decay_slow'"),
    (dict(t_rise=T_RISE, t_decay=T_FAST, t_decay_slow=T_SLOW,
          fast_fraction=1.5), "between 0 and 1"),
    (dict(t_rise=T_RISE, t_decay=T_FAST, t_decay_slow=750), "units"),
])
def test_gaba_b_invalid_arguments_raise(kwargs, message):
    with pytest.raises(ValueError, match=message):
        soma().synapse('GABA_B', tag='x', g=1*nS, **kwargs)


@pytest.mark.parametrize('channel', ['AMPA', 'NMDA', 'GABA_A'])
def test_slow_decay_arguments_only_for_gaba_b(channel):
    with pytest.raises(ValueError, match="only available for the 'GABA_B'"):
        soma().synapse(channel, tag='x', g=1*nS, t_decay=5*ms,
                       t_decay_slow=50*ms)


# --------------------------------------------------------------------------- #
# GABA_A (the 'GABA' channel of Dendrify 2, renamed)
# --------------------------------------------------------------------------- #
# The equations of Dendrify 2's 'GABA' channel (instant rise; rise and decay),
# with GABA renamed to GABA_A: the kinetics must stay exactly these.
GABA_2X = {
    'decay': ('I_GABA_{1}_{0} = g_GABA_{1}_{0} * (E_GABA-V_{0}) * s_GABA_{1}_{0} * w_GABA_{1}_{0}  :amp\n'
           'ds_GABA_{1}_{0}/dt = -s_GABA_{1}_{0} / t_GABA_decay_{1}_{0}  :1'),
    'rise_decay': ('I_GABA_{1}_{0} = g_GABA_{1}_{0} * (E_GABA-V_{0}) * x_GABA_{1}_{0} * w_GABA_{1}_{0}  :amp\n'
           'dx_GABA_{1}_{0}/dt = (-x_GABA_{1}_{0}/t_GABA_decay_{1}_{0}) + s_GABA_{1}_{0}/ms  :1\n'
           'ds_GABA_{1}_{0}/dt = -s_GABA_{1}_{0} / t_GABA_rise_{1}_{0}  :1'),
}


@pytest.mark.parametrize('t_rise', [None, 1*ms])
def test_gaba_a_has_the_kinetics_of_dendrify_2_gaba(t_rise):
    s = soma()
    s.synapse('GABA_A', tag='x', g=1*nS, t_rise=t_rise, t_decay=5*ms)
    expected = GABA_2X['decay' if t_rise is None else 'rise_decay'].replace('GABA', 'GABA_A').format('soma', 'x')
    assert expected in s.equations
    assert s.parameters['E_GABA_A'] == -80*mV
    assert 'E_GABA' not in s.parameters


@pytest.mark.parametrize('holder', ['compartment', 'point'])
def test_plain_gaba_raises_and_points_to_gaba_a(holder):
    h = soma() if holder == 'compartment' else PointNeuronModel(
        'passive', cm_abs=100*pF, gl_abs=5*nS, v_rest=-70*mV)
    with pytest.raises(ValueError, match="'GABA' channel is now called 'GABA_A'"):
        h.synapse('GABA', tag='x', g=1*nS, t_decay=5*ms)


def test_gaba_a_current_uses_e_gaba_a():
    m = PointNeuronModel('passive', cm_abs=100*pF, gl_abs=5*nS, v_rest=-70*mV)
    m.synapse('GABA_A', tag='x', g=1*nS, t_decay=5*ms)
    m.add_params({'E_GABA_A': -70*mV})
    group = m.make_neurongroup(1, method='euler')
    group.s_GABA_A_x = 1
    group.V = -60*mV
    assert_quantity_close(group.I_GABA_A_x[0], 1*nS * (-70*mV - -60*mV))


# --------------------------------------------------------------------------- #
# Whole models
# --------------------------------------------------------------------------- #
def test_gaba_b_hyperpolarises_two_compartment_model():
    s = soma()
    d = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    d.synapse('GABA_B', tag='x', g=2*nS, t_rise=T_RISE, t_decay=T_FAST,
              t_decay_slow=T_SLOW, scale_g=True)
    d.synapse('GABA_A', tag='x', g=2*nS, t_decay=6*ms)
    group = NeuronModel([(s, d, 10*nS)], v_rest=-70*mV).make_neurongroup(1)
    M = b.StateMonitor(group, ['V_dend', 'I_GABA_B_x_dend'], record=0)
    group.s_GABA_B_x_dend = 1
    b.Network(group, M).run(400*ms)
    assert M.V_dend[0].min() < -70*mV
    assert M.V_dend[0].min() > -89*mV
    assert M.I_GABA_B_x_dend[0].min() < 0*pA


def test_gaba_b_point_model_runs():
    m = PointNeuronModel('leakyIF', cm_abs=100*pF, gl_abs=5*nS, v_rest=-70*mV)
    m.synapse('GABA_B', tag='x', g=1*nS, t_rise=T_RISE, t_decay=T_FAST,
              t_decay_slow=T_SLOW)
    group = m.make_neurongroup(1, threshold='V > -50*mV', reset='V = -70*mV',
                               method='euler')
    group.s_GABA_B_x = 1
    b.Network(group).run(50*ms)
    assert group.V[0] < -70*mV
