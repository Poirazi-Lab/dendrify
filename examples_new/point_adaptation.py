"""
Title
-----
Conductance-based adaptation

Description
-----------
.. note::

   Why conductance-based adaptation? Models with current-based adaptation are
   prone to extreme hyperpolarization after bursts. Their adaptation current
   ``w`` does not depend on the membrane voltage, so after a burst it can push
   the membrane below the reversal potential of the potassium currents that
   underlie adaptation, which a real neuron cannot do. In conductance-based
   models the adaptation current is ``gA * (EA - V)``. It shrinks as the
   membrane approaches ``EA``, so the voltage cannot fall below it.

Apart from the Adaptive Exponential integrate-and-fire model (AdEx), Dendrify
supports three more adaptive models. In this example we compare them under the
same step current:

- **adaptiveIF**: an integrate-and-fire model with current-based adaptation
  (``w``). It is simpler and faster to simulate than AdEx.

- **cadIF**: the same model with conductance-based adaptation.

- **cadex**: the conductance-based counterpart of AdEx (Górski et al. 2021). It
  adds an exponential spike-initiation term to cadIF and a sigmoidal
  subthreshold adaptation.

The three models share their passive properties, reset voltage and adaptation
time constant. For simplicity, only spike-triggered adaptation is used (no
subthreshold adaptation). See the :doc:`model library <../api/models>` for the
equations.

Resources:

- https://doi.org/10.1162/neco_a_01342
"""

import brian2 as b
from brian2.units import ms, mV, nS, pA, pF

from dendrify import PointNeuronModel

b.prefs.codegen.target = 'numpy'  # faster for simple simulations

# Properties shared by all three models
passive = dict(cm_abs=150*pF, gl_abs=15*nS, v_rest=-65*mV)
shared = {'Vr': -60*mV}
tau_adaptation = 210*ms

# Current-based adaptation
adaptiveIF = PointNeuronModel(model='adaptiveIF', **passive)
adaptiveIF.add_params({**shared,
                       'Vth': -50*mV,
                       'tauw': tau_adaptation,
                       'a': 0*nS,      # no subthreshold adaptation
                       'b': 60*pA})
adaptiveIF_neuron = adaptiveIF.make_neurongroup(
    N=1, threshold='V>Vth', reset='V=Vr; w+=b', method='euler')

# Conductance-based adaptation
cadIF = PointNeuronModel(model='cadIF', **passive)
cadIF.add_params({**shared,
                  'Vth': -50*mV,
                  'tauA': tau_adaptation,
                  'gAmax': 0*nS,       # no subthreshold adaptation
                  'delta_gA': 3*nS,
                  'EA': -65*mV})
cadIF_neuron = cadIF.make_neurongroup(
    N=1, threshold='V>Vth', reset='V=Vr; gA+=delta_gA', method='euler')

# Conductance-based adaptation with exponential spike initiation
cadex = PointNeuronModel(model='cadex', **passive)
cadex.add_params({**shared,
                  'Vth': -50*mV,       # V_T of the exponential term
                  'DeltaT': 2*mV,
                  'VD': -40*mV,        # spike detection threshold
                  'tauA': tau_adaptation,
                  'gAmax': 0*nS,       # no subthreshold adaptation
                  'VA': -45*mV,
                  'DeltaA': 5*mV,
                  'delta_gA': 3*nS,
                  'EA': -65*mV})
cadex_neuron = cadex.make_neurongroup(
    N=1, threshold='V>VD', reset='V=Vr; gA+=delta_gA', method='euler')

# Record voltages
neurons = [adaptiveIF_neuron, cadIF_neuron, cadex_neuron]
traces = [b.StateMonitor(n, 'V', record=0) for n in neurons]
net = b.Network(neurons, traces)  # b.run() would not find objects in lists

# Run simulation
for n in neurons:
    n.I_ext = 500*pA
net.run(150 * ms)
for n in neurons:
    n.I_ext = 0*pA
net.run(150 * ms)

# Plot results
labels = ['adaptiveIF', 'cadIF', 'cadex']
fig, axes = b.subplots(3, 1, figsize=[6, 7], sharex=True, sharey=True)
for ax, trace, label in zip(axes, traces, labels):
    ax.plot(trace.t / ms, trace[0].V / mV, label=label)
    if label != 'adaptiveIF':
        ax.axhline(-65, color='k', ls='--', lw=1, label='EA')
    ax.set_ylabel('Voltage (mV)')
    ax.legend(loc='upper right')
axes[-1].set_xlabel('Time (ms)')
fig.tight_layout()
b.show()
