:tocdepth: 2

Release notes
=============

Version 3.0.0
-------------

Important note
~~~~~~~~~~~~~~
Apart from its new features, Dendrify 3.0 brings several improvements and bug
fixes under the hood. Because of them, some older scripts may need small changes,
and some models, mostly those with dendritic spikes, may give slightly different
results. See the :doc:`migration guide <migration>` for the details.

New features
~~~~~~~~~~~~
- **CAdEx model.** A new somatic model, the Conductance-based Adaptive
  Exponential Integrate-and-Fire (``'cadex'``).
- **GABA**\ :sub:`B` **synapses.** They rise slowly and decay with a fast and a
  slow component.
- **Support for variable dt.** Dendritic spikes keep their set durations at any
  ``dt``, even when it changes between runs.
- **Custom events.** ``NeuronModel.make_neurongroup`` accepts your own Brian
  events with the new argument ``events``, next to the dendritic spikes.
- **Shared compartment properties.** With ``shared_params=True``, a
  ``NeuronModel`` checks that all compartments use its values, e.g. the same
  ``v_rest``.

Improvements and bug fixes
~~~~~~~~~~~~~~~~~~~~~~~~~~
- Fixed the fall phase of dendritic spikes, which lasted one time step too long
  and started one step too early.
- The refractory period of a dendritic spike counts from its onset, and a
  dendritic spike can no longer restart while it is active.
- Values given to ``NeuronModel`` apply only to compartments that do not have
  their own, instead of replacing them.
- ``add_params`` only adds parameters. A value that has its own argument, such as
  ``v_rest``, raises an error that shows where to set it.
- ``config_dspikes`` changes only the parameters you pass to it, and raises an
  error for a dSpike name that no dendrite has.
- Common mistakes, such as a misspelled model name, raise a clear error instead
  of giving an unexpected result.
- With noise, the ``'rk4'`` method prints a warning, because it shrinks the
  noise (see :doc:`known_issues`).
- The second reset runs inside the NeuronGroup, so ``make_neurongroup`` returns
  only the group. It works in C++ standalone mode and checks that the
  refractory period exceeds the spike width.
- Dendrites are by default passive, so their active behaviour comes only from
  dSpikes. Somatic models such as ``'adex'`` raise an error in a dendrite.
- The ``'GABA'`` synapse is now called ``'GABA_A'``, with the same kinetics and
  the reversal potential ``E_GABA_A``, next to the new ``'GABA_B'``.
- In compartmental models, the variables and parameters of ``'cadIF'`` carry
  the compartment name, like those of every other model. The new parameter
  ``gamma_A`` sets the steepness of its subthreshold adaptation (default 1/mV,
  as before).
- The :doc:`dSpike Playground <examples/playground>` chooses the rise reversal
  potential (Na or Ca) with two buttons instead of a slider.

Documentation improvements
~~~~~~~~~~~~~~~~~~~~~~~~~~
- A redesigned website with a new layout and navigation.
- A rewritten :doc:`math library <api/models>` covering every model and
  mechanism, with the names used in the code.
- Updated tutorials, and new examples for GABA\ :sub:`A` and GABA\ :sub:`B`
  synapses and conductance-based adaptation.
- The examples are built automatically, so their figures always match the code.
- New pages for :doc:`known issues <known_issues>` and
  :doc:`migration from Dendrify 2 <migration>`.

Other
~~~~~
- Automated tests with 99% code coverage check Dendrify against analytic
  results, an independent dSpike implementation and stored reference results.
- The tests run on every change and every week, with the oldest and newest
  supported Brian 2, and a release reaches PyPI only if they pass.
- Requires **Python >= 3.12** and **Brian 2 >= 2.10.1**, the oldest combination
  that passes all tests.

Contributions
~~~~~~~~~~~~~
- Spyridon Chavlis (`@spirosChv <https://github.com/spirosChv>`_) contributed the
  CAdEx model and ``replace_equations`` for point neurons.


Version 2.2.0
-------------
New Feature: dSpike Playground
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Introducing a new graphical tool for interactively visualizing, exploring,
and calibrating dendritic spikes in Dendrify. Check out the new
example: :doc:`examples/playground` and the
relevant :class:`documentation <.Playground>` for more details.

New Functionality: Model Customization
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Users can now fully customize the built-in models by adding new equations,
replacing existing ones, and introducing new parameters. For more details,
refer to the new tutorial: :doc:`tutorials/Dendrify_custom_models`.

Installation
~~~~~~~~~~~~
By default, Dendrify now installs the latest versions of Brian 2,
Matplotlib, and NetworkX. Learn more in the
updated :doc:`installation guide <installation>`.

Documentation Improvements
~~~~~~~~~~~~~~~~~~~~~~~~~~
Key updates include:

- Fixed a bug that prevented tutorials from rendering correctly.
- Added new tutorials and examples.
- Child classes now inherit documentation from parent classes.
- Introduced a new section: :doc:`known_issues`.
- Numerous aesthetic and language enhancements.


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

Special thanks to Marcel Stimberg, Spyridon Chavlis, Nikos Malakasis, Christos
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
