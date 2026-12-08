Validation tests
================

.. grid:: 1 1 2 2
   :gutter: 3
   :class-row: examples

   .. grid-item-card:: Input resistance
      :link: val_rinput
      :link-type: doc

      Measure the input resistance and how it changes with the leak conductance.

   .. grid-item-card:: Frequency-current curve
      :link: val_fi_curve
      :link-type: doc

      The somatic F-I curve of a two-compartment neuron, in one vectorized run.

   .. grid-item-card:: Membrane time constant
      :link: val_tau
      :link-type: doc

      Measure the membrane time constant from the response to a small current pulse.

   .. grid-item-card:: Dendritic attenuation
      :link: val_dendritic_attenuation
      :link-type: doc

      How the response to a long current pulse at the soma attenuates along the dendrites.

   .. grid-item-card:: Dendritic I/O curve
      :link: val_dendritic_io
      :link-type: doc

      Observed vs expected depolarization, with passive and active dendrites.

.. toctree::
   :hidden:

   val_rinput
   val_fi_curve
   val_tau
   val_dendritic_attenuation
   val_dendritic_io
