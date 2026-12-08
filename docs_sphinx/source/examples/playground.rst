dSpike Playground
=================


A key feature of Dendrify is its ability to efficiently and flexibly model
dendritic spiking. With just a few straightforward parameters, you can recreate
dendritic spikes (dSpikes) of arbitrary shapes and properties. For further
details, see the relevant :meth:`documentation <.Dendrite.dspikes>`
and :ref:`examples <compartmental>`.

The following example demonstrates how to launch the dSpike Playground,
a simple graphical tool for visualizing and understanding dendritic spikes
in Dendrify. The sliders set the dSpike parameters and the injected current,
and two buttons choose the reversal potential of the rise phase (Na or Ca). The
text boxes set the neuron and the stimulation protocol.

The Playground simulates a single dendritic compartment with exactly the dSpike
rules of :meth:`.Dendrite.dspikes`, so a calibration found here behaves the same
in a Dendrify model. It does not use Brian. A dedicated engine
(:func:`~dendrify.playground.simulate_dspike_compartment`) reproduces the Brian
simulation of the same compartment to within 1e-12 V, which the test suite
checks, and is fast enough to update the plots while a slider moves.

To change the slider ranges or the neuron before launching, use
:meth:`~.Playground.set_slider_params` and :meth:`~.Playground.set_model_params`.
The time step is 0.1 ms by default and can be changed with
``pg.simulation_params['dt']``. For more information, please refer to the
:class:`Playground documentation <.Playground>`.


.. code-block:: python

    from dendrify import Playground

    # Create a Playground object
    pg = Playground()
    pg.run()  # timeit=True prints the simulation time


.. image:: _static/playground.png
   :align: center
