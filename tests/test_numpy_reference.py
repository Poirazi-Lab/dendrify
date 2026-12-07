"""Dendrify's dSpike mechanism against an independent numpy implementation.

The reference follows the user's notebook (active_dendrite_brian_vs_numpy.ipynb):
forward Euler, dSpike detected when V_dend >= Vth after an update and the
previous dSpike started at least ``refractory`` earlier, currents switched on
from the next update. Two agreed changes relative to the notebook: a soma is
attached (Dendrify models need two compartments) and the rise/fall windows are
half-open, so each lasts exactly the requested duration.
"""
import brian2 as b
import numpy as np
import pytest
from brian2.units import mV, ms, nS, pA, pF

from dendrify import Dendrite, NeuronModel, Soma

DT = 0.1e-3
P = dict(EL=-70e-3, Cs=200e-12, gLs=10e-9, Cd=200e-12, gLd=10e-9, gc=5e-9,
         E_rise=70e-3, E_fall=-89e-3, vth=-45e-3, g_rise=30e-9, g_fall=28e-9,
         d_rise=2e-3, d_fall=4e-3, o_fall=1e-3, t_ref=5e-3, I=450e-12)


def numpy_reference(sim_time, dt=DT, p=P):
    n = int(round(sim_time / dt))
    R, F, O, REF = (int(round(p[k] / dt)) for k in ('d_rise', 'd_fall', 'o_fall', 't_ref'))
    vs, vd = np.full(n, p['EL']), np.full(n, p['EL'])
    spike = -10**9
    i_rise = i_fall = 0.0
    for t in range(1, n):
        dvs = (p['gLs'] * (p['EL'] - vs[t-1]) + p['gc'] * (vd[t-1] - vs[t-1])) / p['Cs']
        dvd = (p['gLd'] * (p['EL'] - vd[t-1]) + p['gc'] * (vs[t-1] - vd[t-1])
               + p['I'] + i_rise + i_fall) / p['Cd']
        vs[t] = vs[t-1] + dt * dvs
        vd[t] = vd[t-1] + dt * dvd
        if vd[t] >= p['vth'] and t >= spike + REF:
            spike = t
        i_rise = p['g_rise'] * (p['E_rise'] - vd[t]) * (spike <= t < spike + R)
        i_fall = p['g_fall'] * (p['E_fall'] - vd[t]) * (spike + O <= t < spike + O + F)
    return vs, vd


def dendrify_model(sim_time):
    soma = Soma('soma', model='passive', cm_abs=P['Cs']*1e12*pF, gl_abs=P['gLs']*1e9*nS)
    dend = Dendrite('dend', cm_abs=P['Cd']*1e12*pF, gl_abs=P['gLd']*1e9*nS)
    dend.dspikes('Na', g_rise=P['g_rise']*1e9*nS, g_fall=P['g_fall']*1e9*nS)
    model = NeuronModel([(soma, dend, P['gc']*1e9*nS)], v_rest=P['EL']*1e3*mV)
    model.config_dspikes('Na', threshold=P['vth']*1e3*mV, duration_rise=P['d_rise']*1e3*ms,
                         duration_fall=P['d_fall']*1e3*ms, offset_fall=P['o_fall']*1e3*ms,
                         refractory=P['t_ref']*1e3*ms, reversal_rise=P['E_rise']*1e3*mV,
                         reversal_fall=P['E_fall']*1e3*mV)
    g = model.make_neurongroup(1, method='euler')
    g.I_ext_dend = P['I']*1e12*pA
    M = b.StateMonitor(g, ['V_soma', 'V_dend'], record=0)
    b.Network(g, M).run(sim_time * 1e3 * ms)
    return np.asarray(M.V_soma[0]), np.asarray(M.V_dend[0])


def test_reference_exercises_refractoriness():
    """Guard: the protocol must contain repeated dSpikes limited by refractoriness."""
    _, vd = numpy_reference(0.3)
    crossings = np.flatnonzero((vd[1:] >= P['vth']) & (vd[:-1] < P['vth']))
    assert len(crossings) >= 5


@pytest.mark.xfail(reason="A1 + A2: Dendrify schedules dSpike actions 'after_resets' "
                          "and uses inclusive window ends")
def test_dendrify_matches_numpy_reference():
    vs_ref, vd_ref = numpy_reference(0.3)
    vs, vd = dendrify_model(0.3)
    np.testing.assert_allclose(vd, vd_ref, rtol=0, atol=1e-12)
    np.testing.assert_allclose(vs, vs_ref, rtol=0, atol=1e-12)
