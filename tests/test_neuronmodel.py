"""NeuronModel: assembly, parameter handling and NeuronGroup creation."""
import brian2 as b
import pytest
from brian2.units import cm, mV, ms, nS, ohm, pF, uF, um, uS

from dendrify import Dendrite, NeuronModel, Soma
from dendrify.utils import DimensionlessCompartmentError

DSPIKE_CONFIG = dict(threshold=-35*mV, duration_rise=1.2*ms, duration_fall=2.4*ms,
                     offset_fall=0.2*ms, refractory=5*ms, reversal_rise='E_Na',
                     reversal_fall='E_K')


def two_comp(dspikes=False, **model_kw):
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    if dspikes:
        dend.dspikes('Na', g_rise=30*nS, g_fall=15*nS)
    model = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV, **model_kw)
    if dspikes:
        model.config_dspikes('Na', **DSPIKE_CONFIG)
    return model


def geometric_pair(dend_kw=None):
    soma = Soma('soma', length=20*um, diameter=20*um)
    dend = Dendrite('dend', length=100*um, diameter=1*um, **(dend_kw or {}))
    return soma, dend


# --------------------------------------------------------------------------- #
# Assembly
# --------------------------------------------------------------------------- #
def test_equations_and_parameters_merge_all_compartments():
    m = two_comp()
    assert 'dV_soma/dt' in m.equations and 'dV_dend/dt' in m.equations
    p = m.parameters
    assert p['g_soma_dend'] == 15*nS and p['g_dend_soma'] == 15*nS
    assert p['EL_soma'] == -60*mV and p['EL_dend'] == -60*mV


def test_original_compartments_are_not_modified():
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    soma_eqs = soma.equations
    NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)
    assert soma.equations == soma_eqs
    assert soma._ephys_object.v_rest is None


def test_duplicate_names_raise():
    a, b_ = Soma('x', cm_abs=1*pF, gl_abs=1*nS), Dendrite('x', cm_abs=1*pF, gl_abs=1*nS)
    c = Dendrite('y', cm_abs=1*pF, gl_abs=1*nS)
    with pytest.raises(ValueError):
        NeuronModel([(a, c, 1*nS), (b_, c, 1*nS)])


def test_self_connection_raises():
    a = Soma('x', cm_abs=1*pF, gl_abs=1*nS)
    with pytest.raises(ValueError):
        NeuronModel([(a, a, 1*nS)])


@pytest.mark.parametrize('bad', [[(Soma('x'),)], [('x', 'y')]])
def test_malformed_connections_raise(bad):
    with pytest.raises((ValueError, TypeError)):
        NeuronModel(bad)


def test_mixed_dimensionless_raises():
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', length=100*um, diameter=1*um)
    with pytest.raises(DimensionlessCompartmentError):
        NeuronModel([(soma, dend, 10*nS)])


# --------------------------------------------------------------------------- #
# Global (model-level) properties
# --------------------------------------------------------------------------- #
def test_model_level_properties_apply_to_all_compartments():
    soma, dend = geometric_pair()
    m = NeuronModel([(soma, dend)], cm=1*uF/cm**2, gl=50*uS/cm**2,
                    r_axial=150*ohm*cm, v_rest=-65*mV, spine_factor=2.0)
    s, d = m._compartments
    assert s._ephys_object.cm == 1*uF/cm**2 and d._ephys_object.cm == 1*uF/cm**2
    assert d._ephys_object.spine_factor == 2.0
    assert s._ephys_object.spine_factor == 1.0  # spines only on dendrites


def test_compartment_factors_kept_when_model_does_not_set_them():
    soma, dend = geometric_pair({'spine_factor': 2.0})
    m = NeuronModel([(soma, dend)], cm=1*uF/cm**2, gl=50*uS/cm**2,
                    r_axial=150*ohm*cm, v_rest=-65*mV)
    assert m._compartments[1]._ephys_object.spine_factor == 2.0


def test_model_add_params_override_defaults():
    m = two_comp()
    m.add_params({'E_GABA': -70*mV})
    assert m.parameters['E_GABA'] == -70*mV


def test_compartment_add_params_override_defaults():
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    soma.add_params({'E_GABA': -70*mV})
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    m = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)
    assert m.parameters['E_GABA'] == -70*mV


# --------------------------------------------------------------------------- #
# dSpike configuration
# --------------------------------------------------------------------------- #
def test_config_dspikes_sets_parameters():
    p = two_comp(dspikes=True).parameters
    assert p['Vth_Na_dend'] == -35*mV
    assert p['E_rise_Na'] == p['E_Na'] and p['E_fall_Na'] == p['E_K']
    for key in ['duration_rise_Na_dend', 'duration_fall_Na_dend',
                'offset_fall_Na_dend', 'refractory_Na_dend']:
        assert p[key] is not None


def test_partial_config_dspikes_keeps_other_parameters():
    m = two_comp(dspikes=True)
    before = dict(m.parameters)
    m.config_dspikes('Na', threshold=-30*mV)
    after = m.parameters
    assert after['Vth_Na_dend'] == -30*mV
    for key in ['duration_rise_Na_dend', 'duration_fall_Na_dend',
                'offset_fall_Na_dend', 'refractory_Na_dend', 'E_rise_Na', 'E_fall_Na']:
        assert after[key] == before[key], key


def test_events_and_actions():
    m = two_comp(dspikes=True)
    assert m.event_names == ['spike_Na_dend']
    assert 'spiketime_Na_dend' in m.event_actions['spike_Na_dend']


# --------------------------------------------------------------------------- #
# NeuronGroup creation
# --------------------------------------------------------------------------- #
def test_make_neurongroup_initialises_voltages():
    g = two_comp().make_neurongroup(3, method='euler')
    assert all(g.V_soma == -60*mV) and all(g.V_dend == -60*mV)
    assert len(g) == 3


def test_make_neurongroup_without_init_rest():
    g = two_comp().make_neurongroup(1, init_rest=False)
    assert g.V_soma[0] == 0*mV


def test_make_neurongroup_registers_dspike_events():
    g = two_comp(dspikes=True).make_neurongroup(1)
    assert 'spike_Na_dend' in g.events


def test_make_neurongroup_show_prints(capsys):
    two_comp(dspikes=True).make_neurongroup(1, show=True)
    out = capsys.readouterr().out
    assert 'V_soma' in out and 'run_on_event' in out


def test_make_neurongroup_passes_kwargs():
    g = two_comp().make_neurongroup(1, threshold='V_soma > -40*mV',
                                    reset='V_soma = -55*mV', refractory=2*ms,
                                    name='pyramidal')
    assert g.name == 'pyramidal'


def test_user_operation_next_to_dspike_resetter():
    g = two_comp(dspikes=True).make_neurongroup(1)

    @b.network_operation(when='after_resets')
    def noop():
        pass

    b.Network(g, noop).run(1*ms)


# --------------------------------------------------------------------------- #
# Second reset
# --------------------------------------------------------------------------- #
SECOND_RESET = dict(threshold='V_soma > -40*mV', reset='V_soma = 40*mV',
                    second_reset='V_soma = -50*mV', spike_width=0.8*ms,
                    refractory=4*ms)


def test_second_reset_returns_only_the_group():
    group = two_comp().make_neurongroup(1, **SECOND_RESET)
    assert isinstance(group, b.NeuronGroup)
    b.Network(group).run(1*ms)


@pytest.mark.parametrize('missing', ['second_reset', 'spike_width'])
def test_second_reset_requires_both_arguments(missing):
    kw = dict(SECOND_RESET)
    del kw[missing]
    with pytest.raises(ValueError):
        two_comp().make_neurongroup(1, **kw)


# spike_width is 8 steps at dt = 0.1 ms; refractory must be at least 9 steps.
@pytest.mark.parametrize('refractory', [0.3*ms, 0.8*ms, 0.85*ms])
def test_second_reset_rejects_refractory_not_longer_than_spike_width(refractory):
    with pytest.raises(ValueError, match='longer than spike_width'):
        two_comp().make_neurongroup(1, **{**SECOND_RESET, 'refractory': refractory})


@pytest.mark.parametrize('refractory,extra', [(0.9*ms, {}),
                                              (0.85*ms, {'dt': 0.05*ms})])
def test_second_reset_accepts_refractory_one_step_longer(refractory, extra):
    group = two_comp().make_neurongroup(1, **{**SECOND_RESET, 'refractory': refractory},
                                        **extra)
    b.Network(group).run(1*ms)


# --------------------------------------------------------------------------- #
# Visualisation
# --------------------------------------------------------------------------- #
def test_as_graph_runs_headless():
    import matplotlib.pyplot as plt
    two_comp().as_graph(seed=1)
    plt.close('all')


def test_str_lists_equations_and_events():
    txt = str(two_comp(dspikes=True))
    assert 'EQUATIONS' in txt and 'spike_Na_dend' in txt


# --------------------------------------------------------------------------- #
# Parameter layers: defaults < compartment-derived < compartment explicit < model
# --------------------------------------------------------------------------- #
def test_model_level_property_overrides_compartment_value_with_warning(caplog):
    import logging
    soma, dend = geometric_pair({'spine_factor': 2.0})
    with caplog.at_level(logging.WARNING):
        m = NeuronModel([(soma, dend)], cm=1*uF/cm**2, gl=50*uS/cm**2,
                        r_axial=150*ohm*cm, v_rest=-65*mV, spine_factor=1.5)
    assert m._compartments[1]._ephys_object.spine_factor == 1.5
    assert "overriding the value 2.0 given to 'dend'" in caplog.text


def test_shared_name_with_conflicting_values_raises():
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    soma.add_params({'tauw': 100*ms})
    dend.add_params({'tauw': 50*ms})
    m = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)
    with pytest.raises(ValueError, match="'tauw'"):
        m.parameters


def test_shared_name_with_equal_values_is_fine():
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    soma.add_params({'tauw': 100*ms})
    dend.add_params({'tauw': 100*ms})
    assert NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV).parameters['tauw'] == 100*ms


def test_model_add_params_wins_over_compartment_with_warning(caplog):
    import logging
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    soma.add_params({'E_GABA': -70*mV})
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    m = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)
    m.add_params({'E_GABA': -75*mV})
    assert m.parameters['E_GABA'] == -75*mV
    with caplog.at_level(logging.WARNING):
        m.make_neurongroup(1)
    assert "overriding the value -70. mV from 'soma'" in caplog.text


def test_explicit_value_overrides_derived_with_warning(caplog):
    import logging
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    soma.add_params({'EL_soma': -50*mV})
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    m = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)
    assert m.parameters['EL_soma'] == -50*mV
    with caplog.at_level(logging.WARNING):
        m.make_neurongroup(1)
    assert "'EL_soma'" in caplog.text and 'overrides' in caplog.text
