"""Playground: its fast engine must equal Dendrify's dSpike mechanism, and the
GUI must run headless and react to its widgets."""
import brian2 as b
import matplotlib.pyplot as plt
import numpy as np
import pytest
from brian2.units import mV, ms, nS, pA, pF

from dendrify import Dendrite, Playground
from dendrify.playground import simulate_dspike_compartment

BASE = dict(C=80*pF, gL=3*nS, EL=-70*mV, current=120*pA, threshold=-40*mV,
            g_rise=20*nS, g_fall=20*nS, duration_rise=2*ms, duration_fall=3*ms,
            offset_fall=1*ms, refractory=5*ms, reversal_rise=70*mV,
            reversal_fall=-89*mV, idle_period=5*ms, stim_time=100*ms,
            post_stim_time=50*ms, dt=0.1*ms)


def dendrify_compartment(p):
    """The same single compartment, built from a Dendrite and run with Brian."""
    b.defaultclock.dt = p['dt']
    d = Dendrite('d', cm_abs=p['C'], gl_abs=p['gL'], v_rest=p['EL'])
    d.dspikes('X', threshold=p['threshold'], g_rise=p['g_rise'], g_fall=p['g_fall'],
              duration_rise=p['duration_rise'], duration_fall=p['duration_fall'],
              offset_fall=p['offset_fall'], refractory=p['refractory'],
              reversal_rise=p['reversal_rise'], reversal_fall=p['reversal_fall'])
    g = b.NeuronGroup(1, d.equations, events=d.events, namespace=d.parameters,
                      method='euler')
    for event, action in d._event_actions.items():
        g.run_on_event(event, action)
    g.V_d = p['EL']
    M = b.StateMonitor(g, ['V_d', 'g_rise_X_d', 'g_fall_X_d'], record=0)
    net = b.Network(g, M)
    net.run(p['idle_period'])
    g.I_ext_d = p['current']
    net.run(p['stim_time'])
    g.I_ext_d = 0*pA
    net.run(p['post_stim_time'])
    return M.V_d[0] / mV, M.g_rise_X_d[0] / nS, M.g_fall_X_d[0] / nS


CASES = {
    'defaults': {},
    'subthreshold': dict(current=60*pA),
    'short_refractory': dict(refractory=1*ms),          # shorter than the dSpike
    'zero_offset': dict(duration_rise=0.5*ms, offset_fall=0*ms, threshold=-50*mV),
    'ca_like': dict(reversal_rise=136*mV, duration_rise=10*ms, g_fall=5*nS),
    'fine_dt': dict(dt=0.025*ms),
}


@pytest.mark.parametrize('name', CASES)
def test_engine_equals_dendrify(name):
    p = {**BASE, **CASES[name]}
    t, v, g_pos, g_neg = simulate_dspike_compartment(**p)
    v_ref, gr_ref, gf_ref = dendrify_compartment(p)
    assert len(v) == len(v_ref)
    np.testing.assert_allclose(v, v_ref, rtol=0, atol=1e-9)      # mV, i.e. 1e-12 V
    np.testing.assert_allclose(g_pos, gr_ref, rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(g_neg, gf_ref, rtol=1e-12, atol=1e-12)
    if name != 'subthreshold':
        assert g_pos.max() > 0, "protocol should contain dSpikes"


@pytest.fixture
def playground():
    pg = Playground()
    pg.run()          # show() is a no-op under the Agg backend
    yield pg
    plt.close('all')


def test_initial_simulation_produces_dspikes(playground):
    assert len(playground.t) == 1550
    assert np.max(playground.g_pos) > 0


def test_slider_change_reruns_simulation(playground):
    playground.sliders[2].set_val(0)        # g_rise -> 0 nS (callback reruns)
    assert np.max(playground.g_pos) == 0


def test_invalid_parameter_keys_raise():
    with pytest.raises(KeyError):
        Playground().set_model_params({'Cm': 1})


def test_text_boxes_and_reset(playground):
    playground.neuron_boxes[0].set_val('100')      # C in pF
    playground._update_neuron_params(None)
    assert playground.model_params['C'] == 100*pF
    playground.sim_boxes[1].set_val('50')          # stimulus duration in ms
    playground._update_simulation_params(None)
    assert playground.simulation_params['stim_time'] == 50*ms
    assert len(playground.t) == 1050
    playground.neuron_boxes[0].set_val('abc')      # invalid input is ignored
    playground._update_neuron_params(None)
    assert playground.model_params['C'] == 100*pF
    playground.sim_boxes[1].set_val('abc')
    playground._update_simulation_params(None)
    assert playground.simulation_params['stim_time'] == 50*ms
    playground._reset(None)


def test_set_slider_params_before_run():
    pg = Playground()
    pg.set_slider_params({'current': [0, 300, 150, 5, pA]})
    pg.run()
    assert (pg.sliders[0].val, pg.sliders[0].valmax) == (150, 300)
    plt.close('all')


def test_timeit_prints_the_simulation_time(capsys):
    pg = Playground()
    pg.run(timeit=True)
    assert 'Simulation run in' in capsys.readouterr().out
    plt.close('all')


def test_simulation_is_fast(playground):
    """The dSpike engine keeps slider updates instant: 0.4 ms per simulation
    (0.9 ms under coverage), where the Brian engine it replaced took about
    90 ms. Only the simulation is timed: the redraw time depends on the machine."""
    import time
    playground._run_simulation()                     # warm-up
    durations = []
    for _ in range(10):
        start = time.perf_counter()
        playground._run_simulation()
        durations.append(time.perf_counter() - start)
    assert np.median(durations) < 0.01, f"{1e3*np.median(durations):.1f} ms per simulation"


def test_reversal_buttons_switch_between_na_and_ca(playground):
    v_na = playground.V.copy()
    playground.reversal_buttons.set_active(1)       # Ca (callback reruns)
    assert playground._reversal_rise() == 136*mV
    assert not np.array_equal(playground.V, v_na)
    playground._reset(None)
    assert playground._reversal_rise() == 70*mV
    np.testing.assert_array_equal(playground.V, v_na)


def test_reversal_buttons_fall_back_to_stacked_layout(monkeypatch):
    # matplotlib < 3.11 has no layout argument: the buttons are stacked.
    import dendrify.playground as pg_module
    original = pg_module.RadioButtons

    def old_radio_buttons(*args, **kwargs):
        if 'layout' in kwargs:
            raise TypeError("unexpected keyword argument 'layout'")
        return original(*args, **kwargs)

    monkeypatch.setattr(pg_module, 'RadioButtons', old_radio_buttons)
    pg = Playground()
    pg.run()
    try:
        assert pg.reversal_buttons.ax.get_position().height > 0.05
        pg.reversal_buttons.set_active(1)
        assert pg._reversal_rise() == 136*mV
    finally:
        plt.close('all')


def test_reversal_buttons_fill_the_row_and_react_to_clicks(playground):
    from matplotlib.backend_bases import MouseEvent
    buttons = playground.reversal_buttons
    ax, canvas = buttons.ax, playground.fig.canvas
    renderer = canvas.get_renderer()
    circles = ax.collections[0]
    margin = circles.get_offsets()[0, 0]
    right = buttons.labels[-1].get_window_extent(renderer).x1
    assert right == pytest.approx(ax.bbox.x0 + (1 - margin) * ax.bbox.width, abs=1)
    # A click on the moved Ca circle selects Ca.
    x, y = circles.get_offset_transform().transform(circles.get_offsets()[1])
    canvas.callbacks.process('button_press_event',
                             MouseEvent('button_press_event', canvas, x, y, button=1))
    assert playground._reversal_rise() == 136*mV
