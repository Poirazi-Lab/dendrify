"""Compartment, Soma and Dendrite: generated equations, parameters, errors."""
import numpy as np
import pytest
from brian2 import Equations
from brian2.units import mV, ms, nS, pA, pF, um

from helpers import assert_quantity_close

from dendrify import Compartment, Dendrite, Soma
from dendrify.utils import DimensionlessCompartmentError, DuplicateEquationsError

from dendrify.equations import MEMBRANE_MODELS  # noqa: E402


def comp(cls=Soma, name='soma', **kw):
    return cls(name, cm_abs=100*pF, gl_abs=10*nS, v_rest=-65*mV, **kw)


def i_line(c):
    """The line that sums all currents of a compartment."""
    return next(line for line in c.equations.splitlines()
                if line.startswith(f'I_{c.name} ='))


# --------------------------------------------------------------------------- #
# Membrane models
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize('model', MEMBRANE_MODELS)
def test_membrane_model_equations_parse(model):
    Equations(comp(model=model).equations)


@pytest.mark.parametrize('model', MEMBRANE_MODELS)
def test_membrane_model_identifiers_are_suffixed(model):
    c = comp(model=model)
    eqs = Equations(c.equations)
    external = eqs.identifiers - {'mV', 'exp', 'abs'}
    for name in eqs.names | external:
        assert name.endswith('_soma'), name


def test_default_models_per_class():
    assert 'exp(' not in Soma('s').equations          # leakyIF
    assert Compartment('c').equations == Dendrite('c').equations  # passive


def test_unknown_model_raises():
    with pytest.raises(ValueError):
        Soma('soma', model='adEx')


def test_dimensionless_flag():
    assert comp().dimensionless
    assert not Soma('soma', length=10*um, diameter=10*um).dimensionless


# --------------------------------------------------------------------------- #
# Synapses
# --------------------------------------------------------------------------- #
def test_synapse_decay_only():
    c = comp()
    c.synapse('AMPA', tag='x', g=1*nS, t_decay=2*ms)
    Equations(c.equations)
    assert 'I_AMPA_x_soma' in i_line(c)
    assert 'ds_AMPA_x_soma/dt' in c.equations
    assert 'dx_AMPA_x_soma/dt' not in c.equations
    p = c.parameters
    assert p['g_AMPA_x_soma'] == 1*nS
    assert p['t_AMPA_decay_x_soma'] == 2*ms
    assert p['w_AMPA_x_soma'] == 1.0


@pytest.mark.parametrize('channel', ['AMPA', 'NMDA', 'GABA_A'])
def test_synapse_rise_and_decay(channel):
    c = comp()
    c.synapse(channel, tag='x', g=1*nS, t_rise=1*ms, t_decay=5*ms)
    Equations(c.equations)
    assert f'dx_{channel}_x_soma/dt' in c.equations
    assert c.parameters[f't_{channel}_rise_x_soma'] == 1*ms


def test_scale_g_normalises_peak_to_g():
    t_rise, t_decay = 1*ms, 5*ms
    factor = Compartment.g_norm_factor(t_rise, t_decay)
    # Continuous kernel of the rd model for a unit jump in s (x in units of 1).
    t = np.linspace(0, 50e-3, 500001)  # seconds, plain floats
    tr, td = float(t_rise), float(t_decay)
    x = (tr * td / (td - tr)) * (np.exp(-t / td) - np.exp(-t / tr)) / float(ms)
    assert np.max(x) * factor == pytest.approx(1.0, rel=1e-6)
    c = comp()
    c.synapse('AMPA', tag='x', g=2*nS, t_rise=t_rise, t_decay=t_decay, scale_g=True)
    assert_quantity_close(c.parameters['g_AMPA_x_soma'], 2*nS * factor)


def test_duplicate_synapse_raises():
    c = comp()
    c.synapse('AMPA', tag='x', g=1*nS, t_decay=2*ms)
    with pytest.raises(DuplicateEquationsError):
        c.synapse('AMPA', tag='x', g=1*nS, t_decay=2*ms)


def test_same_channel_different_tags():
    c = comp()
    c.synapse('AMPA', tag='x', g=1*nS, t_decay=2*ms)
    c.synapse('AMPA', tag='y', g=2*nS, t_decay=2*ms)
    assert 'I_AMPA_x_soma' in i_line(c) and 'I_AMPA_y_soma' in i_line(c)


def test_unknown_channel_raises_value_error():
    with pytest.raises(ValueError):
        comp().synapse('AMPAR', tag='x', g=1*nS, t_decay=2*ms)


def test_zero_conductance_is_kept():
    c = comp()
    c.synapse('AMPA', tag='x', g=0*nS, t_decay=2*ms)
    assert c.parameters['g_AMPA_x_soma'] == 0*nS


# --------------------------------------------------------------------------- #
# Noise
# --------------------------------------------------------------------------- #
def test_noise_equations_and_parameters():
    c = comp()
    c.noise(tau=5*ms, sigma=3*pA, mean=1*pA)
    Equations(c.equations)
    assert 'I_noise_soma' in i_line(c)
    p = c.parameters
    assert (p['tau_noise_soma'], p['sigma_noise_soma'], p['mean_noise_soma']) == (5*ms, 3*pA, 1*pA)


def test_noise_defaults():
    c = comp()
    c.noise()
    assert c.parameters['tau_noise_soma'] == 20*ms
    assert c.parameters['sigma_noise_soma'] == 1*pA
    assert c.parameters['mean_noise_soma'] == 0*pA


def test_duplicate_noise_raises():
    c = comp()
    c.noise()
    with pytest.raises(DuplicateEquationsError):
        c.noise()


# --------------------------------------------------------------------------- #
# Coupling
# --------------------------------------------------------------------------- #
def test_connect_with_explicit_conductance():
    a, b = comp(name='a'), comp(Dendrite, name='b')
    a.connect(b, g=10*nS)
    assert 'I_b_a' in i_line(a) and 'I_a_b' in i_line(b)
    assert a.parameters['g_b_a'] == 10*nS and b.parameters['g_a_b'] == 10*nS


def test_connect_same_name_raises():
    with pytest.raises(ValueError):
        comp(name='a').connect(comp(Dendrite, name='a'), g=1*nS)


def test_connect_dimensionless_needs_explicit_g():
    with pytest.raises(DimensionlessCompartmentError):
        comp(name='a').connect(comp(Dendrite, name='b'))


def geometric(cls, name, **kw):
    from brian2.units import cm, ohm, uF, uS
    return cls(name, length=100*um, diameter=1*um, cm=1*uF/cm**2,
               gl=50*uS/cm**2, r_axial=150*ohm*cm, v_rest=-65*mV, **kw)


def test_connect_cylinder_of_named_compartment():
    a, b = geometric(Soma, 'a'), geometric(Dendrite, 'b')
    a.connect(b, g='cylinder_b')
    assert_quantity_close(a.parameters['g_b_a'], b._ephys_object.g_cylinder)


def test_connect_cylinder_name_with_underscore():
    a, b = geometric(Soma, 'soma'), geometric(Dendrite, 'apical_1')
    a.connect(b, g='cylinder_apical_1')
    assert_quantity_close(a.parameters['g_apical_1_soma'], b._ephys_object.g_cylinder)


def test_connect_invalid_string_raises_without_side_effects():
    a, b = geometric(Soma, 'a'), geometric(Dendrite, 'b')
    before = a.equations
    with pytest.raises(ValueError):
        a.connect(b, g='half_cylinder')
    assert a.equations == before


# --------------------------------------------------------------------------- #
# Dendritic spikes
# --------------------------------------------------------------------------- #
def test_dspikes_creates_event_action_and_parameters():
    d = comp(Dendrite, name='dend')
    d.dspikes('Na', threshold=-35*mV, g_rise=30*nS, g_fall=15*nS,
              duration_rise=1.2*ms, duration_fall=2.4*ms, offset_fall=0.2*ms,
              refractory=5*ms, reversal_rise='E_Na', reversal_fall='E_K')
    Equations(d.equations)
    assert d.event_names == ['spike_Na_dend']
    assert 'I_rise_Na_dend' in i_line(d) and 'I_fall_Na_dend' in i_line(d)
    p = d.parameters
    assert p['Vth_Na_dend'] == -35*mV
    assert p['g_rise_max_Na_dend'] == 30*nS
    assert p['E_rise_Na'] == d.parameters['E_Na']
    assert p['E_fall_Na'] == d.parameters['E_K']


def test_duplicate_dspike_raises():
    d = comp(Dendrite, name='dend')
    d.dspikes('Na', g_rise=1*nS, g_fall=1*nS)
    with pytest.raises(DuplicateEquationsError):
        d.dspikes('Na', g_rise=1*nS, g_fall=1*nS)


@pytest.mark.parametrize('bad, name', [({'duration_rise': 1*mV}, 'duration_rise'),
                                       ({'refractory': 5*nS}, 'refractory'),
                                       ({'reversal_fall': 5*ms}, 'reversal_fall'),
                                       ({'g_fall': 5*mV}, 'g_fall')])
def test_dspikes_with_a_bad_argument_changes_nothing(bad, name):
    d = comp(Dendrite, name='dend')
    before = (d.equations, d.events, d._event_actions, d.parameters)
    with pytest.raises(ValueError, match=f"'{name}'"):
        d.dspikes('Na', **{'g_rise': 30*nS, 'g_fall': 15*nS, **bad})
    assert (d.equations, d.events, d._event_actions, d.parameters) == before
    d.dspikes('Na', g_rise=30*nS, g_fall=15*nS)        # the corrected call works
    assert d.event_names == ['spike_Na_dend']


def test_invalid_reversal_name_raises():
    with pytest.raises(ValueError):
        comp(Dendrite, name='dend').dspikes('Na', reversal_rise='E_Xx')


# --------------------------------------------------------------------------- #
# Customisation
# --------------------------------------------------------------------------- #
def test_add_and_replace_equations():
    c = comp()
    c.add_equations('dz_soma/dt = -z_soma/(10*ms) : 1')
    assert 'dz_soma/dt' in c.equations
    c.replace_equations('-z_soma/(10*ms)', '-z_soma/(20*ms)')
    assert '(20*ms)' in c.equations


def test_add_params():
    c = comp()
    c.add_params({'foo_soma': 3*mV})
    assert c.parameters['foo_soma'] == 3*mV


def test_cadif_soma_in_a_compartmental_model():
    """cadIF names carry the compartment suffix, so they cannot clash with
    the names of other compartments."""
    import brian2 as b
    from dendrify import NeuronModel
    soma = Soma('soma', model='cadIF', cm_abs=150*pF, gl_abs=15*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=5*nS)
    assert soma.parameters['gamma_A_soma'] == 1/mV      # default steepness
    m = NeuronModel([(soma, dend, 10*nS)], v_rest=-65*mV)
    m.add_params({'EA_soma': -70*mV, 'gAmax_soma': 1*nS, 'tauA_soma': 100*ms})
    g = m.make_neurongroup(1, method='euler')
    b.Network(g).run(1*ms)


def test_cadex_soma_in_a_compartmental_model():
    import brian2 as b
    from dendrify import NeuronModel
    soma = Soma('soma', model='cadex', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    m = NeuronModel([(soma, dend, 10*nS)], v_rest=-70*mV)
    m.add_params({f'{k}_soma': v for k, v in
                  {'Vth': -50*mV, 'DeltaT': 2*mV, 'tauA': 200*ms, 'gAmax': 10*nS,
                   'DeltaA': 5*mV, 'EA': -70*mV, 'VA': -40*mV}.items()})
    g = m.make_neurongroup(1, method='euler')
    b.Network(g).run(1*ms)


@pytest.mark.parametrize('model', [m for m in MEMBRANE_MODELS if m != 'passive'])
def test_dendrite_rejects_somatic_models(model):
    with pytest.raises(ValueError, match="Dendrites cannot accept somatic models"):
        Dendrite('dend', model=model)
    with pytest.raises(ValueError, match=f"'{model}' was given for 'dend'"):
        Dendrite('dend', model)                     # also when given by position


def test_dendrite_accepts_model_passive():
    explicit = Dendrite('dend', model='passive', cm_abs=50*pF, gl_abs=2.5*nS)
    default = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    assert explicit.equations == default.equations
