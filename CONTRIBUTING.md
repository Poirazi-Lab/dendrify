# Contributing to Dendrify

To work on Dendrify, install it from its repository in editable mode, together
with the tools for testing:

```
git clone https://github.com/Poirazi-Lab/dendrify.git
cd dendrify
pip install -e ".[test]"
```

Then run the tests with `pytest`:

```
pytest -m "not slow"   # unit, physics and regression tests
pytest -m slow         # all examples and the Cython and C++ standalone backends
```

The tests compare simulations with analytic results, with an independent
implementation of the dSpike mechanism and with stored reference results of
models like those of the examples, so changes in their output are detected.

To build the documentation, install the documentation tools and the
[pandoc](https://pandoc.org/installing.html) program, then run `make html`.
The build also runs every example and creates its page and figure. After a
change in the package, `make notebooks` re-runs the tutorials:

```
pip install -e ".[docs]"
cd docs_sphinx
make html
make notebooks
```
