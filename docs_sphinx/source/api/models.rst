Math library
============

This page lists the equations behind every Dendrify model and mechanism. The
equations are written for a point neuron. In a compartmental model, every name
also ends with the compartment, e.g. ``V_soma`` or ``gA_soma``.

----

Leaky membrane
--------------
**Keyword:** ``'passive'``

.. math::

   C\dfrac{dV}{dt}=-g_L(V-E_L)+I

.. list-table::
   :align: left
   :header-rows: 1

   * - Symbol
     - Code
     - Description
   * - :math:`C`
     - ``C``
     - membrane capacitance
   * - :math:`V`
     - ``V``
     - membrane potential
   * - :math:`g_L`
     - ``gL``
     - leakage conductance
   * - :math:`E_L`
     - ``EL``
     - leakage reversal potential (``v_rest``)
   * - :math:`I`
     - ``I``
     - total current: external (``I_ext``), coupling, synaptic, noise and
       dSpike currents

``C``, ``gL`` and ``EL`` are calculated from the arguments of the compartment
(e.g. ``cm_abs``, ``gl_abs``, ``v_rest``). ``'passive'`` is the model of every
:class:`.Dendrite`.

**Examples:**

* :doc:`../examples/val_dendritic_attenuation`
* :doc:`../examples/comp_amplification`

.. _somatic_models:

Somatic spiking models
----------------------
Threshold and reset are not part of the equations. You give them to
:meth:`.NeuronModel.make_neurongroup`, e.g. ``threshold='V_soma > Vth_soma'``.

|

Leaky Integrate-and-Fire
~~~~~~~~~~~~~~~~~~~~~~~~
**Keyword:** ``'leakyIF'``

The same equation as the leaky membrane, used with a spike threshold and a
reset. It is the default model of a :class:`.Soma` and of a
:class:`.PointNeuronModel`.

.. math::

   C\dfrac{dV}{dt}=-g_L(V-E_L)+I

Spike mechanism:

.. math::

   \text{if } V \geq V_\theta \text{ then } V \rightarrow V_r

.. list-table::
   :align: left
   :header-rows: 1

   * - Symbol
     - Description
   * - :math:`V_\theta`
     - spike threshold
   * - :math:`V_r`
     - reset potential

**Examples:**

* :doc:`../examples/val_fi_curve`
* :doc:`../examples/point_lif_inhibition`

|

Adaptive Integrate-and-Fire
~~~~~~~~~~~~~~~~~~~~~~~~~~~
**Keyword:** ``'adaptiveIF'``

.. math::

   C\dfrac{dV}{dt}=-g_L(V-E_L)-w+I

.. math::

   \tau_w\dfrac{dw}{dt}=a(V-E_L)-w

Spike mechanism:

.. math::

   \text{if } V \geq V_\theta \text{ then }
   \begin{cases}
   V \rightarrow V_r \\
   w \rightarrow w + b
   \end{cases}

.. list-table::
   :align: left
   :header-rows: 1

   * - Symbol
     - Code
     - Description
   * - :math:`w`
     - ``w``
     - adaptation current
   * - :math:`a`
     - ``a``
     - subthreshold adaptation conductance
   * - :math:`\tau_w`
     - ``tauw``
     - adaptation time constant
   * - :math:`b`
     - (in ``reset``)
     - spike-triggered adaptation current
   * - :math:`V_\theta`
     - (in ``threshold``)
     - spike threshold
   * - :math:`V_r`
     - (in ``reset``)
     - reset potential

**Examples:**

* :doc:`../examples/point_adaptation`

|

Adaptive Exponential Integrate-and-Fire
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
**Keyword:** ``'adex'``

.. math::

   C\dfrac{dV}{dt}=-g_L(V-E_L)+g_L\Delta_T\exp\left(\dfrac{V-V_T}{\Delta_T}\right)-w+I

.. math::

   \tau_w\dfrac{dw}{dt}=a(V-E_L)-w

Spike mechanism:

.. math::

   \text{if } V \geq V_\theta \text{ then }
   \begin{cases}
   V \rightarrow V_r \\
   w \rightarrow w + b
   \end{cases}

.. list-table::
   :align: left
   :header-rows: 1

   * - Symbol
     - Code
     - Description
   * - :math:`w`
     - ``w``
     - adaptation current
   * - :math:`a`
     - ``a``
     - subthreshold adaptation conductance
   * - :math:`\tau_w`
     - ``tauw``
     - adaptation time constant
   * - :math:`V_T`
     - ``Vth``
     - threshold of the exponential spike initiation
   * - :math:`\Delta_T`
     - ``DeltaT``
     - slope of the spike initiation
   * - :math:`b`
     - (in ``reset``)
     - spike-triggered adaptation current
   * - :math:`V_\theta`
     - (in ``threshold``)
     - spike detection threshold, above :math:`V_T` (e.g. ``'V > Vth + 5*DeltaT'``)
   * - :math:`V_r`
     - (in ``reset``)
     - reset potential

**Examples:**

* :doc:`../examples/point_adex`
* :doc:`../examples/point_adex_noise`
* :doc:`../examples/point_adex_synapses`

----

Conductance-based adaptation
----------------------------
In adaptiveIF and AdEx, adaptation is a current :math:`w` that does not depend
on the voltage, so after a burst it can push the membrane below the reversal
potential of the potassium currents behind adaptation. In cadIF and cadex,
adaptation is a conductance :math:`g_A` with reversal potential :math:`E_A`, so
the voltage cannot fall below :math:`E_A`.

.. list-table::
   :align: left
   :header-rows: 1

   * -
     - adaptiveIF
     - cadIF
     - cadex
   * - adaptation variable
     - current :math:`w`
     - conductance :math:`g_A`
     - conductance :math:`g_A`
   * - adaptation current
     - :math:`-w`
     - :math:`g_A(E_A-V)`
     - :math:`g_A(E_A-V)`
   * - voltage floor set by adaptation
     - none
     - :math:`E_A`
     - :math:`E_A`
   * - subthreshold activation
     - :math:`a(V-E_L)`, linear
     - :math:`\bar{g}_A\gamma_A|V-E_A|`, grows without bound
     - :math:`\bar{g}_A/(1+e^{(V_A-V)/\Delta_A})`, saturates at :math:`\bar{g}_A`
   * - spike initiation
     - threshold
     - threshold
     - exponential, as in AdEx
   * - spike-triggered adaptation
     - :math:`w \rightarrow w+b`
     - :math:`g_A \rightarrow g_A+\delta g_A`
     - :math:`g_A \rightarrow g_A+\delta g_A`

|

Conductance-based Adaptive Integrate-and-Fire
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
**Keyword:** ``'cadIF'``

.. math::

   C\dfrac{dV}{dt}=-g_L(V-E_L)-w+I, \qquad w=g_A(V-E_A)

.. math::

   \tau_A\dfrac{dg_A}{dt}=\bar{g}_A\gamma_A|V-E_A| - g_A

Spike mechanism:

.. math::

   \text{if } V \geq V_\theta \text{ then }
   \begin{cases}
   V \rightarrow V_r \\
   g_A \rightarrow g_A + \delta g_A
   \end{cases}

.. list-table::
   :align: left
   :header-rows: 1

   * - Symbol
     - Code
     - Description
   * - :math:`g_A`
     - ``gA``
     - adaptation conductance
   * - :math:`w`
     - ``w``
     - adaptation current (recordable)
   * - :math:`\bar{g}_A`
     - ``gAmax``
     - strength of the subthreshold adaptation
   * - :math:`\gamma_A`
     - ``gamma_A``
     - steepness of the subthreshold adaptation, by default 1/mV
   * - :math:`E_A`
     - ``EA``
     - reversal potential of the adaptation conductance
   * - :math:`\tau_A`
     - ``tauA``
     - adaptation time constant
   * - :math:`\delta g_A`
     - (in ``reset``)
     - spike-triggered adaptation conductance
   * - :math:`V_\theta`
     - (in ``threshold``)
     - spike threshold
   * - :math:`V_r`
     - (in ``reset``)
     - reset potential

With the default :math:`\gamma_A`, the steady-state subthreshold conductance is
:math:`\bar{g}_A` per mV of distance from :math:`E_A`.

**Examples:**

* :doc:`../examples/point_adaptation`

|

Conductance-based Adaptive Exponential Integrate-and-Fire
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
**Keyword:** ``'cadex'``

From Górski, Depannemaecker and Destexhe (2021),
https://doi.org/10.1162/neco_a_01342.

.. math::

   C\dfrac{dV}{dt}=-g_L(V-E_L)+g_L\Delta_T\exp\left(\dfrac{V-V_T}{\Delta_T}\right)+g_A(E_A-V)+I

.. math::

   \tau_A\dfrac{dg_A}{dt}=\frac{\bar{g}_A}{1+\exp\left(\dfrac{V_A-V}{\Delta_A}\right)}-g_A

Spike mechanism:

.. math::

   \text{if } V \geq V_D \text{ then }
   \begin{cases}
   V \rightarrow V_r \\
   g_A \rightarrow g_A + \delta g_A
   \end{cases}

.. list-table::
   :align: left
   :header-rows: 1

   * - Symbol
     - Code
     - Description
   * - :math:`g_A`
     - ``gA``
     - adaptation conductance
   * - :math:`\bar{g}_A`
     - ``gAmax``
     - maximal subthreshold adaptation conductance
   * - :math:`V_A`
     - ``VA``
     - half-activation voltage of the subthreshold adaptation
   * - :math:`\Delta_A`
     - ``DeltaA``
     - slope of the subthreshold adaptation
   * - :math:`E_A`
     - ``EA``
     - reversal potential of the adaptation conductance
   * - :math:`\tau_A`
     - ``tauA``
     - adaptation time constant
   * - :math:`V_T`
     - ``Vth``
     - threshold of the exponential spike initiation
   * - :math:`\Delta_T`
     - ``DeltaT``
     - slope of the spike initiation
   * - :math:`\delta g_A`
     - (in ``reset``)
     - spike-triggered adaptation conductance
   * - :math:`V_D`
     - (in ``threshold``)
     - spike detection threshold
   * - :math:`V_r`
     - (in ``reset``)
     - reset potential

**Examples:**

* :doc:`../examples/point_adaptation`

----

Synapses
--------
Synapses are added with :meth:`.Compartment.synapse` (or
:meth:`.PointNeuronModel.synapse`), e.g.
``dend.synapse('AMPA', tag='x', g=1*nS, t_rise=0.5*ms, t_decay=2*ms)``. A
presynaptic spike increments the variable :math:`s` by one, which you write in
the ``on_pre`` of a Brian ``Synapses`` object (``on_pre='s_AMPA_x_dend += 1'``).
Every synaptic current is also multiplied by a weight :math:`w` (default 1),
which ``add_params`` can change.

.. list-table::
   :align: left
   :header-rows: 1

   * - Code (channel ``AMPA``, tag ``x``, compartment ``dend``)
     - Description
   * - ``I_AMPA_x_dend``
     - synaptic current
   * - ``s_AMPA_x_dend``
     - the variable incremented by presynaptic spikes
   * - ``g_AMPA_x_dend``
     - conductance :math:`\bar{g}`
   * - ``t_AMPA_rise_x_dend``, ``t_AMPA_decay_x_dend``
     - rise and decay time constants
   * - ``w_AMPA_x_dend``
     - weight :math:`w`

Kinetics of AMPA, NMDA and GABA\ :sub:`A`
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
These channels have one of two kinetics. With only ``t_decay``, the
conductance rises instantly and decays exponentially, so the gating variable of
the current equations below is :math:`s`:

.. math::

   \dfrac{ds}{dt}=\dfrac{-s}{\tau^{\text{decay}}}

With ``t_rise`` and ``t_decay``, the conductance is a difference of two
exponentials, and the gating variable is :math:`x`:

.. math::

   \dfrac{dx}{dt}=\dfrac{-x}{\tau^{\text{decay}}}+\dfrac{s}{1\,\text{ms}},
   \qquad \dfrac{ds}{dt}=\dfrac{-s}{\tau^{\text{rise}}}

After one spike, :math:`x` peaks at
:math:`x_{peak}=\frac{\tau^{\text{decay}}\tau^{\text{rise}}}{(\tau^{\text{decay}}-\tau^{\text{rise}})\,1\,\text{ms}}
\left(e^{-t_{peak}/\tau^{\text{decay}}}-e^{-t_{peak}/\tau^{\text{rise}}}\right)`,
with :math:`t_{peak}=\frac{\tau^{\text{decay}}\tau^{\text{rise}}}{\tau^{\text{decay}}-\tau^{\text{rise}}}\ln\frac{\tau^{\text{decay}}}{\tau^{\text{rise}}}`.
With ``scale_g=True``, :math:`\bar{g}` is divided by :math:`x_{peak}`, so the
peak conductance after one spike equals ``g``.

|

AMPA
~~~~
**Keyword:** ``'AMPA'``

.. math::

   I_{\text{AMPA}}=\bar{g}_{\text{AMPA}}(E_{\text{AMPA}}-V)\,s\,w
   \quad\text{or}\quad
   \bar{g}_{\text{AMPA}}(E_{\text{AMPA}}-V)\,x\,w

**Examples:**

* :doc:`../examples/syn_ampa`
* :doc:`../examples/point_adex_synapses`

|

NMDA
~~~~
**Keyword:** ``'NMDA'``

.. math::

   I_{\text{NMDA}}=\bar{g}_{\text{NMDA}}(E_{\text{NMDA}}-V)\,\sigma(V)\,s\,w
   \quad\text{or}\quad
   \bar{g}_{\text{NMDA}}(E_{\text{NMDA}}-V)\,\sigma(V)\,x\,w

.. math::

   \sigma(V)=\dfrac{1}{1+\dfrac{{\left[{\rm{Mg}}^{2+}\right]}_{o}}{\beta}\exp\left(-\alpha\left(V+\gamma\right)\right)}

where :math:`V` is in mV.

.. list-table::
   :align: left
   :header-rows: 1

   * - Symbol
     - Code
     - Description
   * - :math:`\sigma(V)`
     -
     - magnesium block
   * - :math:`[\rm{Mg}^{2+}]_{o}`
     - ``Mg_con``
     - external magnesium concentration (mM)
   * - :math:`\alpha`
     - ``Alpha_NMDA``
     - steepness of the magnesium unblock (1/mV)
   * - :math:`\beta`
     - ``Beta_NMDA``
     - sensitivity of the magnesium unblock (mM)
   * - :math:`\gamma`
     - ``Gamma_NMDA``
     - offset of the magnesium unblock (mV)

**Examples:**

* :doc:`../examples/syn_nmda`
* :doc:`../examples/point_adex_synapses`

|

GABA\ :sub:`A`
~~~~~~~~~~~~~~
**Keyword:** ``'GABA_A'``

.. math::

   I_{\text{GABA}_A}=\bar{g}_{\text{GABA}_A}(E_{\text{GABA}_A}-V)\,s\,w
   \quad\text{or}\quad
   \bar{g}_{\text{GABA}_A}(E_{\text{GABA}_A}-V)\,x\,w

**Examples:**

* :doc:`../examples/syn_gaba`
* :doc:`../examples/point_lif_inhibition`

|

GABA\ :sub:`B`
~~~~~~~~~~~~~~
**Keyword:** ``'GABA_B'``

Dendrify follows Eq. 3.3 of
Gerstner et al. (2014), `Neuronal Dynamics, §3.1
<https://neuronaldynamics.epfl.ch/online/Ch3.S1.html>`_. The conductance after
one presynaptic spike at :math:`t=0` is

.. math::

   g(t)=\bar{g}_{\text{GABA}_B}\left[1-e^{-t/\tau^{\text{rise}}}\right]
   \left[a\,e^{-t/\tau^{\text{fast}}}+(1-a)\,e^{-t/\tau^{\text{slow}}}\right]

and the conductances of successive spikes add up. The current is
:math:`I_{\text{GABA}_B}=g(t)\,(E_{\text{GABA}_B}-V)\,w`. Gerstner et al. give a
rise time of about 25-50 ms, a fast decay of 100-300 ms, a slow decay of
500-1000 ms and :math:`a=0.8`.

Dendrify computes :math:`g(t)` exactly with linear equations driven by the
variable :math:`s`, which presynaptic spikes increment as for the other
channels:

.. math::

   \dfrac{ds}{dt}&=-s\left(\dfrac{1}{\tau^{\text{rise}}}+\dfrac{1}{\tau^{\text{fast}}}\right)\\
   \dfrac{dx}{dt}&=-\dfrac{x}{\tau^{\text{fast}}}+\dfrac{s}{\tau^{\text{rise}}}\\
   \dfrac{dy}{dt}&=-\dfrac{y}{\tau^{\text{slow}}}+s\left(\dfrac{1}{\tau^{\text{rise}}}+\dfrac{1}{\tau^{\text{fast}}}-\dfrac{1}{\tau^{\text{slow}}}\right)\\
   \dfrac{dz}{dt}&=-z\left(\dfrac{1}{\tau^{\text{rise}}}+\dfrac{1}{\tau^{\text{slow}}}\right)+s\left(\dfrac{1}{\tau^{\text{fast}}}-\dfrac{1}{\tau^{\text{slow}}}\right)\\
   g&=\bar{g}_{\text{GABA}_B}\left[a\,x+(1-a)(y-z)\right]

.. list-table::
   :align: left
   :header-rows: 1

   * - Symbol
     - Argument of ``synapse``
     - Code
   * - :math:`\tau^{\text{rise}}`
     - ``t_rise``
     - ``t_GABA_B_rise_<tag>``
   * - :math:`\tau^{\text{fast}}`
     - ``t_decay``
     - ``t_GABA_B_decay_<tag>``
   * - :math:`\tau^{\text{slow}}`
     - ``t_decay_slow``
     - ``t_GABA_B_decay_slow_<tag>``
   * - :math:`a`
     - ``fast_fraction`` (default 0.8)
     - ``frac_GABA_B_<tag>``

Without ``t_decay_slow``, the conductance has a single decay
(:math:`a=1`), and only :math:`s` and :math:`x` are simulated. With
``scale_g=True``, the peak conductance after one spike equals ``g``. Note that
:math:`\tau^{\text{rise}}` has Gerstner's meaning here, which differs from the
rise time constant of the other channels.

**Examples:**

* :doc:`../examples/syn_gaba_b`

|

Shared parameters
~~~~~~~~~~~~~~~~~
These parameters have no compartment suffix and are shared by the whole model, so
a compartment cannot have its own value. Change them with
:meth:`.NeuronModel.add_params` or :meth:`.PointNeuronModel.add_params`, or for
every model with :func:`~dendrify.update_default_params`.

.. list-table::
   :align: left
   :header-rows: 1

   * - Code
     - Default
     - Description
   * - ``E_AMPA``, ``E_NMDA``
     - 0 mV
     - reversal potentials of AMPA and NMDA
   * - ``E_GABA_A``
     - -80 mV
     - reversal potential of GABA\ :sub:`A`
   * - ``E_GABA_B``
     - -89 mV
     - reversal potential of GABA\ :sub:`B` (as ``E_K``)
   * - ``E_Na``, ``E_K``, ``E_Ca``
     - 70, -89, 136 mV
     - reversal potentials, e.g. for dSpikes
   * - ``Mg_con``
     - 1.0
     - external magnesium concentration (mM)
   * - ``Alpha_NMDA``, ``Beta_NMDA``, ``Gamma_NMDA``
     - 0.062, 3.57, 0
     - magnesium block of NMDA

----

Noise
-----
**Method:** :meth:`.Compartment.noise`, :meth:`.PointNeuronModel.noise`

A current that follows an Ornstein-Uhlenbeck process:

.. math::

   \dfrac{dI_{\text{noise}}}{dt}=\dfrac{\mu-I_{\text{noise}}}{\tau}
   +\sigma\sqrt{\dfrac{2}{\tau\,dt}}\,\xi

where :math:`\xi` is a standard normal random number drawn at every time step
(Brian's ``randn()``) and :math:`dt` is the time step. The current fluctuates
around :math:`\mu` with standard deviation :math:`\sigma` and correlation time
:math:`\tau`.

.. list-table::
   :align: left
   :header-rows: 1

   * - Symbol
     - Code
     - Default
   * - :math:`\tau`
     - ``tau_noise``
     - 20 ms
   * - :math:`\sigma`
     - ``sigma_noise``
     - 1 pA
   * - :math:`\mu`
     - ``mean_noise``
     - 0 pA

Use the ``'euler'`` method, which is the default of
:meth:`.NeuronModel.make_neurongroup`. ``'rk4'`` reduces the noise
amplitude to about half and prints a warning (see :doc:`../known_issues`).

**Examples:**

* :doc:`../examples/point_adex_noise`

----

Dendritic spikes
----------------
**Method:** :meth:`.Dendrite.dspikes`, :meth:`.NeuronModel.config_dspikes`

A dendritic spike (dSpike) is a pair of rectangular conductance pulses that
start at its onset :math:`t_s`. The rise pulse depolarizes the dendrite and the
fall pulse repolarizes it:

.. math::

   I_{\text{dSpike}}=g_{\text{rise}}(t)\,(E_{\text{rise}}-V)+g_{\text{fall}}(t)\,(E_{\text{fall}}-V)

.. math::

   g_{\text{rise}}(t)=
   \begin{cases}
   \bar{g}_{\text{rise}} & \text{if } 0 \le t-t_s < \Delta_{\text{rise}}\\
   0 & \text{otherwise}
   \end{cases}
   \qquad
   g_{\text{fall}}(t)=
   \begin{cases}
   \bar{g}_{\text{fall}} & \text{if } \Delta_{\text{offset}} \le t-t_s < \Delta_{\text{offset}}+\Delta_{\text{fall}}\\
   0 & \text{otherwise}
   \end{cases}

The onset :math:`t_s` is the time step after the dendritic voltage reaches the
threshold :math:`V_{\text{th}}`. A new onset must come at least
:math:`\max(t_{\text{ref}},\ \Delta_{\text{rise}},\ \Delta_{\text{offset}}+\Delta_{\text{fall}})`
after the previous one. The refractory period is therefore counted from the
onset, and a dSpike never restarts while one of its pulses is open.

Durations are rounded down to whole time steps of the current ``dt``.

.. list-table::
   :align: left
   :header-rows: 1

   * - Symbol
     - Code (dSpike ``Na``, compartment ``dend``)
     - Description
   * - :math:`V_{\text{th}}`
     - ``Vth_Na_dend``
     - threshold
   * - :math:`\bar{g}_{\text{rise}}`, :math:`\bar{g}_{\text{fall}}`
     - ``g_rise_max_Na_dend``, ``g_fall_max_Na_dend``
     - conductances of the two pulses
   * - :math:`\Delta_{\text{rise}}`, :math:`\Delta_{\text{fall}}`
     - ``duration_rise_Na_dend``, ``duration_fall_Na_dend``
     - durations of the two pulses
   * - :math:`\Delta_{\text{offset}}`
     - ``offset_fall_Na_dend``
     - delay from the onset to the fall pulse
   * - :math:`t_{\text{ref}}`
     - ``refractory_Na_dend``
     - refractory period
   * - :math:`E_{\text{rise}}`, :math:`E_{\text{fall}}`
     - ``E_rise_Na``, ``E_fall_Na``
     - reversal potentials, shared by all compartments with this dSpike
   * - :math:`t_s`
     - ``spiketime_Na_dend``
     - onset of the last dSpike

**Examples:**

* :doc:`../examples/playground`
* :doc:`../examples/comp_understanding`
* :doc:`../examples/comp_amplification`
* :doc:`../examples/comp_backprop`

----

Somatic spike shape (second reset)
----------------------------------
**Method:** ``second_reset`` and ``spike_width`` of
:meth:`.NeuronModel.make_neurongroup`

Integrate-and-fire models reset the voltage immediately after a spike. To give
the somatic spike a width, :meth:`.NeuronModel.make_neurongroup` accepts a
second reset. The first reset sets a depolarized value and ``second_reset``
applies ``spike_width`` later, e.g.
``reset='V_soma = 40*mV', second_reset='V_soma = -55*mV', spike_width=0.8*ms,
refractory=4*ms``. The refractory period must be longer than ``spike_width``,
so that the neuron cannot spike again before the second reset.

**Examples:**

* :doc:`../examples/comp_backprop`
* :doc:`../examples/comp_network`

----

Compartment coupling
--------------------
**Method:** :meth:`.Compartment.connect`

Two connected compartments :math:`a` and :math:`b` exchange the currents

.. math::

   I_{a \rightarrow b}=g_{ab}(V_a-V_b), \qquad I_{b \rightarrow a}=g_{ab}(V_b-V_a)

The coupling conductance is set by ``g`` in :meth:`.Compartment.connect` (or in
the connection list of :class:`.NeuronModel`):

* a conductance, e.g. ``10*nS``;
* ``'half_cylinders'`` (default): :math:`g_{ab}=1/\left(\tfrac{r_a+r_b}{2}\right)`,
  the conductance between the centers of the two compartments;
* ``'cylinder_<name>'``: :math:`g_{ab}=1/r_{name}`, the conductance of the named
  compartment,

where :math:`r=\dfrac{4R_aL}{\pi d^2}` is the axial resistance of a cylinder with
length :math:`L`, diameter :math:`d` and specific axial resistance :math:`R_a`
(``r_axial``).

**Examples:**

* :doc:`../examples/val_dendritic_attenuation`
