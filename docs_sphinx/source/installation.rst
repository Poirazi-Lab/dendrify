Installation
============

Dendrify is available on the Python Package Index (PyPI): https://pypi.org/project/dendrify.
The easiest way to install it is through ``pip``, using the command::
  
  pip install dendrify

This command also installs Brian 2, Matplotlib and NetworkX. Dendrify needs
**Python >= 3.12** and **Brian 2 >= 2.10.1**. With an older Python, pip installs
Dendrify 2.2 instead. To install Dendrify without its dependencies, use the
command::

  pip install dendrify --no-deps

Dependencies
------------

* :doc:`Brian 2 <brian2:index>` (required) is a simulator for
  spiking neural networks. It is written in Python and is available
  on almost all platforms. Brian is designed to be easy to learn and use,
  highly flexible, and easily extensible.
  
  * :doc:`Brian 2 installation guidelines <brian2:introduction/install>`


* :doc:`Matplotlib <matplotlib:index>` is a comprehensive Python library for
  creating static, animated, and interactive visualizations. Dendrify uses it for
  the dSpike Playground and to draw models with ``as_graph``.


* :doc:`NetworkX <networkx:index>` is a Python package for the creation,
  manipulation, and study of the structure, dynamics, and functions of complex
  networks. Dendrify uses it to draw multicompartmental models as graphs with
  ``as_graph``.


GPU support
-----------
Dendrify is compatible with :doc:`Brian2CUDA <brian2cuda:index>`,
a Python package for simulating spiking neural networks on graphics processing
units (GPUs). Brian2CUDA is an extension of Brian2 that uses the code generation
system of the latter to generate simulation code in C++/CUDA, which is then
executed on NVIDIA GPUs.

* :doc:`Brian2CUDA installation guidelines <brian2cuda:introduction/install>`


For developers
--------------
To install Dendrify from its repository, run the tests or build this
documentation, see the `contributing guide
<https://github.com/Poirazi-Lab/dendrify/blob/main/CONTRIBUTING.md>`_ on GitHub.
