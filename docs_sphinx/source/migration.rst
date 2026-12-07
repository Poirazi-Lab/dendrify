Migrating from Dendrify 2 to 3
==============================

Most scripts written for Dendrify 2 run unchanged in Dendrify 3. This page lists
the cases that need a small change, and the cases in which the results differ.
For a summary of everything that is new, see the :doc:`release notes <changelog>`.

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

Noise with the ``'rk4'`` method
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
A model with noise can no longer be simulated with ``method='rk4'``, because
``'rk4'`` roughly halves the noise amplitude (see :doc:`known_issues`). Use
``'euler'``, the default of :meth:`.NeuronModel.make_neurongroup`. If an older
simulation used ``'rk4'``, its noise was about half as strong as the value you
set.

The second reset
~~~~~~~~~~~~~~~~
``make_neurongroup`` still returns ``(group, ap_reset)`` when you use
``second_reset``, and adding ``ap_reset`` to a ``Network`` still works. Three
things changed.

* ``refractory`` is required and must be at least as long as ``spike_width``.
  With a shorter refractory period, Dendrify 2 turned each somatic spike into a
  burst.
* A variable name in ``second_reset`` that does not exist in the model, such as
  a typo, raises an error. Dendrify 2 ignored it silently.
* ``ap_reset`` is no longer a Brian ``Synapses`` object. It is the object that
  runs the second reset as part of the NeuronGroup, so adding it to a
  ``Network`` is optional. Code that used ``Synapses`` features of ``ap_reset``
  needs to change.

.. code-block:: python

    neuron, ap_reset = model.make_neurongroup(
        1, threshold='V_soma > -40*mV', reset='V_soma = 40*mV',
        second_reset='V_soma = -55*mV', spike_width=0.8*ms,
        refractory=4*ms)   # at least spike_width

``cadIF`` in compartmental models
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
In compartmental models, the variables and parameters of ``'cadIF'`` now carry
the compartment name, like those of every other model. This lets several
compartments use ``'cadIF'``. Point neurons are not affected. Rename the
parameters in ``add_params`` and the variables in ``reset``:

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
