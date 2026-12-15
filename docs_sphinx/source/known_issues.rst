Known issues
============

Noise with the ``'rk4'`` method
-------------------------------
Dendrify's noise current (see the :doc:`math library <api/models>`) uses Brian's
``randn()``, which draws a new random number every time the equations are
evaluated. Methods that evaluate the equations once per time step give the
intended amplitude. Methods that combine several evaluations per step average
several independent random numbers and reduce it. ``'rk4'`` combines four
evaluations with weights 1:2:2:1, which reduces the amplitude to
:math:`\sqrt{10}/6 \approx 0.53` of its target.

We measured the standard deviation of the noise current for a target of 10 pA
(200 neurons, 2 s, Brian 2.11.0):

.. list-table::
   :align: left
   :header-rows: 1

   * - Method
     - Measured standard deviation
   * - ``'euler'``, ``'heun'``
     - 10.05 pA
   * - ``'rk2'``
     - 10.07 pA
   * - ``'milstein'``
     - 10.06 pA
   * - ``'exponential_euler'``
     - 10.03 pA
   * - ``'rk4'``
     - 5.30 pA

``make_neurongroup`` therefore prints a warning when a model with noise uses
``'rk4'`` or a method defined by the user. With ``'rk4'``, multiplying
``sigma`` by :math:`6/\sqrt{10} \approx 1.9` restores the intended amplitude.
In our tests this gave the same standard deviation and correlation time of the
noise current as ``'euler'`` (10.07 pA for both, :math:`\tau` = 5 ms). The
simplest choice remains ``'euler'``, the default of
:meth:`.NeuronModel.make_neurongroup`.

Why Dendrify does not use Brian's ``xi``
----------------------------------------
Brian's stochastic term ``xi`` is made for stochastic equations and does not
have this problem. However, in models with noise in several compartments, Brian
currently assigns the seeded random numbers to the compartments in an order that
can change between Python processes. A seeded simulation would then give
different results each time it runs in a new process. Dendrify therefore keeps ``randn()``, which is
reproducible with ``brian2.seed``.
