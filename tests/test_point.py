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


@pytest.mark.parametrize('key,value', [('E_GABA_A', -70*mV), ('EL', -50*mV)])
def test_add_params_override_defaults(key, value):
    m = point()
    m.add_params({key: value})
    assert m.parameters[key] == value


def test_make_neurongroup_sets_resting_potential():
    g = point().make_neurongroup(4, method='euler')
    assert all(g.V == -65*mV)


def test_explicit_value_overrides_derived_with_warning(caplog):
    import logging
    m = point()
    m.add_params({'EL': -50*mV})           # v_rest gives EL = -65 mV
    with caplog.at_level(logging.WARNING):
        m.make_neurongroup(1, method='euler')
    assert "'EL'" in caplog.text and 'overrides' in caplog.text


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
