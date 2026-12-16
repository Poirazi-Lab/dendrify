Installation
============

Dendrify is available on the Python Package Index (PyPI): https://pypi.org/project/dendrify.
The easiest way to install it is through ``pip``, using the command::
  
  pip install dendrify

This command will automatically install the latest version of Brian 2 and other
optional dependencies (recommended for most users). Dendrify needs Python 3.12 or
newer and Brian 2 version 2.10.1 or newer. With an older Python, pip installs
Dendrify 2.2 instead. If you prefer to install Dendrify without any of its
dependencies, you can use the command::

  pip install dendrify --no-deps

Dependencies
------------

* :doc:`Brian 2 <brian2:index>` (required) is a simulator for
  spiking neural networks. It is written in Python and is available
  on almost all platforms. Brian is designed to be easy to learn and use,
  highly flexible, and easily extensible.
  
  * :doc:`Brian 2 installation guidelines <brian2:introduction/install>`


* :doc:`Matplotlib <matplotlib:index>` (optional) is a comprehensive Python
  library for creating static, animated, and interactive visualizations. If you 
  wish to use dSpike Playground, you can install it using the command::

    pip install matplotlib


* :doc:`Networkx <networkx:index>` (optional) is a Python package for the creation,
  manipulation, and study of the structure, dynamics, and functions of complex
  networks. If you wish to create graph-like representations of multicompartmental
  models, you can install it with the command::

    pip install networkx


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
To work on Dendrify, install it from its repository in editable mode, together
with the tools for testing::

  git clone https://github.com/Poirazi-Lab/dendrify.git
  cd dendrify
  pip install -e ".[test]"

Then run the tests with ``pytest``::

  pytest -m "not slow"   # unit, physics and regression tests
  pytest -m slow         # all examples and the Cython and C++ standalone backends

The tests compare simulations with analytic results, with an independent
implementation of the dSpike mechanism and with stored reference results of
models like those of the examples, so changes in their output are detected.

To build this documentation, install the documentation tools and the
`pandoc <https://pandoc.org/installing.html>`_ program, then run ``make html``.
The build also runs every example and creates its page and figure. After a
change in the package, ``make notebooks`` re-runs the tutorials::

  pip install -e ".[docs]"
  cd docs_sphinx
  make html
  make notebooks
