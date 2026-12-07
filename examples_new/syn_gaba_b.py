r"""
Title
-----
GABA\ :sub:`B` synapses

Description
-----------
GABA\ :sub:`B` receptors are metabotropic. They act through G-proteins that open
potassium channels, so their inhibition is slower and lasts longer than that of
GABA\ :sub:`A` receptors. In Dendrify, the GABA\ :sub:`B` conductance rises and
then decays with a fast and a slow component (see the
:doc:`model library <../api/models>`).

In this example we show:

- How to add and activate a GABA\ :sub:`B` synapse.
- How its conductance is composed of a fast and a slow component.
"""

import brian2 as b
from brian2.units import ms, mV, nS, pF

from dendrify import Dendrite, NeuronModel, Soma

b.prefs.codegen.target = 'numpy'  # faster for simple simulations

# Create a simple 2-compartment neuron model
soma = Soma('soma', cm_abs=100*pF, gl_abs=10*nS)
dend = Dendrite('dend', cm_abs=50*pF, gl_abs=5*nS)

# Add a GABA_B synapse with a rise, a fast and a slow decay to the dendrite.
# With scale_g=True the conductance peaks at g.
dend.synapse('GABA_B', tag='x', g=1*nS, t_rise=40*ms, t_decay=200*ms,
             t_decay_slow=750*ms, fast_fraction=0.8, scale_g=True)

# Merge the compartments into a single neuron model
model = NeuronModel([(soma, dend, 10*nS)], v_rest=-60*mV)

# Create 1 neuron (no somatic spiking for simplicity)
neuron = model.make_neurongroup(1, method='euler')

# The neuron receives a spike at t=100 ms
input_spikes = b.SpikeGeneratorGroup(1, [0], [100]*ms)
gaba_b = b.Synapses(input_spikes, neuron, on_pre='s_GABA_B_x_dend += 1')
gaba_b.connect(i=0, j=0)

# Create monitors (x, y and z are the variables of the GABA_B conductance)
variables = ['V_dend', 'x_GABA_B_x_dend', 'y_GABA_B_x_dend', 'z_GABA_B_x_dend']
M = b.StateMonitor(neuron, variables, record=True)

# Run the simulation
b.run(1500*ms)

# The conductance is the sum of a fast and a slow component
p = model.parameters
g, a = p['g_GABA_B_x_dend'], p['frac_GABA_B_x_dend']
g_fast = g * a * M.x_GABA_B_x_dend[0]
g_slow = g * (1-a) * (M.y_GABA_B_x_dend[0] - M.z_GABA_B_x_dend[0])

# Visualize results
time = M.t/ms
fig, axes = b.subplots(2, 1, sharex=True, figsize=(6, 6))
ax0, ax1 = axes

ax0.set_title('Synaptic conductance')
ax0.plot(time, (g_fast + g_slow)/nS, c='black', label='total')
ax0.plot(time, g_fast/nS, c='black', ls='--', lw=1, label='fast component')
ax0.plot(time, g_slow/nS, c='black', ls=':', lw=1, label='slow component')
ax0.set_ylabel('Conductance (nS)')
ax0.legend()

ax1.set_title('Inhibitory postsynaptic potential')
ax1.plot(time, M.V_dend[0]/mV, c='black')
ax1.set_xlabel('Time (ms)')
ax1.set_ylabel('Membrane potential (mV)')

fig.tight_layout()
b.show()
