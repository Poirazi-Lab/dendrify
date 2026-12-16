Release notes
=============

Version 3.0.0
-------------
Dendrify 3.0 brings several improvements under the hood. Because of them, some
older scripts may need small changes, and models with dendritic spikes may give
slightly different results. See the :doc:`migration guide <migration>` for the details.

    * **New features**
      |br|

      - A conductance-based version of AdEx (``'cadex'``).
      - GABA\ :sub:`A` and GABA\ :sub:`B` synapses. GABA\ :sub:`B` synapses
        rise slowly and decay with a fast and a slow component.
      - Dendritic spikes work with any time step, and you can even change
        ``dt`` between runs.

      |br|

    * **Improvements and bug fixes**
      |br|

      - Fixed a bug that made the fall phase of dendritic spikes last one time
        step too long and start one time step too early.
      - The refractory period of a dendritic spike starts at its onset, and a
        dendritic spike can no longer restart while it is still active (it was
        possible in some edge cases).
      - Parameters set with ``add_params`` are no longer overwritten by default
        values. Values given to ``NeuronModel`` replace those of the
        compartments only when you actually set them.
      - ``config_dspikes`` changes only the parameters you pass to it.
      - ``config_dspikes`` raises an error for a dSpike name that no dendrite
        has. Before, it did nothing.
      - Common mistakes, such as a misspelled model name, give a clear error
        message instead of an unexpected result.
      - A model with noise prints a warning when it uses the ``'rk4'`` method,
        which shrinks the noise (see :doc:`known_issues`).
      - The second reset runs inside the NeuronGroup, so ``make_neurongroup``
        always returns just the group. It also works in Brian's C++ standalone
        mode and checks that the refractory period is longer than the spike
        width.

      |br|

    * **Documentation improvements**
      |br|

      - A rewritten :doc:`math library <api/models>` that covers every model and
        mechanism, with the names used in the code.
      - Updated tutorials, and new examples for GABA\ :sub:`A` and
        GABA\ :sub:`B` synapses and for conductance-based adaptation.
      - The examples are built automatically, so their figures always match the
        current code.
      - A new :doc:`known_issues` page and a :doc:`migration guide <migration>`.

      |br|

    * **Other**
      |br|

      - More than 200 automated tests check Dendrify against analytic results,
        an independent implementation of dendritic spikes, and stored reference
        results.
      - The tests run automatically against the latest Brian 2 release, and a
        new version is published on PyPI only if they pass.
      - Dendrify is now packaged with ``pyproject.toml``.
      - Dendrify needs Python 3.12 or newer and Brian 2 version 2.10.1 or newer,
        the oldest combination that passes all tests.

      |br|

    * **Contributions**
      |br|

      - Spyros Chavlis contributed the CAdEx model and ``replace_equations``
        for point neurons.

      |br|


Version 2.2.0
-------------
    * **New Feature: dSpike Playground**
      |br|
      Introducing a new graphical tool for interactively visualizing, exploring,
      and calibrating dendritic spikes in Dendrify. Check out the new
      example: :doc:`examples/playground` and the
      relevant :class:`documentation <.Playground>` for more details.

      |br|

    * **New Functionality: Model Customization**
      |br|
      Users can now fully customize the built-in models by adding new equations,
      replacing existing ones, and introducing new parameters. For more details,
      refer to the new tutorial: :doc:`tutorials/Dendrify_custom_models`.

      |br|

    * **Installation**
      |br| 
      By default, Dendrify now installs the latest versions of Brian 2,
      Matplotlib, and NetworkX. Learn more in the
      updated :doc:`installation guide <installation>`.

      |br|

    * **Documentation Improvements**
      |br|
      Key updates include:

      - Fixed a bug that prevented tutorials from rendering correctly.
      - Added new tutorials and examples.
      - Child classes now inherit documentation from parent classes.
      - Introduced a new section: :doc:`known_issues`.
      - Numerous aesthetic and language enhancements.

      |br|


Version 2.1.5
-------------
    * Ensured compatibility with Brian 2.7.1.
    * Improved tutorials and documentation

Version 2.1.4
-------------
    * Fixed a bug that raised an error when config_dspikes was called multiple times
      to configure different dSpike types. Thank you Tim Bax for discovering and
      reporting this issue.
    * Checked compatibility with Brian 2.7.0.
    * Added package metadata (e.g. dendrify.__version__ works now).
    * Minor documentation improvements.

Version 2.1.3
-------------
    * Changed package requirements to fix installation conflicts with Brian 2.6.0.

Version 2.1.2
-------------
    * Fixed a bug that could cause the wrong estimation of a somatic
      compartment's surface area.
    * Other minor improvements.

Version 2.1.1
-------------
    * A minor release to fix some bugs introduced by VS code auto-formatting. 

Version 2.1.0
-------------
    * Changed the order of dSpikes thresholding to be more compatible with other
      Brian 2 objects and increase overall simulation stability.
    * Added the cadIF model as an option to PointNeuronModel.
    * Completely redesigned the Library section of the documentation and added
      more mathematical descriptions for the all built-in Dendrify models.
    * Added many new code examples.
    * Minor improvements in the source code for better readability and maintainability.

Version 2.0.1
-------------
    * Added Integrate-and-Fire with conductance based adaptation (cadIF) model.

Version 2.0.0
-------------
    * New and improved implementation of dendritic spikes.
    * New PointNeuronModel class for creating point-neuron models.
    * New way for specifying the electrophysiological properties of neurons.
    * Significantly improved error catching and exception handling.
    * Fixed compatibility issues with Jupyter notebooks.
    * More stable and robust code overall.
    * Added tutorials and code examples.
    * Improved documentation page.
    * Added a support e-mail address.
    * Many minor improvements, bug fixes and quality of life improvements.
    * New logo.

    Special thanks to Marcel Stimberg, Spyros Chavlis, Nikos Malakasis, Christos
    Karageorgiou Kaneen and Elisavet Kapetanou for their valuable feedback
    and suggestions for improving Dendrify.


Version 1.0.9
-------------
    * Minor improvements.


Version 1.0.8
-------------
    * Improved documentation.
    * Minor improvements.


Version 1.0.5
-------------
    * Improved documentation.
    * Minor bug fixes.


Version 1.0.4
-------------
    * Redesigned documentation page.
    * Added more type hints.
    * Improved compatibility with older Python versions.
    * Minor bug fixes.


.. |br| raw:: html

     <br>




