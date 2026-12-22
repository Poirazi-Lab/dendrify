"""NeuronModel: assembly, parameter handling and NeuronGroup creation."""
import brian2 as b
import numpy as np
import pytest
from brian2.units import cm, mV, ms, nA, nS, ohm, pA, pF, uF, um, uS

from helpers import assert_quantity_close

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


def test_pair_order_does_not_change_the_model():
    """(dend, soma) couples like (soma, dend), also when a compartment is the
    second element of several pairs."""
    def simulate(reverse):
        b.start_scope()
        soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
        d1 = Dendrite('d1', cm_abs=50*pF, gl_abs=2.5*nS)
        d2 = Dendrite('d2', cm_abs=40*pF, gl_abs=2*nS)
        pairs = ([(d1, soma, 15*nS), (d2, soma, 10*nS)] if reverse
                 else [(soma, d1, 15*nS), (soma, d2, 10*nS)])
        model = NeuronModel(pairs, v_rest=-60*mV)
        g = model.make_neurongroup(1, method='euler')
        M = b.StateMonitor(g, ['V_soma', 'V_d1', 'V_d2'], record=0)
        g.I_ext_d1 = 100*pA
        b.Network(g, M).run(20*ms)
        return model.parameters, np.array([M.V_soma[0], M.V_d1[0], M.V_d2[0]])

    p_forward, v_forward = simulate(reverse=False)
    p_reverse, v_reverse = simulate(reverse=True)
    assert p_reverse.keys() == p_forward.keys()
    assert p_reverse['g_soma_d2'] == p_reverse['g_d2_soma'] == 10*nS
    np.testing.assert_allclose(v_reverse, v_forward, rtol=1e-12)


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
# Model-level properties: they fill in what a compartment does not have
# --------------------------------------------------------------------------- #
MODEL_VALUES = dict(cm=1*uF/cm**2, gl=40*uS/cm**2, r_axial=150*ohm*cm, v_rest=-65*mV,
                    scale_factor=2.8, spine_factor=1.5)
OWN_VALUES = dict(cm=2*uF/cm**2, gl=30*uS/cm**2, r_axial=100*ohm*cm, v_rest=-70*mV,
                  scale_factor=1.0, spine_factor=1.0)   # 1.0 given is kept, too


def four_compartments(soma_kw=None, dist_kw=None, **model_kw):
    soma = Soma('soma', model='leakyIF', length=25*um, diameter=25*um, **(soma_kw or {}))
    trunk = Dendrite('trunk', length=100*um, diameter=2.5*um)
    prox = Dendrite('prox', length=100*um, diameter=1*um)
    dist = Dendrite('dist', length=100*um, diameter=0.5*um, **(dist_kw or {}))
    graph = [(soma, trunk, 15*nS), (trunk, prox, 6*nS), (prox, dist, 2*nS)]
    return NeuronModel(graph, **{**MODEL_VALUES, **model_kw})


def test_model_level_properties_apply_to_all_compartments():
    p = four_compartments().parameters
    assert all(p[f'EL_{c}'] == -65*mV for c in ('soma', 'trunk', 'prox', 'dist'))
    # spine_factor applies only to dendrites
    assert_quantity_close(p['C_soma'], np.pi * 25*um * 25*um * 2.8 * 1*uF/cm**2)
    assert_quantity_close(p['C_dist'], np.pi * 100*um * 0.5*um * 2.8 * 1.5 * 1*uF/cm**2)


def test_a_compartment_keeps_its_own_resting_potential():
    model = four_compartments(soma_kw={'v_rest': -70*mV})
    group = model.make_neurongroup(1)
    assert model.parameters['EL_soma'] == -70*mV and group.V_soma[0] == -70*mV
    for name in ('trunk', 'prox', 'dist'):
        assert model.parameters[f'EL_{name}'] == -65*mV
        assert getattr(group, f'V_{name}')[0] == -65*mV


@pytest.mark.parametrize('param', OWN_VALUES)
def test_model_values_fill_in_only_what_a_compartment_lacks(param):
    model = four_compartments(dist_kw={param: OWN_VALUES[param]})
    ephys = {c.name: c._ephys_object for c in model._compartments}
    assert getattr(ephys['dist'], param) == OWN_VALUES[param]
    for name in ('trunk', 'prox'):
        assert getattr(ephys[name], param) == MODEL_VALUES[param]


@pytest.mark.parametrize('param', OWN_VALUES)
def test_shared_params_rejects_a_different_compartment_value(param):
    with pytest.raises(ValueError, match=f"^'{param}' is set twice: .* in 'dist'"):
        four_compartments(dist_kw={param: OWN_VALUES[param]}, shared_params=True)


def test_shared_params_accepts_equal_or_missing_compartment_values():
    default, shared, equal = (four_compartments(), four_compartments(shared_params=True),
                              four_compartments(dist_kw=MODEL_VALUES, shared_params=True))
    assert shared.parameters == default.parameters == equal.parameters


def test_factors_count_as_one_when_nobody_gives_them():
    p = four_compartments(scale_factor=None, spine_factor=None).parameters
    assert_quantity_close(p['C_dist'], np.pi * 100*um * 0.5*um * 1*uF/cm**2)


# --------------------------------------------------------------------------- #
# add_params only adds parameters
# --------------------------------------------------------------------------- #
def pair_with_mechanisms():
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    dend.synapse('AMPA', tag='x', g=1*nS, t_decay=2*ms)
    dend.synapse('GABA_B', tag='x', g=1*nS, t_rise=40*ms, t_decay=200*ms, t_decay_slow=750*ms)
    dend.noise(sigma=5*pA)
    dend.dspikes('Na', g_rise=30*nS, g_fall=15*nS, **DSPIKE_CONFIG)
    return soma, dend


@pytest.mark.parametrize('name, place', [
    ('EL_dend', 'v_rest'), ('C_dend', 'cm_abs'), ('gL_dend', 'gl_abs'),
    ('g_AMPA_x_dend', r'synapse\(\)'), ('t_AMPA_decay_x_dend', r'synapse\(\)'),
    ('frac_GABA_B_x_dend', r'synapse\(\)'), ('tau_noise_dend', r'noise\(\)'),
    ('Vth_Na_dend', r'dspikes\(\)'), ('g_rise_max_Na_dend', r'dspikes\(\)'),
    ('E_rise_Na', r'dspikes\(\)'), ('g_soma_dend', 'connections of the NeuronModel')])
def test_add_params_rejects_values_that_are_set_elsewhere(name, place):
    soma, dend = pair_with_mechanisms()
    model = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)
    before = model.parameters
    message = f"add_params cannot set '{name}'. Set it with .*{place}"
    with pytest.raises(ValueError, match=message):
        model.add_params({'foo': 1*mV, name: 1*mV})
    assert model.parameters == before                   # 'foo' was not added either
    if name != 'g_soma_dend':                           # not connected yet
        with pytest.raises(ValueError, match=message):
            dend.add_params({name: 1*mV})


def test_a_value_added_with_add_params_cannot_be_set_again():
    """The other order: add_params first, then the method with the argument."""
    def dend(**params):
        d = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
        d.add_params(params)
        return d

    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    calls = {
        'g_AMPA_x_dend': lambda d: d.synapse('AMPA', tag='x', g=1*nS, t_decay=2*ms),
        'tau_noise_dend': lambda d: d.noise(),
        'Vth_Na_dend': lambda d: d.dspikes('Na', threshold=-35*mV),
        'g_soma_dend': lambda d: d.connect(soma, g=15*nS)}
    for name, call in calls.items():
        d = dend(**{name: 1*nS})
        before = (d.equations, d.parameters, soma.equations)
        with pytest.raises(ValueError, match=f"'{name}' was already added with add_params"):
            call(d)
        assert (d.equations, d.parameters, soma.equations) == before


@pytest.mark.parametrize('level', ['compartment', 'model'])
def test_config_dspikes_after_add_params_raises_and_changes_nothing(level):
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dends = [Dendrite(name, cm_abs=50*pF, gl_abs=2.5*nS) for name in ('d1', 'd2')]
    for d in dends:
        d.dspikes('Na', g_rise=30*nS, g_fall=15*nS)
    if level == 'compartment':
        dends[1].add_params({'Vth_Na_d2': -30*mV})      # not given to dspikes
    model = NeuronModel([(soma, d, 15*nS) for d in dends], v_rest=-60*mV)
    if level == 'model':
        model.add_params({'Vth_Na_d2': -30*mV})
    before = model.parameters
    with pytest.raises(ValueError, match="'Vth_Na_d2' was already added"):
        model.config_dspikes('Na', threshold=-35*mV)
    assert model.parameters == before


def test_shared_parameters_are_set_on_the_model():
    soma, dend = pair_with_mechanisms()
    for name in ('E_AMPA', 'E_NMDA', 'E_GABA_A', 'Mg_con'):
        with pytest.raises(ValueError, match=f"'{name}' is shared by all compartments"):
            dend.add_params({name: -5*mV})
    model = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)
    model.add_params({'E_AMPA': -5*mV})
    group = model.make_neurongroup(1)
    group.s_AMPA_x_dend = 1
    assert_quantity_close(group.I_AMPA_x_dend[0], 1*nS * (-5*mV - -60*mV))


@pytest.mark.parametrize('first', ['add_params', 'synapse'])
def test_add_params_can_change_the_synaptic_weight(first):
    """No argument sets the weight, so add_params does, in any order."""
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    if first == 'add_params':
        dend.add_params({'w_AMPA_x_dend': 2.0})
    dend.synapse('AMPA', tag='x', g=1*nS, t_decay=2*ms)
    if first == 'synapse':
        dend.add_params({'w_AMPA_x_dend': 2.0})
    assert dend.parameters['w_AMPA_x_dend'] == 2.0


def test_the_same_custom_name_in_a_compartment_and_the_model():
    soma = Soma('soma', model='adaptiveIF', cm_abs=200*pF, gl_abs=10*nS)
    soma.add_params({'tauw_soma': 100*ms})
    model = NeuronModel([(soma, Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS), 15*nS)],
                        v_rest=-60*mV)
    with pytest.raises(ValueError, match="'tauw_soma' was already added to 'soma'"):
        model.add_params({'tauw_soma': 50*ms})
    model.add_params({'tauw_soma': 100*ms})              # the same value is harmless
    assert model.parameters['tauw_soma'] == 100*ms


def test_e_gaba_is_free_for_custom_synapses():
    """E_GABA (the reversal potential of Dendrify 2) is an ordinary custom name:
    it does not affect the GABA_A synapses."""
    soma, dend = pair_with_mechanisms()
    dend.synapse('GABA_A', tag='x', g=1*nS, t_decay=6*ms)
    dend.replace_equations('= I_ext_dend', '= I_ext_dend + I_custom')
    dend.add_equations('I_custom = 1*nS * (E_GABA - V_dend)  :amp')
    model = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)
    model.add_params({'E_GABA': -75*mV})
    group = model.make_neurongroup(1)
    group.s_GABA_A_x_dend = 1
    assert_quantity_close(group.I_custom[0], 1*nS * (-75*mV - -60*mV))
    assert_quantity_close(group.I_GABA_A_x_dend[0], 1*nS * (-80*mV - -60*mV))


def test_config_dspikes_settles_different_reversals_of_the_same_dspike():
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dends = [Dendrite(name, cm_abs=50*pF, gl_abs=2.5*nS) for name in ('d1', 'd2')]
    for d, reversal in zip(dends, (70*mV, 50*mV)):
        d.dspikes('Na', reversal_rise=reversal)
    model = NeuronModel([(soma, d, 15*nS) for d in dends], v_rest=-60*mV)
    with pytest.raises(ValueError, match=r"'E_rise_Na' .* with NeuronModel.config_dspikes\.$"):
        model.parameters
    model.config_dspikes('Na', reversal_rise=60*mV)
    assert model.parameters['E_rise_Na'] == 60*mV


# --------------------------------------------------------------------------- #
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


def test_config_dspikes_changes_only_dendrites_with_that_type():
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    na1, na2, ca = (Dendrite(name, cm_abs=50*pF, gl_abs=2.5*nS) for name in ('na1', 'na2', 'ca'))
    for dend in (na1, na2):
        dend.dspikes('Na', g_rise=30*nS, g_fall=15*nS)
    ca.dspikes('Ca', g_rise=5*nS, g_fall=5*nS, threshold=-20*mV)
    model = NeuronModel([(soma, na1, 15*nS), (soma, na2, 15*nS), (soma, ca, 15*nS)],
                        v_rest=-60*mV)
    model.config_dspikes('Na', threshold=-35*mV)
    p = model.parameters
    assert p['Vth_Na_na1'] == p['Vth_Na_na2'] == -35*mV
    assert p['Vth_Ca_ca'] == -20*mV


@pytest.mark.parametrize('dspikes, available', [(True, 'Na'), (False, 'none')])
def test_config_dspikes_with_an_unknown_name_raises(dspikes, available):
    model = two_comp(dspikes=dspikes)
    before = dict(model.parameters)
    with pytest.raises(ValueError,
                       match=rf"^Unknown dSpike name 'Nq'\. Available names: {available}\.$"):
        model.config_dspikes('Nq', threshold=-30*mV)
    assert model.parameters.keys() == before.keys()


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


def test_init_events_false_leaves_the_dspike_actions_to_the_user():
    """Without init_events, dSpike events fire but open no conductance. Adding
    the actions by hand gives the same model as the default."""
    traces = {}
    for setup in ('default', 'no actions', 'actions by hand'):
        b.start_scope()
        model = two_comp(dspikes=True)
        g = model.make_neurongroup(1, init_events=(setup == 'default'))
        if setup == 'actions by hand':
            for event, action in model.event_actions.items():
                g.run_on_event(event, action)
        M = b.StateMonitor(g, 'g_rise_Na_dend', record=0)
        E = b.EventMonitor(g, 'spike_Na_dend')
        g.I_ext_dend = 3*nA
        b.Network(g, M, E).run(20*ms)
        assert E.num_events > 0, setup
        traces[setup] = M.g_rise_Na_dend[0][:]
    assert np.max(traces['no actions']) == 0
    assert np.max(traces['default']) > 0
    np.testing.assert_array_equal(traces['actions by hand'], traces['default'])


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


def test_second_reset_uses_the_dt_of_a_given_clock():
    clock = b.Clock(dt=0.05*ms)       # 0.85 ms is 17 steps, one more than spike_width
    group = two_comp().make_neurongroup(1, **{**SECOND_RESET, 'refractory': 0.85*ms},
                                        clock=clock)
    b.Network(group).run(1*ms)


def test_second_reset_parameter_name_is_reserved():
    model = two_comp()
    model.add_params({'spike_width_second_reset': 1*ms})
    with pytest.raises(ValueError, match='reserved'):
        model.make_neurongroup(1, **SECOND_RESET)


# --------------------------------------------------------------------------- #
# The user's own custom events
# --------------------------------------------------------------------------- #
def run_with_own_events(events):
    """A model with dSpikes, a second reset and, if given, events of the user."""
    b.start_scope()
    model = two_comp(dspikes=True)
    model.add_equations('counter : 1')
    model.add_params({'V_high': -20*mV})
    g = model.make_neurongroup(1, events=events, **SECOND_RESET)
    for name in events or {}:
        g.run_on_event(name, 'counter += 1')
    V = b.StateMonitor(g, ['V_soma', 'V_dend'], record=0, when='before_thresholds')
    monitors = {name: b.EventMonitor(g, name) for name in g.events}
    g.I_ext_dend = 1*nA
    b.Network(g, V, *monitors.values()).run(100*ms)
    return g, V, {name: M.num_events for name, M in monitors.items()}


def test_own_events_work_next_to_dspikes_and_second_reset():
    g, V, counts = run_with_own_events({'high': 'V_dend > V_high'})
    assert g.events.keys() == {'spike', 'second_reset', 'spike_Na_dend', 'high'}
    # one event for every step in which the condition is true
    steps = V.V_dend[0] > -20*mV
    assert 0 < counts['high'] == np.sum(steps) < len(steps)
    assert g.counter[0] == counts['high']


def test_own_events_do_not_change_the_rest_of_the_model():
    _, V, counts = run_with_own_events({'high': 'V_dend > V_high'})
    _, V_ref, counts_ref = run_with_own_events(None)
    assert min(counts_ref.values()) > 0
    assert counts_ref == {name: n for name, n in counts.items() if name != 'high'}
    np.testing.assert_array_equal(V.V_soma, V_ref.V_soma)
    np.testing.assert_array_equal(V.V_dend, V_ref.V_dend)


def test_own_events_in_a_model_without_dspikes():
    g = two_comp().make_neurongroup(1, events={'high': 'V_dend > -20*mV'})
    assert g.events == {'high': 'V_dend > -20*mV'}


@pytest.mark.parametrize('name', ['spike_Na_dend', 'second_reset', 'spike'])
def test_own_events_cannot_replace_existing_events(name):
    model = two_comp(dspikes=True)
    with pytest.raises(ValueError, match=f"event name '{name}' is already used"):
        model.make_neurongroup(1, events={name: 'V_dend > 0*mV'}, **SECOND_RESET)


@pytest.mark.parametrize('name, method', [('namespace', 'add_params'),
                                          ('model', 'add_equations')])
def test_make_neurongroup_points_to_the_methods_of_the_model(name, method):
    with pytest.raises(TypeError, match=rf"does not accept '{name}'\. Use NeuronModel\.{method} "):
        two_comp().make_neurongroup(1, **{name: {}})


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
# Names shared by several compartments
# --------------------------------------------------------------------------- #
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
