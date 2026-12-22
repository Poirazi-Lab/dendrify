import logging
import re

import numpy as np
from brian2.units.fundamentalunits import Quantity, have_same_dimensions

_PACKAGE = 'dendrify'


class _OnlyWithoutRootHandlers(logging.Filter):
    """Let Dendrify's own handler print only when the application has not
    configured logging. Otherwise messages reach the application's handlers
    through normal propagation, and printing them here too would duplicate
    them."""

    def filter(self, record):
        return not logging.getLogger().handlers


def _configure_package_logger():
    package_logger = logging.getLogger(_PACKAGE)
    if any(getattr(h, '_dendrify_handler', False) for h in package_logger.handlers):
        return package_logger
    handler = logging.StreamHandler()
    handler._dendrify_handler = True
    handler.setLevel(logging.INFO)
    handler.setFormatter(logging.Formatter(
        '%(levelname)s [%(name)s:%(lineno)d]\n%(message)s\n'))
    handler.addFilter(_OnlyWithoutRootHandlers())
    package_logger.addHandler(handler)
    package_logger.setLevel(logging.INFO)
    return package_logger


def get_logger(name):
    """Return a logger for a Dendrify module.

    All module loggers are children of the ``'dendrify'`` logger, which owns a
    single handler. Messages are printed once, whether or not the application
    configures logging itself.

    Parameters
    ----------
    name : str
        The module name, as returned by ``__name__``.

    Returns
    -------
    logger : logging.Logger
    """
    _configure_package_logger()
    return logging.getLogger(name)


def check_units(value, unit, name):
    """Raise ValueError unless ``value`` is None or a Quantity with the
    dimensions of ``unit``."""
    if value is None:
        return
    if not (isinstance(value, Quantity) and have_same_dimensions(value, unit)):
        raise ValueError(
            f"'{name}' must be a quantity with the units of {unit!r} "
            f"(e.g. {unit!r}), got {value!r}."
        )


def same_value(a, b) -> bool:
    """True if two parameter values are equal, including their units."""
    try:
        return bool(have_same_dimensions(a, b)
                    and np.array_equal(np.asarray(a), np.asarray(b)))
    except Exception:
        return a == b


def check_new_params(params: dict, declared: dict):
    """Raise ValueError if ``add_params`` was given a parameter that is set
    elsewhere. ``declared`` maps such names to the place that sets them."""
    for name in params:
        if name in declared:
            raise ValueError(
                f"add_params cannot set '{name}'. Set it with "
                f"{declared[name]} instead. add_params only adds parameters "
                "that are not set elsewhere.")


def check_not_added(added, names, where: str):
    """Raise ValueError if a parameter that is about to be set in ``where``
    was already added with ``add_params``."""
    for name in names:
        if name in (added or {}):
            raise ValueError(
                f"'{name}' was already added with add_params. Set it only "
                f"once, with {where}.")


def inject_current(equations: str, owner: str, term: str) -> str:
    """Add ``term`` to the total current of a compartment.

    The total current line has the form ``I<suffix> = I_ext<suffix> ...``.
    Raises ValueError if that pattern is not found exactly once, which happens
    when custom equations no longer contain it; otherwise the new current
    would be defined but never added to the membrane equation.

    Parameters
    ----------
    equations : str
        The equations of the compartment (or point neuron).
    owner : str
        The compartment name, or '' for a point neuron.
    term : str
        The text appended after ``' + '``.
    """
    anchor = f"= I_ext_{owner}" if owner else "= I_ext"
    pattern = re.compile(re.escape(anchor) + r"(?![A-Za-z0-9_])")
    if len(pattern.findall(equations)) != 1:
        where = f"compartment '{owner}'" if owner else "the point neuron model"
        raise ValueError(
            f"Could not add '{term.strip()}' to {where}: its equations must "
            f"contain exactly one line of the form 'I... {anchor} ...' "
            "(the line that sums all currents). If you replaced the default "
            "equations, keep that line."
        )
    return pattern.sub(lambda m: f"{anchor} + {term}", equations, count=1)


class DimensionlessCompartmentError(Exception):
    """
    Raise this error when an operation that is invalid for dimensionless
    compartments is performed.
    """
    pass


class DuplicateEquationsError(Exception):
    """
    Raise this error when a user tries to add the same equations twice.
    """
    pass
