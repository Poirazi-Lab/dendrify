Migrate from Dendrify 2
=======================

Most scripts written for Dendrify 2 run unchanged in Dendrify 3. This page lists
the cases that need a small change and the few cases in which the results
might differ. For everything else that is new, see the
:doc:`release notes <changelog>`.

Before you upgrade
------------------
Dendrify 3 needs **Python >= 3.12** and **Brian 2 >= 2.10.1**. With an older
Python, pip keeps or installs Dendrify 2.2 without an error, so check the version
after you upgrade:

.. code-block:: bash

    pip install --upgrade dendrify
    python -c "import dendrify; print(dendrify.__version__)"   # 3.0.0

Code that may need changes
--------------------------

GABA synapses
~~~~~~~~~~~~~
The ``'GABA'`` channel is now ``'GABA_A'``, with the same kinetics, next to the
new ``'GABA_B'``. Rename the channel, its variables and its reversal potential.
An old ``E_GABA`` value raises no error but is ignored, so the synapse uses the
default ``E_GABA_A`` (-80 mV).

.. code-block:: python

    dend.synapse('GABA', tag='inh', g=2*nS, t_decay=7.5*ms)     # Dendrify 2
    dend.synapse('GABA_A', tag='inh', g=2*nS, t_decay=7.5*ms)   # Dendrify 3
    # variables: s_GABA_inh_dend -> s_GABA_A_inh_dend, I_GABA_... -> I_GABA_A_...
    # reversal potential: E_GABA -> E_GABA_A

The second reset
~~~~~~~~~~~~~~~~
``make_neurongroup`` now returns only the NeuronGroup, also with
``second_reset``. The second reset runs inside the group, like the dSpikes, so
there is no ``ap_reset`` object to add to a ``Network``:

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

Dendrify 3 also checks the second reset when it builds the group, so that
mistakes are caught early. Models with consistent settings run as before.

* ``refractory`` is required and must be longer than ``spike_width``, so that
  the neuron cannot fire again before its second reset.
* A variable in ``second_reset`` that the model does not have, such as a typo,
  raises an error.

.. _migration-parameters:

Parameter values that now take effect
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
* In Dendrify 2, ``NeuronModel(cm=..., gl=..., r_axial=...)`` also reset the
  ``scale_factor`` and ``spine_factor`` of every compartment to 1, unless you
  passed them too. Now only the values you pass apply, so compartments keep
  their own factors. If such a value replaces a different compartment value,
  Dendrify prints a warning.
* Values set with ``add_params`` were overwritten by defaults, e.g.
  ``soma.add_params({'Mg_con': 1.5})`` or
  ``PointNeuronModel.add_params({'EL': -50*mV})``. They now take effect.
* Parameters without a compartment suffix (``E_GABA_A``, ``Mg_con``, ...) are
  shared by the whole model. If two compartments set different values for one
  of them, Dendrify raises an error. Set such values once, with
  ``NeuronModel.add_params``.

Noise with the ``'rk4'`` method
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
The ``'rk4'`` method reduces the noise amplitude to about 0.53 of ``sigma`` (see
:doc:`known_issues`). Dendrify 3 prints a warning when a model with noise uses
it. Dendrify 2 did not, so older ``'rk4'`` simulations had weaker noise than you
set. For the intended amplitude, use ``'euler'`` or multiply ``sigma`` by about
1.9.

Changing the default parameters
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Editing the dictionary that ``default_params()`` returns no longer changes the
defaults, because it is now a copy. Use ``update_default_params`` instead:

.. code-block:: python

    default_params()['E_AMPA'] = 5*mV           # Dendrify 3: no effect
    update_default_params({'E_AMPA': 5*mV})     # Dendrify 2 and 3

``cadIF`` in compartmental models
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
The variables and parameters of ``'cadIF'`` now carry the compartment name, like
those of every other model. Rename them in ``add_params`` and ``reset``. Point
neurons keep the old names.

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
now the parameter ``gamma_A_soma``, with the same default.

Mistakes that now raise errors
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Dendrify 2 accepted the following mistakes and built a model that did not do
what you meant. Dendrify 3 raises an error for each.

* An unknown model name. Dendrify 2 printed a warning and used a passive
  membrane.
* A dSpike name in ``config_dspikes`` that no dendrite has. Dendrify 2 ignored
  the call.
* An unknown coupling option in ``connect``. Dendrify 2 built the model without
  that coupling conductance.

.. code-block:: python

    Soma('soma', model='adEx')                     # use 'adex'
    model.config_dspikes('na', threshold=-35*mV)   # the dSpike is called 'Na'
    soma.connect(dend, g='half_cylinder')          # use 'half_cylinders'

Results that might be affected
------------------------------
The cases below are bug fixes, and each applies only to specific models. Models
not listed here give the same results as in Dendrify 2.

* **Models with dendritic spikes.** Two bug fixes shift dendritic and somatic
  spike times slightly. The fall phase of a dSpike lasted one time step too long
  and started one step too early, and in some edge cases a dSpike could restart
  while it was still active.
* **dSpikes in a model whose time step changed.** This applies only if you
  changed ``dt`` after setting up the dSpikes, e.g. by setting
  ``defaultclock.dt`` after calling ``dspikes``, or by giving ``dt`` to
  ``make_neurongroup``. Dendrify 2 then kept their durations in steps of the old
  ``dt``, so the dSpikes were shorter or longer than you set. Dendrify 3 gives
  them the durations you set. Scripts that set ``dt`` before building the model
  or never change it, as in all our examples and tutorials, are not affected.
* **Recorded dSpike conductances.** A StateMonitor now records them in the time
  step in which they act, one step earlier than in Dendrify 2. The simulation
  itself is unchanged.
* **Overwritten parameters.** Some values that you set could be overwritten in
  Dendrify 2 (see :ref:`above <migration-parameters>`). Dendrify 3 uses them, so
  these models now run as you intended, which can differ from Dendrify 2.
* **Second reset timing.** Dendrify 3 rounds ``spike_width`` down to whole time
  steps, like dSpike durations. Dendrify 2 rounded it to the nearest step, so
  when ``spike_width`` is not a multiple of ``dt``, the second reset can come one
  step earlier.
