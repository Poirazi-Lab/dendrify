"""Canonical models for the golden-master (regression) tests.

Each case is a shortened, deterministic version of one or more examples in
``examples_new/``. A case returns a dict with:

- ``models``: name -> description of a Dendrify model (equations, parameters,
  events and event actions), so any change in the generated Brian2 code shows up.
- ``arrays``: name -> reader of a numpy array (SI units, units stripped) with
  simulation output: voltages, currents, spike indices and spike times.
  ``run_case`` calls the readers after the run, because C++ standalone fills
  the monitors only when it has built and run the project.

``test_regression.py`` compares these against reference files in
``tests/data/golden``, and ``test_backends.py`` runs them with Cython and
C++ standalone. Regenerate the references (only for a deliberate, agreed
change) with ``pytest tests/test_regression.py --update-golden``.
"""
import numpy as np
from brian2 import (Network, PoissonGroup, SpikeGeneratorGroup, SpikeMonitor,
                    StateMonitor, Synapses, TimedArray, seed)
from brian2.units import (Hz, cm, mV, ms, nA, nS, ohm, pA, pF, uF, um, uS)
from brian2.units.fundamentalunits import Quantity, get_dimensions

from dendrify import Dendrite, NeuronModel, PointNeuronModel, Soma


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def serialize_value(value):
    """JSON-friendly representation of a parameter value (SI value + dimension)."""
    if value is None:
        return None
    if isinstance(value, Quantity):
        arr = np.asarray(value)
        return {"value": arr.tolist(), "dim": str(get_dimensions(value))}
    if isinstance(value, (bool, int, float, np.integer, np.floating)):
        return float(value)
    return repr(value)


def describe(model):
    """Everything Dendrify generates for a model, in comparable form."""
    out = {
        "equations": model.equations,
        "parameters": {k: serialize_value(v) for k, v in model.parameters.items()},
    }
    if isinstance(model, NeuronModel):
        out["events"] = dict(model.events)
        out["event_actions"] = dict(model.event_actions)
    return out


# The readers copy (np.array(..., copy=True)): monitor arrays can be views
# into Brian-owned memory that is released once the network is
# garbage-collected.
def traces(monitor, variables, prefix=""):
    return {f"{prefix}{var}":
            lambda var=var: np.array(getattr(monitor, var), dtype=float, copy=True)
            for var in variables}


def spikes(monitor, prefix=""):
    return {f"{prefix}spike_i": lambda: np.array(monitor.i[:], dtype=np.int64, copy=True),
            f"{prefix}spike_t": lambda: np.array(monitor.t[:], dtype=float, copy=True)}


def run_case(name, after_run=None):
    """Run a case and read its monitors. ``after_run`` is called between the
    two, e.g. to build and run a C++ standalone project."""
    result = CASES[name]()
    if after_run is not None:
        after_run()
    return {"models": result["models"],
            "arrays": {key: read() for key, read in result["arrays"].items()}}


ADEX_PARAMS = {'Vth': -50.4*mV, 'DeltaT': 2*mV, 'tauw': 144*ms, 'a': 4*nS,
               'b': 0.0805*nA, 'Vr': -70.6*mV}

NA_DSPIKE_CONFIG = dict(threshold=-35*mV, duration_rise=1.2*ms,
                        duration_fall=2.4*ms, offset_fall=0.2*ms,
                        refractory=5*ms, reversal_rise='E_Na',
                        reversal_fall='E_K')


# --------------------------------------------------------------------------- #
# Point-neuron cases
# --------------------------------------------------------------------------- #
def case_point_adex():
    """examples_new/point_adex.py"""
    model = PointNeuronModel(model='adex', cm_abs=281*pF, gl_abs=30*nS,
                             v_rest=-70.6*mV)
    model.add_params(ADEX_PARAMS)
    neuron = model.make_neurongroup(N=1, threshold='V>Vth+5*DeltaT',
                                    reset='V=Vr; w+=b', method='euler')
    M = StateMonitor(neuron, ['V', 'w'], record=True)
    S = SpikeMonitor(neuron)
    net = Network(neuron, M, S)
    net.run(20*ms)
    neuron.I_ext = 1*nA
    net.run(100*ms)
    neuron.I_ext = 0*nA
    net.run(20*ms)
    return {"models": {"adex": describe(model)},
            "arrays": {**traces(M, ['V', 'w']), **spikes(S)}}


def case_point_adaptation():
    """examples_new/point_adaptation.py (adaptiveIF and cadIF)"""
    aif = PointNeuronModel(model='adaptiveIF', cm_abs=150*pF, gl_abs=15*nS,
                           v_rest=-65*mV)
    aif.add_params({'Vth': -50*mV, 'tauw': 210*ms, 'a': 0*nS, 'b': 60*pA,
                    'Vr': -60*mV})
    aif_neuron = aif.make_neurongroup(N=1, threshold='V>Vth',
                                      reset='V=Vr; w+=b', method='euler')
    cad = PointNeuronModel(model='cadIF', cm_abs=150*pF, gl_abs=15*nS,
                           v_rest=-65*mV)
    cad.add_params({'Vth': -50*mV, 'tauA': 210*ms, 'gAmax': 0*nS,
                    'delta_gA': 3*nS, 'Vr': -60*mV, 'EA': -65*mV})
    cad_neuron = cad.make_neurongroup(N=1, threshold='V>Vth',
                                      reset='V=Vr; gA+=delta_gA',
                                      method='euler')
    M1 = StateMonitor(aif_neuron, ['V', 'w'], record=True)
    M2 = StateMonitor(cad_neuron, ['V', 'gA'], record=True)
    S1, S2 = SpikeMonitor(aif_neuron), SpikeMonitor(cad_neuron)
    net = Network(aif_neuron, cad_neuron, M1, M2, S1, S2)
    aif_neuron.I_ext = 500*pA
    cad_neuron.I_ext = 500*pA
    net.run(100*ms)
    aif_neuron.I_ext = 0*pA
    cad_neuron.I_ext = 0*pA
    net.run(50*ms)
    return {"models": {"adaptiveIF": describe(aif), "cadIF": describe(cad)},
            "arrays": {**traces(M1, ['V', 'w'], 'aif_'), **spikes(S1, 'aif_'),
                       **traces(M2, ['V', 'gA'], 'cad_'), **spikes(S2, 'cad_')}}


def case_point_adex_noise():
    """examples_new/point_adex_noise.py (seeded noise, several neurons)"""
    model = PointNeuronModel(model='adex', cm_abs=281*pF, gl_abs=30*nS,
                             v_rest=-70.6*mV)
    model.add_params(ADEX_PARAMS)
    model.noise(mean=50*pA, sigma=300*pA, tau=2*ms)
    neuron = model.make_neurongroup(N=3, threshold='V>Vth+5*DeltaT',
                                    reset='V=Vr; w+=b', method='euler')
    M = StateMonitor(neuron, ['V', 'I_noise'], record=True)
    S = SpikeMonitor(neuron)
    net = Network(neuron, M, S)
    seed(1234)
    net.run(20*ms)
    neuron.I_ext = 1*nA
    net.run(100*ms)
    neuron.I_ext = 0*nA
    net.run(20*ms)
    return {"models": {"adex_noise": describe(model)},
            "arrays": {**traces(M, ['V', 'I_noise']), **spikes(S)}}


def case_point_synapses():
    """examples_new/point_adex_synapses.py (AMPA + NMDA on AdEx), smaller"""
    model = PointNeuronModel(model='adex', cm_abs=281*pF, gl_abs=30*nS,
                             v_rest=-70.6*mV)
    model.synapse('AMPA', tag='x', g=0.5*nS, t_decay=2*ms)
    model.synapse('NMDA', tag='x', g=0.5*nS, t_decay=50*ms)
    model.add_params(ADEX_PARAMS)
    neuron = model.make_neurongroup(N=20, threshold='V>Vth+5*DeltaT',
                                    reset='V=Vr; w+=b', method='euler')
    seed(1234)
    inp = PoissonGroup(200, rates=100*Hz)
    syn = Synapses(inp, neuron, on_pre='s_AMPA_x += 1; s_NMDA_x += 1')
    syn.connect(p=0.25)
    M = StateMonitor(neuron, ['V', 'I_AMPA_x', 'I_NMDA_x'], record=[0, 7])
    S = SpikeMonitor(neuron)
    net = Network(neuron, inp, syn, M, S)
    net.run(100*ms)
    return {"models": {"adex_syn": describe(model)},
            "arrays": {**traces(M, ['V', 'I_AMPA_x', 'I_NMDA_x']),
                       **spikes(S)}}


def case_point_lif_inhibition():
    """examples_new/point_lif_inhibition.py (AMPA + GABA_A, LIF), smaller"""
    seed(123)
    n_e, n_i = 70, 30
    model = PointNeuronModel(model='leakyIF', cm_abs=281*pF, gl_abs=30*nS,
                             v_rest=-70.6*mV)
    model.synapse('AMPA', tag='ext', g=2*nS, t_decay=2.5*ms)
    model.synapse('GABA_A', tag='inh', g=2*nS, t_decay=7.5*ms)
    model.add_params({'Vth': -40.4*mV, 'Vr': -65.6*mV})
    neurons = model.make_neurongroup(N=n_e+n_i, threshold='V>Vth',
                                     reset='V=Vr', method='euler')
    inh, exc = neurons[:n_i], neurons[n_i:]
    inp = PoissonGroup(200, rates=90*Hz)
    s_ext_e = Synapses(inp, exc, on_pre='s_AMPA_ext += 1')
    s_ext_e.connect(p=0.2)
    s_ext_i = Synapses(inp, inh, on_pre='s_AMPA_ext += 1')
    s_ext_i.connect(p=0.2)
    s_inh = Synapses(inh, exc, on_pre='s_GABA_A_inh += 1')
    s_inh.connect(p=0.15)
    S = SpikeMonitor(neurons)
    M = StateMonitor(neurons, ['V', 'I_GABA_A_inh'], record=[n_i, n_i + 5])
    net = Network(neurons, inp, s_ext_e, s_ext_i, s_inh, S, M)
    net.run(150*ms)
    return {"models": {"lif_syn": describe(model)},
            "arrays": {**traces(M, ['V', 'I_GABA_A_inh']), **spikes(S)}}



CADEX_PARAMS = {'Vth': -50*mV, 'DeltaT': 2*mV, 'tauA': 200*ms, 'gAmax': 10*nS,
                'delta_gA': 10*nS, 'DeltaA': 5*mV, 'EA': -70*mV, 'VA': -40*mV,
                'VD': -40*mV, 'Vr': -70*mV}


def case_point_cadex():
    """CAdEx with free and clamped V during refractoriness (the model of the
    former examples_new/point_cadex.py)"""
    models, arrays = {}, {}
    groups = []
    for label, clamp in (('free', False), ('clamped', True)):
        model = PointNeuronModel(model='cadex', cm_abs=200*pF, gl_abs=10*nS,
                                 v_rest=-70*mV)
        if clamp:
            model.replace_equations(':volt', ':volt (unless refractory)')
        model.add_params(CADEX_PARAMS)
        neuron = model.make_neurongroup(N=1, threshold='V>VD',
                                        reset='V=Vr; gA+=delta_gA',
                                        refractory=5*ms, method='euler')
        M = StateMonitor(neuron, ['V', 'gA'], record=True)
        S = SpikeMonitor(neuron)
        models[label] = describe(model)
        groups.append((label, neuron, M, S))
    net = Network(*[obj for _, *objs in groups for obj in objs])
    net.run(20*ms)
    for _, neuron, _, _ in groups:
        neuron.I_ext = 1.2*nA
    net.run(300*ms)
    for _, neuron, _, _ in groups:
        neuron.I_ext = 0*nA
    net.run(100*ms)
    for label, _, M, S in groups:
        arrays.update({**traces(M, ['V', 'gA'], f'{label}_'), **spikes(S, f'{label}_')})
    return {"models": models, "arrays": arrays}

# --------------------------------------------------------------------------- #
# Multi-compartment cases
# --------------------------------------------------------------------------- #
def case_syn_kernels():
    """examples_new/syn_ampa.py, syn_gaba.py, syn_nmda.py combined"""
    soma = Soma('soma', cm_abs=100*pF, gl_abs=10*nS)
    dend1 = Dendrite('dend1', cm_abs=50*pF, gl_abs=5*nS)
    dend2 = Dendrite('dend2', cm_abs=50*pF, gl_abs=5*nS)
    dend3 = Dendrite('dend3', cm_abs=50*pF, gl_abs=5*nS)
    dend1.synapse('AMPA', tag='slow', g=1*nS, t_rise=2*ms, t_decay=5*ms)
    dend1.synapse('GABA_A', tag='fast', g=1*nS, t_decay=8*ms)
    dend2.synapse('AMPA', tag='fast', g=1*nS, t_decay=5*ms)
    dend2.synapse('GABA_A', tag='slow', g=1*nS, t_rise=1*ms, t_decay=10*ms,
                  scale_g=True)
    dend3.synapse('NMDA', tag='foo', g=2*nS, t_rise=10*ms, t_decay=60*ms,
                  scale_g=True)
    dend3.synapse('NMDA', tag='bar', g=2*nS, t_decay=60*ms)
    model = NeuronModel([(soma, dend1, 10*nS), (dend1, dend2, 10*nS),
                         (soma, dend3, 10*nS)], v_rest=-60*mV)
    neurons = model.make_neurongroup(2, method='euler')
    gen = SpikeGeneratorGroup(6, list(range(6)), [10, 20, 30, 40, 50, 60]*ms)
    targets = ['s_AMPA_slow_dend1', 's_GABA_A_fast_dend1', 's_AMPA_fast_dend2',
               's_GABA_A_slow_dend2', 's_NMDA_foo_dend3', 's_NMDA_bar_dend3']
    syns = []
    for i, var in enumerate(targets):
        syn = Synapses(gen, neurons, on_pre=f'{var} += 1')
        syn.connect(i=i, j=[0, 1])
        syns.append(syn)
    variables = ['V_soma', 'V_dend1', 'V_dend2', 'V_dend3',
                 'I_AMPA_slow_dend1', 'I_GABA_A_fast_dend1', 'I_AMPA_fast_dend2',
                 'I_GABA_A_slow_dend2', 'I_NMDA_foo_dend3', 'I_NMDA_bar_dend3']
    M = StateMonitor(neurons, variables, record=True)
    net = Network(neurons, gen, *syns, M)
    neurons.I_ext_dend3[1] = 150*pA  # depolarized dendrite: relieves Mg block
    net.run(120*ms)
    return {"models": {"syn": describe(model)},
            "arrays": traces(M, variables)}


def case_dspike_single():
    """examples_new/comp_understanding.py"""
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    dend.dspikes('Na', g_rise=30*nS, g_fall=15*nS)
    model = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)
    model.config_dspikes('Na', threshold=-35*mV, duration_rise=1.2*ms,
                         duration_fall=2.4*ms, offset_fall=0.5*ms,
                         refractory=5*ms, reversal_rise='E_Na',
                         reversal_fall='E_K')
    neuron = model.make_neurongroup(1, method='euler')
    variables = ['V_soma', 'V_dend', 'g_rise_Na_dend', 'g_fall_Na_dend']
    M = StateMonitor(neuron, variables, record=True)
    net = Network(neuron, M)
    net.run(10*ms)
    neuron.I_ext_dend = 213*pA
    net.run(150*ms)
    neuron.I_ext_dend = 0*pA
    net.run(40*ms)
    return {"models": {"dspike": describe(model)},
            "arrays": traces(M, variables)}


def case_dspike_amplification():
    """examples_new/comp_amplification.py (active model, second reset)"""
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    dend.synapse('AMPA', tag='x', g=3*nS, t_decay=2*ms)
    dend.synapse('NMDA', tag='x', g=3*nS, t_decay=60*ms)
    dend.dspikes('Na', g_rise=30*nS, g_fall=14*nS)
    model = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)
    model.config_dspikes('Na', **NA_DSPIKE_CONFIG)
    neuron = model.make_neurongroup(
        1, method='euler', threshold='V_soma > -40*mV',
        reset='V_soma = 40*mV', second_reset='V_soma=-50*mV',
        spike_width=0.8*ms, refractory=4*ms)
    seed(123)
    inp = PoissonGroup(5, rates=20*Hz)
    syn = Synapses(inp, neuron, on_pre='s_AMPA_x_dend += 1; s_NMDA_x_dend += 1')
    syn.connect(p=1)
    M = StateMonitor(neuron, ['V_soma', 'V_dend'], record=True)
    S = SpikeMonitor(neuron)
    net = Network(neuron, inp, syn, M, S)
    net.run(300*ms)
    return {"models": {"amplification": describe(model)},
            "arrays": {**traces(M, ['V_soma', 'V_dend']), **spikes(S)}}


def build_backprop_model():
    """Model of examples_new/comp_backprop.py."""
    soma = Soma('soma', model='leakyIF', length=25*um, diameter=25*um)
    trunk = Dendrite('trunk', length=100*um, diameter=2.5*um)
    prox = Dendrite('prox', length=100*um, diameter=1*um)
    dist = Dendrite('dist', length=100*um, diameter=0.5*um)
    trunk.dspikes('Na', g_rise=22*nS, g_fall=14*nS)
    prox.dspikes('Na', g_rise=9*nS, g_fall=5.7*nS)
    dist.dspikes('Na', g_rise=3.7*nS, g_fall=2.4*nS)
    model = NeuronModel([(soma, trunk, 15*nS), (trunk, prox, 6*nS),
                         (prox, dist, 2*nS)],
                        cm=1*uF/(cm**2), gl=40*uS/(cm**2), v_rest=-65*mV,
                        r_axial=150*ohm*cm, scale_factor=2.8, spine_factor=1.5)
    model.config_dspikes('Na', **NA_DSPIKE_CONFIG)
    neuron = model.make_neurongroup(
        1, method='euler', threshold='V_soma > -40*mV',
        reset='V_soma = 40*mV', second_reset='V_soma=-55*mV',
        spike_width=0.8*ms, refractory=4*ms)
    return model, neuron


def case_backprop():
    """examples_new/comp_backprop.py (physical dimensions, second reset)"""
    model, neuron = build_backprop_model()
    variables = ['V_soma', 'V_trunk', 'V_prox', 'V_dist']
    M = StateMonitor(neuron, variables, record=True)
    S = SpikeMonitor(neuron)
    net = Network(neuron, M, S)
    net.run(10*ms)
    neuron.I_ext_soma = 115*pA
    net.run(60*ms)
    neuron.I_ext_soma = 0*pA
    net.run(20*ms)
    return {"models": {"backprop": describe(model)},
            "arrays": {**traces(M, variables), **spikes(S)}}


def case_network():
    """examples_new/comp_network.py (recurrent network, active dendrites)"""
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    dend.synapse('AMPA', tag='external', g=1*nS, t_decay=5*ms)
    dend.synapse('AMPA', tag='recurrent', g=1*nS, t_decay=5*ms)
    dend.dspikes('Na', g_rise=30*nS, g_fall=14*nS)
    model = NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)
    model.config_dspikes('Na', **NA_DSPIKE_CONFIG)
    n = 40
    neurons = model.make_neurongroup(
        n, method='euler', threshold='V_soma > -40*mV',
        reset='V_soma = 40*mV', second_reset='V_soma=-50*mV',
        spike_width=0.8*ms, refractory=4*ms)
    seed(123)
    stimulus = TimedArray(np.tile([50., 0.], 2)*Hz, dt=50.*ms)
    inp = PoissonGroup(200, rates='stimulus(t)')
    s_in = Synapses(inp, neurons, on_pre='s_AMPA_external_dend += 1')
    s_in.connect(p=0.2)
    s_rec = Synapses(neurons, neurons, on_pre='s_AMPA_recurrent_dend += 1')
    s_rec.connect(p=0.1)
    S = SpikeMonitor(neurons)
    M = StateMonitor(neurons, ['V_soma', 'V_dend'], record=[0, 13])
    net = Network(neurons, inp, s_in, s_rec, S, M)
    net.run(200*ms, namespace={'stimulus': stimulus})
    return {"models": {"network": describe(model)},
            "arrays": {**traces(M, ['V_soma', 'V_dend']), **spikes(S)}}


def case_attenuation():
    """examples_new/val_dendritic_attenuation.py plus other coupling options"""
    soma = Soma('soma', length=25*um, diameter=25*um)
    trunk = Dendrite('trunk', length=100*um, diameter=1.5*um)
    prox = Dendrite('prox', length=100*um, diameter=1.2*um)
    dist = Dendrite('dist', length=100*um, diameter=1*um)
    model_a = NeuronModel([(soma, trunk), (trunk, prox), (prox, dist)],
                          cm=1*uF/(cm**2), gl=50*uS/(cm**2), v_rest=-70*mV,
                          r_axial=400*ohm*cm)
    model_b = NeuronModel([(soma, trunk, 'cylinder_trunk'),
                           (trunk, prox, 'half_cylinders'),
                           (prox, dist, 5*nS)],
                          cm=1*uF/(cm**2), gl=50*uS/(cm**2), v_rest=-70*mV,
                          r_axial=150*ohm*cm, scale_factor=2.0,
                          spine_factor=1.5)
    neuron_a = model_a.make_neurongroup(1, method='euler')
    neuron_b = model_b.make_neurongroup(1, method='euler')
    variables = ['V_soma', 'V_trunk', 'V_prox', 'V_dist']
    Ma = StateMonitor(neuron_a, variables, record=True)
    Mb = StateMonitor(neuron_b, variables, record=True)
    net = Network(neuron_a, neuron_b, Ma, Mb)
    net.run(20*ms)
    neuron_a.I_ext_soma = -10*pA
    neuron_b.I_ext_dist = 10*pA
    net.run(150*ms)
    neuron_a.I_ext_soma = 0*pA
    neuron_b.I_ext_dist = 0*pA
    net.run(30*ms)
    return {"models": {"half_cylinders": describe(model_a),
                       "mixed_coupling": describe(model_b)},
            "arrays": {**traces(Ma, variables, 'a_'),
                       **traces(Mb, variables, 'b_')}}


def case_dendritic_io():
    """examples_new/val_dendritic_io.py"""
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    dend.dspikes('Na', g_rise=30*nS, g_fall=15*nS)
    dend.synapse('AMPA', tag='x', g=3*nS, t_decay=2*ms)
    dend.synapse('NMDA', tag='x', g=3*nS, t_decay=50*ms)
    model = NeuronModel([(soma, dend, 15*nS)], v_rest=-65*mV)
    model.config_dspikes('Na', **NA_DSPIKE_CONFIG)
    n_syn = 15
    neurons = model.make_neurongroup(n_syn, method='euler',
                                     threshold='V_soma > -40*mV',
                                     reset='V_soma = -55*mV', refractory=4*ms)
    spiketimes = [10*ms + i*0.1*ms for i in range(n_syn)]
    gen = SpikeGeneratorGroup(n_syn, range(n_syn), spiketimes)
    syn = Synapses(gen, neurons, on_pre="s_AMPA_x_dend += 1.0; s_NMDA_x_dend += 1.0")
    syn.connect('j >= i')
    M = StateMonitor(neurons, ['V_dend'], record=True)
    S = SpikeMonitor(neurons)
    net = Network(neurons, gen, syn, M, S)
    net.run(60*ms)
    return {"models": {"io": describe(model)},
            "arrays": {**traces(M, ['V_dend']), **spikes(S)}}


CASES = {name[len("case_"):]: func for name, func in globals().items()
         if name.startswith("case_") and callable(func)}
