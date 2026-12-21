Migrate from Dendrify 2
=======================

Most scripts written for Dendrify 2 run unchanged in Dendrify 3. This page lists
the cases that need a small change, and the cases in which the results differ.
For a summary of everything that is new, see the :doc:`release notes <changelog>`.

Before you upgrade
------------------
Dendrify 3 needs **Python >= 3.12** and **Brian 2 >= 2.10.1**. With an older
Python, pip keeps or installs Dendrify 2.2 without an error, so check which
version you have:

.. code-block:: python

    import dendrify
    print(dendrify.__version__)   # 3.0.0

Results that change
-------------------
* **Models with dendritic spikes.** Two bug fixes change their timing slightly.
  The fall phase of a dSpike lasted one time step too long and started one time
  step too early, and in some edge cases a dSpike could restart while it was
  still active. Expect small shifts in dendritic and somatic spike times. No
  change to your code is needed.
* **Parameters that were silently ignored.** Some values that you set were
  overwritten in Dendrify 2 (see :ref:`below <migration-parameters>`). Dendrify 3
  uses them, so a model that set them behaves as you intended, which can differ
  from what Dendrify 2 simulated.
* **Recorded dSpike conductances.** A StateMonitor now records the conductances
  of a dSpike in the time step in which they act. In Dendrify 2, the recording
  lagged by one time step. This changes only the recording, not the simulation.

All other models give the same results as in Dendrify 2.

Code that may need changes
--------------------------

Misspelled model names
~~~~~~~~~~~~~~~~~~~~~~
A model name that Dendrify does not know now raises an error. Dendrify 2 printed
a warning and used a passive membrane instead. The available models are
``'passive'``, ``'leakyIF'``, ``'adaptiveIF'``, ``'adex'``, ``'cadIF'`` and
``'cadex'``.

.. code-block:: python

    Soma('soma', model='adEx')   # Dendrify 3: ValueError; Dendrify 2: passive soma
    Soma('soma', model='adex')   # correct

Misspelled dSpike names
~~~~~~~~~~~~~~~~~~~~~~~
``config_dspikes`` raises an error for a dSpike name that no dendrite has.
Dendrify 2 ignored such a call silently, so the dSpike never got the values you
meant to set.

.. code-block:: python

    dend.dspikes('Na', g_rise=30*nS, g_fall=14*nS)
    model.config_dspikes('na', threshold=-35*mV)   # Dendrify 3: ValueError; Dendrify 2: no effect
    model.config_dspikes('Na', threshold=-35*mV)   # correct

Noise with the ``'rk4'`` method
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
A model with noise still runs with ``method='rk4'``, but Dendrify now prints a
warning, because ``'rk4'`` reduces the noise amplitude to about 0.53 of
``sigma`` (see :doc:`known_issues`). If an older simulation used ``'rk4'``, its
noise was weaker than the value you set. To get the intended amplitude, switch
to ``'euler'`` or multiply ``sigma`` by about 1.9.

The second reset
~~~~~~~~~~~~~~~~
``make_neurongroup`` now returns only the NeuronGroup, also when you use
``second_reset``. The second reset runs inside the group, like the dendritic
spikes, so there is no ``ap_reset`` object to add to a ``Network``.

Dendrify 3 also checks the settings of the second reset when it builds the
group, so that mistakes are caught early. Models with consistent settings run as
before.

* ``refractory`` must be longer than ``spike_width``. Otherwise the neuron could
  fire again before its second reset, so Dendrify 3 raises an error instead.
* A variable name in ``second_reset`` that does not exist in the model, such as
  a typo, raises an error.

.. code-block:: python

    # Dendrify 2
    neuron, ap_reset = model.make_neurongroup(
        1, threshold='V_soma > -40*mV', reset='V_soma = 40*mV',
        second_reset='V_soma = -55*mV', spike_width=0.8*ms, refractory=4*ms)
    net = Network(neuron, ap_reset, M)

    # Dendrify 3
    neuron = model.make_neurongroup(
        1, threshold='V_soma > -40*mV', reset='V_soma = 40*mV',
        second_reset='V_soma = -55*mV', spike_width=0.8*ms, refractory=4*ms)
    net = Network(neuron, M)

``cadIF`` in compartmental models
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
In compartmental models, the variables and parameters of ``'cadIF'`` now carry
the compartment name, like those of every other model. Point neurons are not
affected. Rename the parameters in ``add_params`` and the variables in
``reset``:

.. list-table::
   :align: left
   :header-rows: 1

   * - Dendrify 2
     - Dendrify 3 (compartment ``soma``)
   * - ``gA``, ``EA``, ``gAmax``, ``tauA``
     - ``gA_soma``, ``EA_soma``, ``gAmax_soma``, ``tauA_soma``
   * - ``reset='... gA += delta_gA'``
     - ``reset='... gA_soma += delta_gA'``

The steepness of the subthreshold adaptation, fixed at 1/mV in Dendrify 2, is
now the parameter ``gamma_A_soma``. Its default is 1/mV, so the results do not
change.

dSpike parameters and spike times are times
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
In ``model.parameters``, the durations, the offset and the refractory period of
a dSpike are now times (e.g. ``1.2*ms``), not numbers of time steps (``12``).
The variable ``spiketime_<name>_<compartment>``, which stores the onset of the
last dSpike, is now a time in seconds instead of a time step. This only matters
if your code reads these values. You configure dSpikes exactly as before.

.. _migration-parameters:

Parameter values that now take effect
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
* ``NeuronModel(cm=..., gl=..., r_axial=...)`` reset the ``spine_factor`` and
  ``scale_factor`` of every compartment to 1 when you did not pass them. Values
  given to ``NeuronModel`` now apply only when you pass them, so compartments
  keep their own factors. When a value given to ``NeuronModel`` replaces a
  different compartment value, Dendrify prints a warning.
* Values set with ``add_params`` were overwritten by default values, e.g.
  ``soma.add_params({'E_GABA': -70*mV})`` or
  ``PointNeuronModel.add_params({'EL': -50*mV})``. They now take effect.
* Parameters without a compartment suffix (``E_GABA``, ``Mg_con``, ...) are
  shared by the whole model. Two compartments that set different values for the
  same name now raise an error. Set such values once with the ``add_params`` of
  the model.

Invalid coupling options
~~~~~~~~~~~~~~~~~~~~~~~~
A misspelled ``g`` in ``connect`` (e.g. ``'half_cylinder'``) now raises an
error. Dendrify 2 accepted it and built a model without that coupling
conductance.

The Playground
~~~~~~~~~~~~~~
In the :doc:`examples/playground`, two buttons now choose the reversal potential
of the rise phase (Na or Ca) instead of a slider. ``set_slider_params`` therefore
no longer accepts ``'reversal_rise'``.
