"""PointNeuronModel: equations, parameters and NeuronGroup creation."""
import pytest
from brian2 import Equations
from brian2.units import mV, ms, nS, pA, pF

from dendrify import PointNeuronModel
from dendrify.utils import DuplicateEquationsError

MODELS = ['passive', 'leakyIF', 'adaptiveIF', 'adex', 'cadIF']


def point(model='leakyIF'):
    return PointNeuronModel(model=model, cm_abs=100*pF, gl_abs=10*nS, v_rest=-65*mV)


@pytest.mark.parametrize('model', MODELS)
def test_models_parse(model):
    Equations(point(model).equations)


@pytest.mark.xfail(reason="A10: unknown model silently falls back to 'passive'")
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


@pytest.mark.xfail(reason="A5: defaults and derived values override add_params")
@pytest.mark.parametrize('key,value', [('E_GABA', -70*mV), ('EL', -50*mV)])
def test_add_params_override_defaults(key, value):
    m = point()
    m.add_params({key: value})
    assert m.parameters[key] == value


def test_make_neurongroup_sets_resting_potential():
    g = point().make_neurongroup(4, method='euler')
    assert all(g.V == -65*mV)
