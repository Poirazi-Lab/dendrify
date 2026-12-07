"""Small helpers shared by the tests."""
import numpy as np
from brian2.units.fundamentalunits import have_same_dimensions


def assert_quantity_close(actual, expected, rtol=1e-12):
    """Unit-aware closeness check (pytest.approx does not handle Brian2 units)."""
    assert have_same_dimensions(actual, expected), f"{actual!r} vs {expected!r}: units differ"
    np.testing.assert_allclose(np.asarray(actual), np.asarray(expected), rtol=rtol, atol=0)
