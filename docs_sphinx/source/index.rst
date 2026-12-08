:layout: landing

Dendrify
========

.. raw:: html
   :file: _hero_logo.html

.. rst-class:: lead

Adding dendrites to spiking neural networks in Brian 2

.. raw:: html

   <div class="buttons docutils container">
   <p><a class="reference external" href="https://doi.org/10.1038/s41467-022-35747-8" rel="noopener" target="_blank">Paper</a>
   <a class="reference external" href="https://github.com/Poirazi-Lab/dendrify" rel="noopener" target="_blank"><svg version="1.1" width="1.2em" height="1.2em" class="sd-octicon sd-octicon-mark-github" viewBox="0 0 16 16" aria-hidden="true"><path d="M6.766 11.328c-2.063-.25-3.516-1.734-3.516-3.656 0-.781.281-1.625.75-2.188-.203-.515-.172-1.609.063-2.062.625-.078 1.468.25 1.968.703.594-.187 1.219-.281 1.985-.281.765 0 1.39.094 1.953.265.484-.437 1.344-.765 1.969-.687.218.422.25 1.515.046 2.047.5.593.766 1.39.766 2.203 0 1.922-1.453 3.375-3.547 3.64.531.344.89 1.094.89 1.954v1.625c0 .468.391.734.86.547C13.781 14.359 16 11.53 16 8.03 16 3.61 12.406 0 7.984 0 3.563 0 0 3.61 0 8.031a7.88 7.88 0 0 0 5.172 7.422c.422.156.828-.125.828-.547v-1.25c-.219.094-.5.156-.75.156-1.031 0-1.64-.562-2.078-1.609-.172-.422-.36-.672-.719-.719-.187-.015-.25-.093-.25-.187 0-.188.313-.328.625-.328.453 0 .844.281 1.25.86.313.452.64.655 1.031.655s.641-.14 1-.5c.266-.265.47-.5.657-.656"></path></svg> GitHub</a></p>
   </div>

Neuronal dendrites play a crucial role in shaping how individual neurons process
synaptic information, yet their contributions to network-level functions remain
largely underexplored. While current spiking neural networks (SNNs) often
oversimplify or neglect essential dendritic properties, circuit models with
morphologically detailed neuron representations are computationally expensive,
limiting their practicality for large-scale network simulations.

To address these challenges, we introduce Dendrify, a free and open-source Python
package designed to work seamlessly with the :doc:`Brian 2 simulator <brian2:index>`.
Dendrify enables users to generate reduced compartmental neuron models with
biologically relevant dendritic and synaptic properties using simple commands.
These models strike a good balance between flexibility, performance, and accuracy,
making it possible to study the impact of dendrites on network-level functions.


.. image:: _static/intro.png
   :width: 75 %
   :align: center
   :class: light-only

.. image:: _static/intro_dark.png
   :width: 75 %
   :align: center
   :class: dark-only


.. admonition:: Citation
   :class: note

   If you find Dendrify useful in your research, please consider citing our
   introductory article:|br|
   **Introducing the Dendrify framework for incorporating dendrites to spiking neural networks** |br|
   M Pagkalos, S Chavlis, P Poirazi |br|
   DOI: https://doi.org/10.1038/s41467-022-35747-8 |br|

.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Getting started
   
   installation
   changelog
   migration


.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Tutorials
   
   tutorials/Dendrify_101
   tutorials/Dendrify_simulations
   tutorials/Dendrify_custom_models


.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Examples
   
   examples/playground
   examples/compartmental
   examples/point
   examples/synapses
   examples/validation



.. toctree::
   :hidden:
   :maxdepth: 2
   :caption: Reference

   api/classes
   api/functions
   api/models
   genindex


.. toctree::
   :hidden:
   :maxdepth: 1
   :caption: Resources

   support
   known_issues
   papers
   code_of_conduct


.. |br| raw:: html

     <br>
