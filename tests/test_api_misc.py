"""Remaining public API: printing, accessors, warning paths and customisation."""
import logging

import brian2 as b
import numpy as np
import pytest
from brian2.units import cm, mV, ms, nS, pF, uF, um, uS

from dendrify import Compartment, Dendrite, NeuronModel, PointNeuronModel, Soma
from dendrify.ephysproperties import EphysProperties
from dendrify.utils import DimensionlessCompartmentError, same_value


# --------------------------------------------------------------------------- #
# Missing geometry: values are None and a message is logged
# --------------------------------------------------------------------------- #
def test_missing_geometry_gives_none(caplog):
    e = EphysProperties(name='d', length=10*um)  # no diameter
    with caplog.at_level(logging.WARNING):
        assert e.area is None
        assert e.capacitance is None
        assert e.g_leakage is None
        assert e.g_cylinder is None
        assert EphysProperties.g_couple(e, e) is None
    assert caplog.records


def test_model_names_the_values_missing_geometry_leaves_out(caplog):
    soma = Soma('soma', length=25*um)          # no diameter
    dend = Dendrite('dend', length=100*um, diameter=1*um)
    model = NeuronModel([(soma, dend, 10*nS)], cm=1*uF/(cm**2), gl=40*uS/(cm**2),
                        v_rest=-65*mV)
    assert 'C_soma' not in model.parameters and 'C_dend' in model.parameters
    with caplog.at_level(logging.WARNING):
        model.make_neurongroup(1)
    assert 'have no value: C_soma, gL_soma' in caplog.text


def test_same_value_compares_units_and_plain_values():
    assert same_value(-70*mV, -70*mV)
    assert not same_value(-70*mV, -70*nS)      # same number, other unit
    assert not same_value(-70*mV, -0.07)       # unit missing
    assert same_value('E_Na', 'E_Na')          # not quantities: compared with ==
    assert not same_value('E_Na', 'E_K')


def test_synapse_values_can_be_given_later_with_add_params():
    """The Dendrify 101 tutorial adds synapses without g and t_decay to show
    their equations; add_params gives the values later."""
    traces = []
    for later in (False, True):
        b.start_scope()
        soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
        dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
        if later:
            dend.synapse('AMPA', tag='x')
            assert not {'g_AMPA_x_dend', 't_AMPA_decay_x_dend'} & dend.parameters.keys()
            dend.add_params({'g_AMPA_x_dend': 1*nS, 't_AMPA_decay_x_dend': 5*ms})
        else:
            dend.synapse('AMPA', tag='x', g=1*nS, t_decay=5*ms)
        g = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV).make_neurongroup(1)
        M = b.StateMonitor(g, 'V_dend', record=0)
        g.s_AMPA_x_dend = 1
        b.Network(g, M).run(10*ms)
        traces.append(M.V_dend[0][:])
    assert np.max(traces[0]) > -60*mV
    np.testing.assert_array_equal(traces[1], traces[0])


def test_add_params_twice_merges_the_values():
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    model = NeuronModel([(Soma('s', cm_abs=200*pF, gl_abs=10*nS),
                          Dendrite('d', cm_abs=50*pF, gl_abs=2.5*nS), 15*nS)], v_rest=-60*mV)
    point = PointNeuronModel('leakyIF', cm_abs=100*pF, gl_abs=10*nS, v_rest=-65*mV)
    for obj in (soma, model, point):
        obj.add_params({'foo': 1*mV, 'bar': 2*mV})
        obj.add_params({'bar': 3*mV})
        assert (obj.parameters['foo'], obj.parameters['bar']) == (1*mV, 3*mV), obj


def test_dimensionless_without_values_gives_none():
    e = EphysProperties(name='d', cm_abs=10*pF)
    assert e.g_leakage is None
    e2 = EphysProperties(name='d', gl_abs=1*nS)
    assert e2.capacitance is None


def test_ephys_str():
    assert 'ATTRIBUTES' in str(EphysProperties(name='d', cm_abs=1*pF))


# --------------------------------------------------------------------------- #
# Compartment accessors and printing
# --------------------------------------------------------------------------- #
def test_compartment_geometry_accessors():
    c = Soma('soma', length=20*um, diameter=20*um, cm=1*uF/cm**2, gl=50*uS/cm**2)
    assert c.area == c._ephys_object.area
    assert c.capacitance == c._ephys_object.capacitance
    assert c.g_leakage == c._ephys_object.g_leakage


def test_compartment_and_dendrite_str():
    assert 'EQUATIONS' in str(Compartment('c', cm_abs=1*pF, gl_abs=1*nS))
    d = Dendrite('d', cm_abs=1*pF, gl_abs=1*nS)
    d.dspikes('Na', g_rise=1*nS, g_fall=1*nS)
    assert 'spike_Na_d' in str(d)


def test_dendrite_without_events():
    d = Dendrite('d')
    assert d.events == {} and d.event_names == []


def test_duplicate_or_missing_equation_edits_warn(caplog):
    c = Soma('soma')
    with caplog.at_level(logging.WARNING):
        c.add_equations(c.equations.splitlines()[0])
        c.replace_equations('not there', 'x')
    assert len(caplog.records) == 2


def test_connect_rejects_non_conductance_types():
    a, b = Soma('a', cm_abs=1*pF, gl_abs=1*nS), Dendrite('b', cm_abs=1*pF, gl_abs=1*nS)
    with pytest.raises(ValueError):
        a.connect(b, g=5)


def test_invalid_time_and_reversal_types():
    d = Dendrite('d')
    with pytest.raises(ValueError):
        d._time_param(5, 'duration_rise')
    with pytest.raises(ValueError):
        d._ionic_param(5, 'reversal_rise')


# --------------------------------------------------------------------------- #
# NeuronModel customisation
# --------------------------------------------------------------------------- #
def model():
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    return NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)


def test_model_add_and_replace_equations(caplog):
    m = model()
    m.add_equations('dz/dt = -z/(10*ms) : 1')
    m.add_equations('dq/dt = -q/(10*ms) : 1')
    assert 'dz/dt' in m.equations and 'dq/dt' in m.equations
    m.replace_equations('I_ext_soma  :amp', 'I_ext_soma  :amp (constant)')
    assert '(constant)' in m.equations
    with caplog.at_level(logging.WARNING):
        m.add_equations('dz/dt = -z/(10*ms) : 1')
        m.replace_equations('not there', 'x')
    assert len(caplog.records) == 2


def test_model_level_area_params_rejected_for_dimensionless():
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    with pytest.raises(DimensionlessCompartmentError):
        NeuronModel([(soma, dend, 15*nS)], cm=1*uF/cm**2)


def test_second_reset_with_unknown_variable_raises():
    with pytest.raises(ValueError):
        model().make_neurongroup(1, threshold='V_soma > -40*mV', reset='V_soma = 40*mV',
                                 second_reset='V_somma = -50*mV', spike_width=0.8*ms,
                                 refractory=4*ms)


# --------------------------------------------------------------------------- #
# PointNeuronModel accessors and printing
# --------------------------------------------------------------------------- #
def test_point_accessors_and_str():
    p = PointNeuronModel(length=20*um, diameter=20*um, cm=1*uF/cm**2, gl=50*uS/cm**2,
                         v_rest=-65*mV)
    assert p.area == p._ephys_object.area
    assert p.capacitance == p._ephys_object.capacitance
    assert p.g_leakage == p._ephys_object.g_leakage
    assert not p.dimensionless
    assert 'EQUATIONS' in str(p)
    p.add_equations('dz/dt = -z/(10*ms) : 1')
    p.add_equations('dq/dt = -q/(10*ms) : 1')
    assert 'dq/dt' in p.equations


def test_point_and_compartment_norm_factor_agree():
    np.testing.assert_allclose(PointNeuronModel.g_norm_factor(2*ms, 7*ms),
                               Compartment.g_norm_factor(2*ms, 7*ms))


# --------------------------------------------------------------------------- #
# Validation added in Dendrify 3 (Phase 2)
# --------------------------------------------------------------------------- #
def test_mechanism_needs_total_current_line():
    c = Soma('soma', cm_abs=1*pF, gl_abs=1*nS)
    c.replace_equations('I_soma = I_ext_soma', 'I_soma = 2*I_ext_soma')
    with pytest.raises(ValueError, match='sums all currents'):
        c.synapse('AMPA', tag='x', g=1*nS, t_decay=2*ms)
    p = PointNeuronModel(cm_abs=1*pF, gl_abs=1*nS)
    p._equations = p._equations.replace('I = I_ext', 'I = 2*I_ext')
    with pytest.raises(ValueError, match='sums all currents'):
        p.noise()


@pytest.mark.parametrize('kwargs,message', [
    (dict(g=1*ms, t_decay=2*ms), "'g'"),
    (dict(g=1*nS, t_decay=2*mV), "'t_decay'"),
    (dict(g=1*nS, t_rise=1*ms), "without 't_decay'"),
    (dict(g=1*nS, t_rise=0*ms, t_decay=2*ms), 'positive'),
    (dict(g=1*nS, t_rise=2*ms, t_decay=2*ms, scale_g=True), 'scale_g'),
])
def test_synapse_argument_validation(kwargs, message):
    with pytest.raises(ValueError, match=message):
        Soma('soma').synapse('AMPA', tag='x', **kwargs)


def test_scale_g_without_kinetics_warns(caplog):
    with caplog.at_level(logging.WARNING):
        Soma('soma').synapse('AMPA', tag='x', g=1*nS, t_decay=2*ms, scale_g=True)
    assert 'scale_g' in caplog.text


def test_connect_validates_units_and_cylinder_name():
    a, b = Soma('a', cm_abs=1*pF, gl_abs=1*nS), Dendrite('b', cm_abs=1*pF, gl_abs=1*nS)
    with pytest.raises(ValueError):
        a.connect(b, g=10*ms)
    g1 = Soma('a', length=10*um, diameter=1*um)
    g2 = Dendrite('b', length=10*um, diameter=1*um)
    with pytest.raises(ValueError, match="neither"):
        g1.connect(g2, g='cylinder_c')


def test_second_reset_needs_refractory():
    with pytest.raises(ValueError, match='refractory'):
        model().make_neurongroup(1, threshold='V_soma > -40*mV', reset='V_soma = 40*mV',
                                 second_reset='V_soma = -50*mV', spike_width=0.8*ms)


def test_second_reset_allows_used_temporaries():
    group = model().make_neurongroup(
        1, threshold='V_soma > -40*mV', reset='V_soma = 40*mV',
        second_reset='v_new = -50*mV; V_soma = v_new', spike_width=0.8*ms,
        refractory=4*ms)
    assert 'second_reset' in group.events


def test_missing_resting_potential_warns_and_skips(caplog):
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    m = NeuronModel([(soma, dend, 15*nS)])
    with caplog.at_level(logging.WARNING):
        g = m.make_neurongroup(1)
    assert 'EL_soma' in caplog.text and 'V_soma was not initialised' in caplog.text
    assert g.V_soma[0] == 0*mV
    with caplog.at_level(logging.WARNING):
        PointNeuronModel(cm_abs=1*pF, gl_abs=1*nS).make_neurongroup(1)
    assert 'V was not initialised' in caplog.text


def test_as_graph_returns_figure_and_handles_no_soma():
    import matplotlib.pyplot as plt
    d1 = Dendrite('d1', cm_abs=1*pF, gl_abs=1*nS)
    d2 = Dendrite('d2', cm_abs=1*pF, gl_abs=1*nS)
    fig, ax = NeuronModel([(d1, d2, 1*nS)], v_rest=-65*mV).as_graph(seed=1)
    assert ax.get_title() == 'Model graph'
    plt.close('all')


def test_log_messages_printed_once():
    """Dendrify's own handler prints when the application has not configured
    logging, and stays silent when it has (the application's handlers then
    print the message through propagation), so nothing is printed twice."""
    import io

    from dendrify.utils import get_logger
    log = get_logger('dendrify.test')
    handler = next(h for h in logging.getLogger('dendrify').handlers
                   if getattr(h, '_dendrify_handler', False))
    root = logging.getLogger()
    saved_handlers, saved_stream = root.handlers[:], handler.stream
    own, app = io.StringIO(), io.StringIO()
    try:
        handler.stream = own
        root.handlers = []
        log.warning('first')
        root.addHandler(logging.StreamHandler(app))
        log.warning('second')
    finally:
        root.handlers = saved_handlers
        handler.stream = saved_stream
    assert own.getvalue().count('first') == 1 and 'second' not in own.getvalue()
    assert app.getvalue().count('second') == 1
