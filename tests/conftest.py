"""Shared pytest configuration for the Dendrify test suite.

Every test starts from a clean Brian2 state (numpy target, dt = 0.1 ms) and
gets Dendrify's global DEFAULT_PARAMS restored afterwards, because they are
mutable module-level state that a single test could otherwise leak.
"""
import copy

import matplotlib

matplotlib.use("Agg")  # headless: Playground and as_graph must not open windows

import brian2 as b  # noqa: E402
import pytest  # noqa: E402

from dendrify.ephysproperties import EphysProperties  # noqa: E402

DT = 0.1 * b.ms


def pytest_addoption(parser):
    parser.addoption(
        "--update-golden",
        action="store_true",
        default=False,
        help="Regenerate the golden-master reference files instead of comparing.",
    )


@pytest.fixture(autouse=True)
def clean_brian_state():
    b.start_scope()
    b.prefs.codegen.target = "numpy"
    b.defaultclock.dt = DT
    saved_defaults = copy.deepcopy(EphysProperties.DEFAULT_PARAMS)
    yield
    # Restore in place: default_params() hands out this very dict object.
    EphysProperties.DEFAULT_PARAMS.clear()
    EphysProperties.DEFAULT_PARAMS.update(saved_defaults)
    b.defaultclock.dt = DT
    b.prefs.codegen.target = "numpy"
