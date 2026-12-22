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

Where parameters are set
~~~~~~~~~~~~~~~~~~~~~~~~
**Values given to the NeuronModel** (``v_rest``, ``cm``, ``gl``, ``r_axial``,
``scale_factor``, ``spine_factor``) now apply only to compartments that do not
have their own. In Dendrify 2 they replaced the values of all compartments.
Giving ``cm``, ``gl`` or ``r_axial`` also reset ``scale_factor`` and
``spine_factor`` to 1, unless you passed them too.

.. code-block:: python

    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS, v_rest=-70*mV)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    connections = [(soma, dend, 15*nS)]

    # the soma has its own v_rest, the dendrite does not
    model = NeuronModel(connections, v_rest=-65*mV)
    # Dendrify 2: both compartments rest at -65 mV
    # Dendrify 3: soma rests at -70 mV, dend at -65 mV

    # the same model with shared_params=True
    model = NeuronModel(connections, v_rest=-65*mV, shared_params=True)
    # Dendrify 3: error, because the soma has a different v_rest

To make sure that all compartments share the values of the model, pass
``shared_params=True``. A compartment with a different value then raises an
error. Remove that value from the compartment, and it uses the one of the model.

**add_params** now only adds parameters. A value that has its own argument
raises an error that shows where to set it. In Dendrify 2 such a value replaced
the original or was ignored, depending on where you added it.

.. code-block:: python

    # each of these raises an error in Dendrify 3
    model.add_params({'EL_soma': -70*mV})       # use v_rest
    model.add_params({'g_soma_dend': 15*nS})    # use the connections of the model
    model.add_params({'g_AMPA_x_dend': 2*nS})   # use g in synapse
    model.add_params({'Vth_Na_dend': -35*mV})   # use threshold in dspikes

Synaptic weights and the parameters of adaptive models or of your own equations
have no argument, so you still set them with ``add_params``.

**Shared parameters** (``E_AMPA``, ``E_GABA_A``, ``Mg_con``, ...) have one value
for the whole model. Set them with ``NeuronModel.add_params``. A compartment no
longer accepts them, and Dendrify 2 ignored them there. If you add a parameter
of your own without a compartment name, such as ``Vth``, to two compartments with
different values, Dendrify raises an error.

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
* **Different values in a compartment and its model.** If you set a property such
  as ``cm`` in both, Dendrify 3 uses the value of the compartment and Dendrify 2
  used that of the model. Dendrify 3 also keeps a ``scale_factor`` or
  ``spine_factor`` that Dendrify 2 reset to 1
  (see :ref:`above <migration-parameters>`).
* **Default parameters of point neurons.** In Dendrify 2, changing a default such
  as ``E_AMPA`` or ``Mg_con`` with ``PointNeuronModel.add_params`` had no effect.
  Dendrify 3 uses the value you set.
* **Second reset timing.** Dendrify 3 rounds ``spike_width`` down to whole time
  steps, like dSpike durations. Dendrify 2 rounded it to the nearest step, so
  when ``spike_width`` is not a multiple of ``dt``, the second reset can come one
  step earlier.
