"""PointNeuronModel: equations, parameters and NeuronGroup creation."""
import pytest
from brian2 import Equations
from brian2.units import mV, ms, nS, pA, pF

from dendrify import PointNeuronModel
from dendrify.utils import DuplicateEquationsError

from dendrify.equations import MEMBRANE_MODELS as MODELS  # noqa: E402


def point(model='leakyIF'):
    return PointNeuronModel(model=model, cm_abs=100*pF, gl_abs=10*nS, v_rest=-65*mV)


@pytest.mark.parametrize('model', MODELS)
def test_models_parse(model):
    Equations(point(model).equations)


def test_unknown_model_raises():
    with pytest.raises(ValueError):
        PointNeuronModel(model='adEx')


def test_parameters():
    p = point().parameters
    assert p['C'] == 100*pF and p['gL'] == 10*nS and p['EL'] == -65*mV


def test_synapses_and_noise():
    m = point()
    m.synapse('AMPA', tag='x', g=1*nS, t_decay=2*ms)
    m.synapse('NMDA', tag='x', g=1*nS, t_rise=2*ms, t_decay=50*ms, scale_g=True)
    m.noise(sigma=5*pA)
    Equations(m.equations)
    i_line = next(line for line in m.equations.splitlines() if line.startswith('I ='))
    for current in ['I_AMPA_x', 'I_NMDA_x', 'I_noise']:
        assert current in i_line
    with pytest.raises(DuplicateEquationsError):
        m.synapse('AMPA', tag='x', g=1*nS, t_decay=2*ms)
    with pytest.raises(DuplicateEquationsError):
        m.noise()


def test_add_params_and_equations():
    m = point()
    m.add_params({'Vth': -50*mV})
    m.add_equations('dz/dt = -z/(10*ms) : 1')
    assert m.parameters['Vth'] == -50*mV
    assert 'dz/dt' in m.equations


def test_add_params_changes_shared_parameters():
    m = point()
    m.add_params({'E_GABA_A': -70*mV})
    assert m.parameters['E_GABA_A'] == -70*mV


@pytest.mark.parametrize('name, place', [('EL', 'v_rest'), ('C', 'cm_abs'), ('gL', 'gl_abs'),
                                         ('g_AMPA_x', r'synapse\(\)'),
                                         ('sigma_noise', r'noise\(\)')])
def test_add_params_rejects_values_that_are_set_elsewhere(name, place):
    m = point()
    m.synapse('AMPA', tag='x', g=1*nS, t_decay=2*ms)
    m.noise()
    before = m.parameters
    with pytest.raises(ValueError, match=f"add_params cannot set '{name}'. Set it with .*{place}"):
        m.add_params({name: 1*mV})
    assert m.parameters == before


def test_make_neurongroup_sets_resting_potential():
    g = point().make_neurongroup(4, method='euler')
    assert all(g.V == -65*mV)


def test_make_neurongroup_accepts_own_events():
    g = point().make_neurongroup(1, method='euler', events={'high': 'V > -50*mV'})
    assert g.events == {'high': 'V > -50*mV'}


@pytest.mark.parametrize('name, method', [('namespace', 'add_params'),
                                          ('model', 'add_equations')])
def test_make_neurongroup_points_to_the_methods_of_the_model(name, method):
    with pytest.raises(TypeError,
                       match=rf"does not accept '{name}'\. Use PointNeuronModel\.{method} "):
        point().make_neurongroup(1, **{name: {}})


def test_replace_equations_covers_model_and_added_equations(caplog):
    import logging
    m = point('cadex')
    m.replace_equations(':volt', ':volt (unless refractory)')
    assert ':volt (unless refractory)' in m.equations
    m.add_equations('dz/dt = -z/(10*ms) : 1')
    m.replace_equations('(10*ms)', '(20*ms)')
    assert 'dz/dt = -z/(20*ms)' in m.equations
    with caplog.at_level(logging.WARNING):
        m.replace_equations('not there', 'x')
        m.add_equations('dz/dt = -z/(20*ms) : 1')      # already present
    assert len(caplog.records) == 2
