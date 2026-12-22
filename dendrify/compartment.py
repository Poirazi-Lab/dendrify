"""
This module defines the classes for different types of compartments in a neuron
model.

The `Compartment` class is a base class that provides the basic functionality for
a single compartment. It handles all differential equations and parameters needed
to describe a single compartment and any currents passing through it.

The `Soma` and `Dendrite` classes inherit from the `Compartment` class and represent
specific types of compartments.

Classes:
    Compartment: Represents a single compartment in a neuron model.
    Soma: Represents the somatic compartment in a neuron model.
    Dendrite: Represents a dendritic compartment in a neuron model.
"""

from __future__ import annotations

import pprint as pp
from typing import Optional, Union

import numpy as np
from brian2.units import Quantity, amp, ms, pA, second, siemens, volt

from .ephysproperties import EphysProperties
from .equations import (MEMBRANE_MODELS, SYNAPTIC_CHANNELS, library,
                        library_point, model_defaults)
from .utils import (DimensionlessCompartmentError, DuplicateEquationsError,
                    check_new_params, check_not_added, check_units, get_logger,
                    inject_current)

logger = get_logger(__name__)



def synapse_template_key(channel, g, t_rise, t_decay, scale_g,
                         t_decay_slow=None, fast_fraction=None):
    """Validate the arguments of ``synapse()`` and return the library key of
    the synaptic model: ``channel`` (instant rise), ``channel + '_rd'``
    (rise and decay kinetics), or for GABA_B ``'GABA_B'`` (one decay) and
    ``'GABA_B_slow'`` (fast and slow decay)."""
    if channel == 'GABA':
        raise ValueError(
            "The 'GABA' channel is now called 'GABA_A', with the same kinetics. "
            "Its variables end in _GABA_A_<tag> and its reversal potential is "
            "E_GABA_A.")
    if channel not in SYNAPTIC_CHANNELS:
        raise ValueError(
            f"Unknown synaptic channel '{channel}'. Available channels: "
            f"{', '.join(SYNAPTIC_CHANNELS)}."
        )
    check_units(g, siemens, 'g')
    check_units(t_rise, second, 't_rise')
    check_units(t_decay, second, 't_decay')
    check_units(t_decay_slow, second, 't_decay_slow')
    if channel == 'GABA_B':
        return _gaba_b_key(t_rise, t_decay, t_decay_slow, fast_fraction, g,
                           scale_g)
    if t_decay_slow is not None or fast_fraction is not None:
        raise ValueError(
            "'t_decay_slow' and 'fast_fraction' are only available for the "
            f"'GABA_B' channel, not for '{channel}'.")
    if t_rise is not None:
        if t_decay is None:
            raise ValueError(
                "'t_rise' was given without 't_decay'. Provide both for rise "
                "and decay kinetics, or only 't_decay' for an instant rise."
            )
        if t_rise <= 0*second:
            raise ValueError(
                "'t_rise' must be positive. For an instant rise, omit it.")
        if scale_g and t_rise == t_decay:
            raise ValueError(
                "scale_g=True needs t_rise != t_decay (the normalisation "
                "factor is undefined when they are equal).")
    if scale_g and (g is None or t_rise is None or t_decay is None):
        logger.warning(
            "scale_g=True has no effect: it needs g, t_rise and t_decay.")
    return f"{channel}_rd" if t_rise is not None else channel


def _gaba_b_key(t_rise, t_decay, t_decay_slow, fast_fraction, g, scale_g):
    """Validate the GABA_B arguments (see ``synapse_template_key``)."""
    if t_rise is None or t_decay is None:
        raise ValueError(
            "The 'GABA_B' channel needs both 't_rise' and 't_decay' "
            "(and optionally 't_decay_slow').")
    for value, name in ((t_rise, 't_rise'), (t_decay, 't_decay')):
        if value <= 0*second:
            raise ValueError(f"'{name}' must be positive.")
    if t_decay_slow is None:
        if fast_fraction is not None:
            raise ValueError(
                "'fast_fraction' needs 't_decay_slow': without a slow "
                "component all of the conductance decays with 't_decay'.")
        key = 'GABA_B'
    else:
        if not t_decay_slow > t_decay:
            raise ValueError(
                "'t_decay_slow' must be longer than 't_decay' (the fast "
                "decay).")
        if fast_fraction is not None and not 0 <= fast_fraction <= 1:
            raise ValueError("'fast_fraction' must be between 0 and 1.")
        key = 'GABA_B_slow'
    if scale_g and g is None:
        logger.warning("scale_g=True has no effect: it needs g.")
    return key


def gaba_b_kernel(t, t_rise, t_decay, t_decay_slow=None, fast_fraction=0.8):
    """The GABA_B conductance after one presynaptic spike at t = 0, relative
    to g (Gerstner et al. 2014, Neuronal Dynamics, Eq. 3.3).

    Parameters
    ----------
    t, t_rise, t_decay, t_decay_slow : :class:`~brian2.units.fundamentalunits.Quantity`
        Time(s) after the spike and the time constants. Without
        ``t_decay_slow`` the kernel has a single decay.
    fast_fraction : float, optional
        Weight of the fast decay when ``t_decay_slow`` is given, by default
        ``0.8``.

    Returns
    -------
    numpy.ndarray or float
    """
    t = np.asarray(t / second, dtype=float)
    rise = 1 - np.exp(-t / float(t_rise / second))
    decay = np.exp(-t / float(t_decay / second))
    if t_decay_slow is not None:
        decay = (fast_fraction * decay + (1 - fast_fraction)
                 * np.exp(-t / float(t_decay_slow / second)))
    return np.where(t >= 0, rise * decay, 0.0)


def gaba_b_peak(t_rise, t_decay, t_decay_slow=None, fast_fraction=0.8):
    """Peak of :func:`gaba_b_kernel` (found numerically)."""
    longest = t_decay if t_decay_slow is None else t_decay_slow
    t_end = float((t_rise + 10 * longest) / second)
    grid = np.linspace(0.0, t_end, 200001)
    kernel = gaba_b_kernel(grid * second, t_rise, t_decay, t_decay_slow,
                           fast_fraction)
    i = int(np.argmax(kernel))
    lo, hi = grid[max(i - 1, 0)], grid[min(i + 1, len(grid) - 1)]
    golden = (np.sqrt(5) - 1) / 2
    for _ in range(100):      # golden-section refinement around the maximum
        a = hi - golden * (hi - lo)
        b = lo + golden * (hi - lo)
        ka, kb = (gaba_b_kernel(x * second, t_rise, t_decay, t_decay_slow,
                                fast_fraction) for x in (a, b))
        if ka < kb:
            lo = a
        else:
            hi = b
    return float(gaba_b_kernel((lo + hi) / 2 * second, t_rise, t_decay,
                               t_decay_slow, fast_fraction))


_DUPLICATE_HINT = (
    "\nYou might also see this error if you are using Jupyter/iPython, which "
    "keeps variables in memory: restart the kernel and run your code again. "
    "If the problem persists, please report it at "
    "https://github.com/Poirazi-Lab/dendrify/issues."
)


def add_synapse(holder, owner: str, channel: str, tag: str, g, t_rise,
                t_decay, scale_g: bool, t_decay_slow=None, fast_fraction=None):
    """Add synaptic equations and parameters to a compartment (``owner`` is
    its name) or to a point-neuron model (``owner`` is ''). Shared by
    :meth:`Compartment.synapse` and :meth:`.PointNeuronModel.synapse`."""
    sfx = f'_{owner}' if owner else ''
    synapse_id = f"{channel}_{tag}{sfx}"
    holder._synapses = holder._synapses or []
    if synapse_id in holder._synapses:
        where = f"'{owner}'" if owner else "the model"
        raise DuplicateEquationsError(
            f"The equations of '{channel}_{tag}' have already been added to "
            f"{where}. Please use a different combination of [channel, tag] "
            "when calling synapse() multiple times." + _DUPLICATE_HINT)

    key = synapse_template_key(channel, g, t_rise, t_decay, scale_g,
                               t_decay_slow, fast_fraction)
    params = {}
    if g is not None:
        params[f'g_{channel}_{tag}{sfx}'] = g
    if t_rise is not None:
        params[f't_{channel}_rise_{tag}{sfx}'] = t_rise
    if t_decay is not None:
        params[f't_{channel}_decay_{tag}{sfx}'] = t_decay
    if key == 'GABA_B_slow':
        if fast_fraction is None:
            fast_fraction = 0.8       # Gerstner et al. 2014, Eq. 3.3
        params[f't_GABA_B_decay_slow_{tag}{sfx}'] = t_decay_slow
        params[f'frac_GABA_B_{tag}{sfx}'] = fast_fraction
    if scale_g and g is not None:
        if key.endswith('_rd'):
            params[f'g_{channel}_{tag}{sfx}'] *= Compartment.g_norm_factor(t_rise, t_decay)
        elif channel == 'GABA_B':
            peak = gaba_b_peak(t_rise, t_decay, t_decay_slow,
                               fast_fraction if fast_fraction is not None else 0.8)
            params[f'g_GABA_B_{tag}{sfx}'] = g / peak
    check_not_added(holder._extra_params, params, 'synapse()')

    if owner:
        current_eqs = library[key].format(owner, tag)
    else:
        current_eqs = library_point[key].format(tag)
    current_name = f'I_{channel}_{tag}{sfx}'
    holder._equations = inject_current(holder._equations, owner, current_name)
    holder._equations += '\n' + current_eqs

    # No argument sets the weight, so add_params can change it.
    weight = {f'w_{channel}_{tag}{sfx}': 1.0}
    holder._params = {**(holder._params or {}), **weight, **params}
    holder._declared.update(dict.fromkeys(params, 'synapse()'))
    holder._synapses.append(synapse_id)


def add_noise(holder, owner: str, tau, sigma, mean):
    """Add an Ornstein-Uhlenbeck noise current to a compartment (``owner`` is
    its name) or to a point-neuron model (``owner`` is '')."""
    check_units(tau, second, 'tau')
    check_units(sigma, amp, 'sigma')
    check_units(mean, amp, 'mean')
    sfx = f'_{owner}' if owner else ''
    noise_current = f'I_noise{sfx}'
    if noise_current in holder.equations:
        where = f"'{owner}'" if owner else "the model"
        raise DuplicateEquationsError(
            f"The equations of '{noise_current}' have already been added to "
            f"{where}." + _DUPLICATE_HINT)
    params = {f'tau_noise{sfx}': tau, f'sigma_noise{sfx}': sigma,
              f'mean_noise{sfx}': mean}
    check_not_added(holder._extra_params, params, 'noise()')
    noise_eqs = library['noise'].format(owner) if owner else library_point['noise']
    holder._equations = inject_current(holder._equations, owner, noise_current)
    holder._equations += '\n' + noise_eqs
    holder._params = {**(holder._params or {}), **params}
    holder._declared.update(dict.fromkeys(params, 'noise()'))


class Compartment:
    """
    A class that automatically generates and handles all differential
    equations and parameters needed to describe a single compartment and
    any currents (synaptic, dendritic, noise) passing through it.

    Parameters
    ----------

    name : str
        A unique name used to tag compartment-specific equations and parameters.
        It is also used to distinguish the various compartments belonging to the
        same :class:`.NeuronModel`.
    model : str, optional
        A keyword for accessing Dendrify's library models. Available options:
        ``'passive'`` (default), ``'leakyIF'``, ``'adaptiveIF'``, ``'adex'``,
        ``'cadex'``, ``'cadIF'``. To customise a model, start from one of these and use
        :meth:`add_equations` / :meth:`replace_equations`.
    length : ~brian2.units.fundamentalunits.Quantity, optional
        A compartment's length.
    diameter : ~brian2.units.fundamentalunits.Quantity, optional
        A compartment's diameter.
    cm : ~brian2.units.fundamentalunits.Quantity, optional
        Specific capacitance (usually μF / cm^2).
    gl : ~brian2.units.fundamentalunits.Quantity, optional
        Specific leakage conductance (usually μS / cm^2).
    cm_abs : ~brian2.units.fundamentalunits.Quantity, optional
        Absolute capacitance (usually pF).
    gl_abs : ~brian2.units.fundamentalunits.Quantity, optional
        Absolute leakage conductance (usually nS).
    r_axial : ~brian2.units.fundamentalunits.Quantity, optional
        Axial resistance (usually Ohm * cm).
    v_rest : ~brian2.units.fundamentalunits.Quantity, optional
        Resting membrane voltage.
    scale_factor : float, optional
        A global area scale factor, by default ``1.0``.
    spine_factor : float, optional
        A dendritic area scale factor to account for spines, by default ``1.0``.

    Examples
    --------
    >>> # specifying equations only:
    >>> compX = Compartment('nameX', 'leakyIF')
    >>> # specifying equations and ephys properties:
    >>> compY = Compartment('nameY', 'adaptiveIF', length=100*um, diameter=1*um,
    >>>                     cm=1*uF/(cm**2), gl=50*uS/(cm**2))
    >>> # specifying equations and absolute ephys properties:
    >>> compY = Compartment('nameZ', 'adaptiveIF', cm_abs=100*pF, gl_abs=20*nS)
    """

    def __init__(
        self,
        name: str,
        model: str = 'passive',
        length: Optional[Quantity] = None,
        diameter: Optional[Quantity] = None,
        cm: Optional[Quantity] = None,
        gl: Optional[Quantity] = None,
        cm_abs: Optional[Quantity] = None,
        gl_abs: Optional[Quantity] = None,
        r_axial: Optional[Quantity] = None,
        v_rest: Optional[Quantity] = None,
        scale_factor: Optional[float] = None,
        spine_factor: Optional[float] = None
    ):
        self.name = name
        self._equations = None
        self._params = None         # set by Dendrify (synapses, noise, ...)
        self._extra_params = None   # added by the user with add_params
        self._declared = {}         # name -> method that set it (synapse, noise)
        self._connections = None
        self._synapses = None
        # Add membrane equations:
        self._create_equations(model)
        # Keep track of electrophysiological properties:
        self._ephys_object = EphysProperties(
            name=self.name,
            length=length,
            diameter=diameter,
            cm=cm,
            gl=gl,
            cm_abs=cm_abs,
            gl_abs=gl_abs,
            r_axial=r_axial,
            v_rest=v_rest,
            scale_factor=scale_factor,
            spine_factor=spine_factor
        )

    def __str__(self):
        equations = self.equations
        parameters = pp.pformat(self.parameters)
        user = pp.pformat(self._ephys_object.__dict__)
        txt = (f"\nOBJECT\n{6*'-'}\n{self.__class__}\n\n\n"
               f"EQUATIONS\n{9*'-'}\n{equations}\n\n\n"
               f"PARAMETERS\n{10*'-'}\n{parameters}\n\n\n"
               f"USER PARAMETERS\n{15*'-'}\n{user}")
        return txt

    def _create_equations(self, model: str):
        """
        Adds equations to a compartment.

        Parameters
        ----------
        model : str
        """
        if model not in MEMBRANE_MODELS:
            raise ValueError(
                f"Unknown model '{model}' for '{self.name}'. Available models: "
                f"{', '.join(MEMBRANE_MODELS)}."
            )
        self._equations = library[model].format('_'+self.name)
        defaults = model_defaults(model, '_'+self.name)
        if defaults:
            self._params = {**defaults, **(self._params or {})}

    def connect(self,
                other: Compartment,
                g: Union[Quantity, str] = 'half_cylinders'):
        """
        Connects two compartments (electrical coupling).

        Parameters
        ----------
        other : Compartment
            Another compartment.
        g : str or :class:`~brian2.units.fundamentalunits.Quantity`, optional
            The coupling conductance. It can be set explicitly or calculated
            automatically (provided all necessary parameters exist).
            Available options: ``'half_cylinders'`` (default),
            ``'cylinder_<compartment name>'``.

        Warning
        -------
        The automatic approaches require that both compartments to be connected
        have specified **length**, **diameter** and **axial resistance**.

        Examples
        --------
        >>> compX, compY = Compartment('x', **kwargs), Compartment('y', **kwargs)
        >>> # explicit approach:
        >>> compX.connect(compY, g=10*nS)
        >>> # half cylinders (default):
        >>> compX.connect(compY)
        >>> # cylinder of one compartment:
        >>> compX.connect(compY, g='cylinder_x')
        """

        # Prohibit connecting compartments with the same name
        if self.name == other.name:
            raise ValueError(
                "Cannot connect compartments with the same name.\n")
        if (self.dimensionless or other.dimensionless) and isinstance(g, str):
            raise DimensionlessCompartmentError(
                ("Cannot automatically calculate the coupling \nconductance of "
                 "dimensionless compartments. To resolve this error, perform\n"
                 "one of the following:\n\n"
                 f"1. Provide [length, diameter, r_axial] for both '{self.name}'"
                 f" and '{other.name}'.\n\n"
                 f"2. Turn both compartment into dimensionless by providing only"
                 " values for \n   [cm_abs, gl_abs] and then connect them using "
                 "an exact coupling conductance."
                 )
            )

        # Validate the conductance option before changing any equations
        ctype, source = self._parse_coupling(other, g)
        g_to_self = f'g_{other.name}_{self.name}'
        g_to_other = f'g_{self.name}_{other.name}'
        for comp, name in ((self, g_to_self), (other, g_to_other)):
            check_not_added(comp._extra_params, [name],
                            'the connections of the NeuronModel')

        # Current from Comp2 -> Comp1
        forward_current = 'I_{1}_{0} = (V_{1}-V_{0}) * g_{1}_{0}  :amp'.format(
            self.name, other.name)
        # Current from Comp1 -> Comp2
        backward_current = 'I_{0}_{1} = (V_{0}-V_{1}) * g_{0}_{1}  :amp'.format(
            self.name, other.name)

        # Add them to their respective compartments and to the total current
        new_self = inject_current(self._equations + '\n' + forward_current,
                                  self.name, forward_current.split('=')[0])
        new_other = inject_current(other._equations + '\n' + backward_current,
                                   other.name, backward_current.split('=')[0])
        self._equations, other._equations = new_self, new_other

        if not self._connections:
            self._connections = []
        if not other._connections:
            other._connections = []

        if ctype == 'half_cylinders':
            self._connections.append((g_to_self, ctype, other._ephys_object))
            other._connections.append((g_to_other, ctype, self._ephys_object))
        else:  # 'user' (exact value) or 'cylinder' (of one compartment)
            self._connections.append((g_to_self, ctype, source))
            other._connections.append((g_to_other, ctype, source))

    def _parse_coupling(self, other: Compartment, g):
        """Validate a coupling option; return (type, value or ephys object)."""
        if isinstance(g, Quantity):
            check_units(g, siemens, 'g')
            return 'user', g
        if isinstance(g, str):
            if g == 'half_cylinders':
                return 'half_cylinders', None
            if g.startswith('cylinder_'):
                name = g[len('cylinder_'):]
                for comp in (self, other):
                    if comp.name == name:
                        return 'cylinder', comp._ephys_object
                raise ValueError(
                    f"Invalid coupling option '{g}': '{name}' is neither "
                    f"'{self.name}' nor '{other.name}'."
                )
        raise ValueError(
            f"Invalid coupling option {g!r} for '{self.name}' and "
            f"'{other.name}'. Use a conductance (e.g. 10*nS), "
            f"'half_cylinders', 'cylinder_{self.name}' or 'cylinder_{other.name}'."
        )

    def synapse(self, channel: str,
                tag: str,
                g: Optional[Quantity] = None,
                t_rise: Optional[Quantity] = None,
                t_decay: Optional[Quantity] = None,
                scale_g: bool = False,
                t_decay_slow: Optional[Quantity] = None,
                fast_fraction: Optional[float] = None):
        """
        Adds the equations and parameters of a synaptic current.

        With only ``t_decay``, the conductance rises instantly and decays
        exponentially. With ``t_rise`` and ``t_decay``, it is a difference of
        two exponentials (see `Modeling Synapses by Arnd Roth & Mark C. W. van
        Rossum <https://doi.org/10.7551/mitpress/9780262013277.003.0007>`_).
        The ``'GABA_B'`` channel follows Eq. 3.3 of Gerstner et al. (2014),
        `Neuronal Dynamics <https://neuronaldynamics.epfl.ch/online/Ch3.S1.html>`_:
        a rise followed by a fast and, optionally, a slow decay.

        A presynaptic spike is delivered by incrementing the variable
        ``s_<channel>_<tag>_<compartment>`` by one in the ``on_pre`` of a Brian
        :class:`~brian2.synapses.synapses.Synapses` object. The current is
        multiplied by the weight ``w_<channel>_<tag>_<compartment>`` (default 1).

        Parameters
        ----------
        channel : str
            Synaptic channel type. Available options: ``'AMPA'``, ``'NMDA'``,
            ``'GABA_A'`` and ``'GABA_B'``.
        tag : str
            A unique name to distinguish synapses of the same type.
        g : :class:`~brian2.units.fundamentalunits.Quantity`, optional
            Synaptic conductance. It is the peak conductance after one spike
            only for an instant rise, or with ``scale_g=True``. If omitted,
            give it later with :meth:`add_params`, under the name in the
            equations (e.g. ``g_AMPA_x_dend``).
        t_rise : :class:`~brian2.units.fundamentalunits.Quantity`, optional
            Rise time constant (required for ``'GABA_B'``).
        t_decay : :class:`~brian2.units.fundamentalunits.Quantity`, optional
            Decay time constant (the fast decay for ``'GABA_B'``, where it is
            required). If omitted, give it later with :meth:`add_params`
            (e.g. ``t_AMPA_decay_x_dend``).
        scale_g : bool, optional
            Scale the conductance so that its peak after one spike equals
            ``g``, when the synapse has rise kinetics, by default ``False``.
        t_decay_slow : :class:`~brian2.units.fundamentalunits.Quantity`, optional
            ``'GABA_B'`` only: time constant of the slow decay. It must be
            longer than ``t_decay``. Without it, the conductance has a single
            decay.
        fast_fraction : float, optional
            ``'GABA_B'`` only: weight of the fast decay, between 0 and 1, by
            default ``0.8`` when ``t_decay_slow`` is given.

        Examples
        --------
        >>> comp = Compartment('comp')
        >>> # an AMPA synapse with instant rise & exponential decay:
        >>> comp.synapse('AMPA', tag='X', g=1*nS, t_decay=5*ms)
        >>> # same channel, different conductance & source:
        >>> comp.synapse('AMPA', tag='Y', g=2*nS, t_decay=5*ms)
        >>> # a different channel with both rise & decay kinetics:
        >>> comp.synapse('NMDA', tag='X', g=1*nS, t_rise=5*ms, t_decay=50*ms)
        >>> # a GABA_B synapse with fast and slow decay:
        >>> comp.synapse('GABA_B', tag='X', g=1*nS, t_rise=40*ms,
        ...               t_decay=200*ms, t_decay_slow=750*ms)
        """

        add_synapse(self, self.name, channel, tag, g, t_rise, t_decay, scale_g,
                    t_decay_slow, fast_fraction)

    def noise(self, tau: Quantity = 20*ms, sigma: Quantity = 1*pA,
              mean: Quantity = 0*pA):
        """
        Adds a noise current that follows an Ornstein-Uhlenbeck process: it
        relaxes to ``mean`` with time constant ``tau`` and fluctuates with
        standard deviation ``sigma``. For more information see the Noise
        section of :doc:`brian2:user/models`.

        .. note::

           The noise term uses ``randn()``. It has the intended amplitude
           with the ``'euler'`` method (and with ``'rk2'``, ``'heun'``,
           ``'milstein'`` and ``'exponential_euler'``). ``'rk4'`` averages
           four random draws per step and reduces the amplitude to about
           0.53 of ``sigma``, so ``make_neurongroup`` prints a warning. To
           get the same noise as with ``'euler'``, multiply ``sigma`` by
           about 1.9. Brian's ``xi`` is not used
           because it currently assigns seeded random numbers to compartments
           in an order that can change between Python sessions. See
           :doc:`/known_issues`.

        Parameters
        ----------
        tau : :class:`~brian2.units.fundamentalunits.Quantity`, optional
            Time constant of the noise, by default ``20*ms``.
        sigma : :class:`~brian2.units.fundamentalunits.Quantity`, optional
            Standard deviation of the noise current, by default ``1*pA``.
        mean : :class:`~brian2.units.fundamentalunits.Quantity`, optional
            Mean of the noise current, by default ``0*pA``.
        """
        add_noise(self, self.name, tau, sigma, mean)

    def add_equations(self, eqs: str):
        """
        Adds custom equations to a compartment.

        Parameters
        ----------
        eqs : str
            A string of Brian-compatible equations to be added to the compartment.
        """
        if eqs in self._equations:
            logger.warning("The equations you are trying to add already exist in the compartment.")
        else:
            self._equations += '\n' + eqs

    def replace_equations(self, eqs_old: str, eqs_new: str):
        """
        Replaces a set of equations with new ones.

        Parameters
        ----------
        eqs_old : str
            The equations to be replaced.
        eqs_new : str
            The new equations.
        """
        if eqs_old in self._equations:
            self._equations = self._equations.replace(eqs_old, eqs_new)
        else:
            logger.warning(
                "The equations to be replaced are not found in the compartment."
                )

    def add_params(self, params_dict: dict):
        """
        Adds custom parameters to a compartment, e.g. those of an adaptive
        model or of custom equations.

        It only adds parameters. A value that is set elsewhere (``v_rest``,
        ``cm``, ``gl``, a coupling conductance, or an argument of
        :meth:`synapse`, :meth:`noise` or :meth:`.Dendrite.dspikes`) raises an
        error. Parameters that all compartments share, such as ``E_AMPA``, are
        set with :meth:`.NeuronModel.add_params`.

        Parameters
        ----------
        params_dict : dict
            A dictionary of parameters to be added to the compartment.
        """
        check_new_params(params_dict, self._declared_params())
        for name in params_dict:
            if name in EphysProperties.DEFAULT_PARAMS:
                raise ValueError(
                    f"'{name}' is shared by all compartments, so '{self.name}' "
                    "cannot have its own value. Set it once, with "
                    "NeuronModel.add_params.")
        self._extra_params = {**(self._extra_params or {}), **params_dict}

    def _declared_params(self) -> dict:
        """The parameters that are set elsewhere than in ``add_params``, and
        where (used in error messages)."""
        couplings = [name for name, *_ in self._connections or []]
        return {**self._ephys_object.declared_parameters(),
                **self._declared,
                **dict.fromkeys(couplings, 'the connections of the NeuronModel')}

    @property
    def parameters(self) -> dict:
        """
        Returns all the parameters that have been generated for a single
        compartment: the library defaults (see :func:`.default_params`), the
        values of the compartment's properties (``EL``, ``C``, ``gL``) and
        mechanisms, and those added with :meth:`add_params`.

        Returns
        -------
        dict
        """
        d_out = dict(EphysProperties.DEFAULT_PARAMS)
        d_out.update(self._resolved_parameters())
        return d_out

    def _resolved_parameters(self) -> dict:
        """The compartment's own parameters, without the library defaults.

        Every value is set in one place. The order matters only for the few
        that Dendrify fills in and no argument sets (synaptic weights and
        ``gamma_A``), which ``add_params`` can change."""
        d_out = self._ephys_object.derived_parameters()
        sources = [self._g_couples,
                   *(getattr(self, '_dspike_params', None) or {}).values(),
                   self._params, self._extra_params]
        for source in sources:
            d_out.update({k: v for k, v in (source or {}).items()
                          if v is not None})
        return d_out

    @property
    def area(self) -> Quantity:
        """
        Returns a compartment's surface area (open cylinder) based on its length
        and diameter.

        Returns
        -------
        :class:`~brian2.units.fundamentalunits.Quantity`
        """
        return self._ephys_object.area

    @property
    def capacitance(self) -> Quantity:
        """
        Returns a compartment's absolute capacitance.

        Returns
        -------
        :class:`~brian2.units.fundamentalunits.Quantity`
        """
        return self._ephys_object.capacitance

    @property
    def g_leakage(self) -> Quantity:
        """
        A compartment's absolute leakage conductance.

        Returns
        -------
        :class:`~brian2.units.fundamentalunits.Quantity`
        """
        return self._ephys_object.g_leakage

    @property
    def equations(self) -> str:
        """
        Returns all differential equations that describe a single compartment
        and the mechanisms that have been added to it.

        Returns
        -------
        str
        """
        return self._equations

    @property
    def _g_couples(self) -> Union[dict, None]:
        # If not _connections have been specified yet
        if not self._connections:
            return None

        d_out = {}
        for name, ctype, helper_ephys in self._connections:

            if ctype == 'half_cylinders':
                value = EphysProperties.g_couple(
                    self._ephys_object, helper_ephys)

            elif ctype == 'cylinder':
                value = helper_ephys.g_cylinder

            elif ctype == 'user':
                value = helper_ephys

            d_out[name] = value
        return d_out

    @staticmethod
    def g_norm_factor(t_rise: Quantity, t_decay: Quantity):
        """
        Calculates the normalization factor for synaptic conductance with 
        t_rise and t_decay kinetics.

        Parameters:
        t_rise (Quantity): The rise time of the function.
        t_decay (Quantity): The decay time of the function.

        Returns:
        float: The normalization factor for the g function.
        """
        t_peak = (t_decay*t_rise / (t_decay-t_rise)) * np.log(t_decay/t_rise)
        factor = (((t_decay*t_rise) / (t_decay-t_rise))
                  * (-np.exp(-t_peak/t_rise) + np.exp(-t_peak/t_decay))
                  / ms)
        return 1/factor

    @property
    def dimensionless(self) -> bool:
        """
        Checks if a compartment has been flagged as dimensionless.

        Returns
        -------
        bool
        """
        return bool(self._ephys_object._dimensionless)


class Soma(Compartment):
    """
    A class representing a somatic compartment in a neuron model.

    This class automatically generates and handles all differential equations
    and parameters needed to describe a somatic compartment and any currents
    (synaptic, dendritic, noise) passing through it.

    Parameters
    ----------
    name : str
        A unique name used to tag compartment-specific equations and parameters.
        It is also used to distinguish the various compartments belonging to the
        same :class:`.NeuronModel`.
    model : str, optional
        A keyword for accessing Dendrify's library models. Available options:
        ``'leakyIF'`` (default), ``'passive'``, ``'adaptiveIF'``, ``'adex'``,
        ``'cadex'``, ``'cadIF'``. To customise a model, start from one of these and use
        :meth:`add_equations` / :meth:`replace_equations`.
    length : ~brian2.units.fundamentalunits.Quantity, optional
        A compartment's length.
    diameter : ~brian2.units.fundamentalunits.Quantity, optional
        A compartment's diameter.
    cm : ~brian2.units.fundamentalunits.Quantity, optional
        Specific capacitance (usually μF / cm^2).
    gl : ~brian2.units.fundamentalunits.Quantity, optional
        Specific leakage conductance (usually μS / cm^2).
    cm_abs : ~brian2.units.fundamentalunits.Quantity, optional
        Absolute capacitance (usually pF).
    gl_abs : ~brian2.units.fundamentalunits.Quantity, optional
        Absolute leakage conductance (usually nS).
    r_axial : ~brian2.units.fundamentalunits.Quantity, optional
        Axial resistance (usually Ohm * cm).
    v_rest : ~brian2.units.fundamentalunits.Quantity, optional
        Resting membrane voltage.
    scale_factor : float, optional
        A global area scale factor, by default ``1.0``.
    spine_factor : float, optional
        A dendritic area scale factor to account for spines, by default ``1.0``.

    Examples
    --------
    >>> # specifying equations only:
    >>> compX = Soma('nameX', 'leakyIF')
    >>> # specifying equations and ephys properties:
    >>> compY = Soma('nameY', 'adaptiveIF', length=100*um, diameter=1*um,
    >>>                     cm=1*uF/(cm**2), gl=50*uS/(cm**2))
    >>> # specifying equations and absolute ephys properties:
    >>> compY = Soma('nameZ', 'adaptiveIF', cm_abs=100*pF, gl_abs=20*nS)
    """

    def __init__(
        self,
        name: str,
        model: str = 'leakyIF',
        length: Optional[Quantity] = None,
        diameter: Optional[Quantity] = None,
        cm: Optional[Quantity] = None,
        gl: Optional[Quantity] = None,
        cm_abs: Optional[Quantity] = None,
        gl_abs: Optional[Quantity] = None,
        r_axial: Optional[Quantity] = None,
        v_rest: Optional[Quantity] = None,
        scale_factor: Optional[float] = None,
        spine_factor: Optional[float] = None
    ):
        super().__init__(
            name=name,
            model=model,
            length=length,
            diameter=diameter,
            cm=cm,
            gl=gl,
            cm_abs=cm_abs,
            gl_abs=gl_abs,
            r_axial=r_axial,
            v_rest=v_rest,
            scale_factor=scale_factor,
            spine_factor=spine_factor
        )


class Dendrite(Compartment):
    """
    A class that automatically generates and handles all differential equations
    and parameters needed to describe a dendritic compartment, its active
    mechanisms, and any currents (synaptic, dendritic, ionic, noise) passing
    through it.

    A dendrite is by default passive. Its active behaviour comes from dendritic
    spikes, added with :meth:`dspikes`.

    Parameters
    ----------
    name : str
        A unique name used to tag compartment-specific equations and parameters.
        It is also used to distinguish the various compartments belonging to the
        same :class:`.NeuronModel`.
    length : ~brian2.units.fundamentalunits.Quantity, optional
        A compartment's length.
    diameter : ~brian2.units.fundamentalunits.Quantity, optional
        A compartment's diameter.
    cm : ~brian2.units.fundamentalunits.Quantity, optional
        Specific capacitance (usually μF / cm^2).
    gl : ~brian2.units.fundamentalunits.Quantity, optional
        Specific leakage conductance (usually μS / cm^2).
    cm_abs : ~brian2.units.fundamentalunits.Quantity, optional
        Absolute capacitance (usually pF).
    gl_abs : ~brian2.units.fundamentalunits.Quantity, optional
        Absolute leakage conductance (usually nS).
    r_axial : ~brian2.units.fundamentalunits.Quantity, optional
        Axial resistance (usually Ohm * cm).
    v_rest : ~brian2.units.fundamentalunits.Quantity, optional
        Resting membrane voltage.
    scale_factor : float, optional
        A global area scale factor, by default ``1.0``.
    spine_factor : float, optional
        A dendritic area scale factor to account for spines, by default ``1.0``.

    Examples
    --------
    >>> # specifying equations only:
    >>> compX = Dendrite('nameX')
    >>> # specifying equations and ephys properties:
    >>> compY = Dendrite('nameY', length=100*um, diameter=1*um,
    >>>                     cm=1*uF/(cm**2), gl=50*uS/(cm**2))
    >>> # specifying equations and absolute ephys properties:
    >>> compY = Dendrite('nameZ', cm_abs=100*pF, gl_abs=20*nS)
    """

    def __init__(
        self,
        name: str,
        model: str = 'passive',
        length: Optional[Quantity] = None,
        diameter: Optional[Quantity] = None,
        cm: Optional[Quantity] = None,
        gl: Optional[Quantity] = None,
        cm_abs: Optional[Quantity] = None,
        gl_abs: Optional[Quantity] = None,
        r_axial: Optional[Quantity] = None,
        v_rest: Optional[Quantity] = None,
        scale_factor: Optional[float] = None,
        spine_factor: Optional[float] = None
    ):
        # A dendrite accepts only the passive model; 'model' stays only so that
        # scripts that pass model='passive' keep working.
        if model != 'passive':
            raise ValueError(
                f"Dendrites cannot accept somatic models ('{model}' was given "
                f"for '{name}'). To make a dendrite spike, use dspikes()."
            )
        super().__init__(
            name=name,
            model=model,
            length=length,
            diameter=diameter,
            cm=cm,
            gl=gl,
            cm_abs=cm_abs,
            gl_abs=gl_abs,
            r_axial=r_axial,
            v_rest=v_rest,
            scale_factor=scale_factor,
            spine_factor=spine_factor
        )
        self._events = None
        self._event_actions = None
        self._dspike_params = None

    def __str__(self):
        equations = self.equations
        parameters = pp.pformat(self.parameters)
        events = pp.pformat(self.events, width=120)
        event_names = pp.pformat(self.event_names)
        user = self._ephys_object.__dict__
        user_clean = pp.pformat({k: v for k, v in user.items()
                                 if v is not None})
        txt = (f"\nOBJECT\n{6*'-'}\n{self.__class__}\n\n\n"
               f"EQUATIONS\n{9*'-'}\n{equations}\n\n\n"
               f"PARAMETERS\n{10*'-'}\n{parameters}\n\n\n"
               f"EVENTS\n{6*'-'}\n{event_names}\n\n\n"
               f"EVENT CONDITIONS\n{16*'-'}\n{events}\n\n\n"
               f"USER PARAMETERS\n{15*'-'}\n{user_clean}")
        return txt

    def dspikes(self, name: str,
                threshold: Optional[Quantity] = None,
                g_rise: Optional[Quantity] = None,
                g_fall: Optional[Quantity] = None,
                duration_rise: Optional[Quantity] = None,
                duration_fall: Optional[Quantity] = None,
                reversal_rise: Union[Quantity, str, None] = None,
                reversal_fall: Union[Quantity, str, None] = None,
                offset_fall: Optional[Quantity] = None,
                refractory: Optional[Quantity] = None
                ):
        """
        Adds the ionic mechanisms and parameters needed for dendritic spiking.
        Under the hood, this method creates the equations, conditions and
        actions to take advantage of Brian's custom events. dSpikes are
        generated through the sequential activation of a positive (sodium or
        calcium-like) and a negative current (potassium-like current) when a
        specified dSpike threshold is crossed.

        Each dSpike is a custom event named ``spike_<name>_<compartment>`` (for
        example ``spike_Na_dend``), which an EventMonitor can record. The
        monitor records the time step of the threshold crossing, one ``dt``
        before the onset.

        .. hint::

           The dendritic spiking mechanism as implemented here has three
           distinct phases.

           **INACTIVE PHASE:**\n
           When the dendritic voltage is subthreshold OR the simulation step is
           within the refractory period. dSpikes cannot be generated during this
           phase.

           **RISE PHASE:**\n
           When the dendritic voltage is at or above the dSpike threshold AND
           the refractory period has elapsed AND the previous dSpike has
           finished. This triggers the activation of a positive current, from
           the next time step, that lasts ``duration_rise``. Also a new
           refractory period begins, counted from this onset.

           **FALL PHASE:**\n
           This phase starts automatically ``offset_fall`` after the onset of
           the rise phase. A negative current is activated and lasts
           ``duration_fall``.

           All durations are times, converted to whole time steps with the
           simulation's current ``dt`` (a duration that is not a multiple of
           ``dt`` is rounded down). They therefore stay correct if ``dt`` is
           changed, also between runs.

        Parameters
        ----------
        name : str
            A unique name to describe a single dSpike type.
        threshold : ~brian2.units.fundamentalunits.Quantity, optional
            The membrane voltage threshold for dendritic spiking.
        g_rise : ~brian2.units.fundamentalunits.Quantity, optional
            The max conductance of the channel that is activated during the rise
            (depolarization phase).
        g_fall : ~brian2.units.fundamentalunits.Quantity, optional
            The max conductance of the channel that is activated during the fall
            (repolarization phase).
        duration_rise : ~brian2.units.fundamentalunits.Quantity, optional
            The duration of g_rise staying open.
        duration_fall : ~brian2.units.fundamentalunits.Quantity, optional
            The duration of g_fall staying open.
        reversal_rise : (~brian2.units.fundamentalunits.Quantity, str), optional
            The reversal potential of the channel that is activated during the rise
            (depolarization) phase.
        reversal_fall : (~brian2.units.fundamentalunits.Quantity, str), optional
            The reversal potential of the channel that is activated during the fall
            (repolarization) phase.
        offset_fall : ~brian2.units.fundamentalunits.Quantity, optional
            The delay between the activation of g_rise and that of g_fall.
        refractory : ~brian2.units.fundamentalunits.Quantity, optional
            The minimum time between the onsets of two dSpikes. A dSpike can
            also never start while the previous one is still active, so the
            effective refractory period is at least the dSpike's own length
            (``offset_fall + duration_fall`` or ``duration_rise``, whichever is
            longer). For example,
            a 500 ms current followed by 50 ms of recovery needs
            ``refractory=550*ms``.
        """

        # The following code creates all necessary equations for dspikes:
        comp = self.name
        event_id = f"{name}_{comp}"
        event_name = f"spike_{event_id}"

        # Check if this event already exists
        if self._events and event_name in self._events:
            raise DuplicateEquationsError(
                f"The equations for '{event_name}' have already been "
                f"added to '{self.name}'. \nPlease use a different "
                f"[name] when adding multiple dSpike mechanisms to "
                " a single compartment. \nYou might"
                " also see this error if you are using Jupyter/iPython "
                "which store variable values in \nmemory. Try cleaning all "
                "variables or restart the kernel before running your "
                "code. If this \nproblem persists, please report it "
                "by creating a new issue here: \n"
                "https://github.com/Poirazi-Lab/dendrify/issues."
            )

        # Check every argument before the compartment changes, so that a call
        # that fails leaves it as it was.
        check_units(threshold, volt, 'threshold')
        check_units(g_rise, siemens, 'g_rise')
        check_units(g_fall, siemens, 'g_fall')
        params = [
            threshold,
            g_rise,
            g_fall,
            self._ionic_param(reversal_rise, 'reversal_rise'),
            self._ionic_param(reversal_fall, 'reversal_fall'),
            self._time_param(duration_rise, 'duration_rise'),
            self._time_param(duration_fall, 'duration_fall'),
            self._time_param(offset_fall, 'offset_fall'),
            self._time_param(refractory, 'refractory')]
        variables = [
            f"Vth_{event_id}",
            f"g_rise_max_{event_id}",
            f"g_fall_max_{event_id}",
            f"E_rise_{name}",
            f"E_fall_{name}",
            f"duration_rise_{event_id}",
            f"duration_fall_{event_id}",
            f"offset_fall_{event_id}",
            f"refractory_{event_id}"]
        dspike_params = dict(zip(variables, params))
        check_not_added(self._extra_params,
                        [k for k, v in dspike_params.items() if v is not None],
                        'dspikes()')

        if not self._events:
            self._events = {}

        dspike_currents = f"I_rise_{event_id} + I_fall_{event_id}"

        # Both currents take into account the reversal potential of Na/K
        current_rise_eqs = f"I_rise_{event_id} = g_rise_{event_id} * (E_rise_{name}-V_{comp})  :amp"
        current_fall_eqs = f"I_fall_{event_id} = g_fall_{event_id} * (E_fall_{name}-V_{comp})  :amp"

        # Timing is computed from the elapsed time since the dSpike onset,
        # converted to steps with the group's current dt (as Brian does for
        # refractoriness). Durations are times, so the mechanism stays exact
        # when dt differs from, or changes after, the configuration.
        # Windows are half-open: each lasts exactly the requested duration.
        elapsed = f"timestep(t - spiketime_{event_id}, dt)"
        rise_end = f"timestep(duration_rise_{event_id}, dt)"
        fall_start = f"timestep(offset_fall_{event_id}, dt)"
        fall_end = f"{fall_start} + timestep(duration_fall_{event_id}, dt)"
        g_rise_eqs = (
            f"g_rise_{event_id} = "
            f"g_rise_max_{event_id} * "
            f"int({elapsed} < {rise_end}) * "
            f"gate_{event_id} "
            ":siemens"
        )
        g_fall_eqs = (
            f"g_fall_{event_id} = "
            f"g_fall_max_{event_id} * "
            f"int({elapsed} >= {fall_start}) * "
            f"int({elapsed} < {fall_end}) * "
            f"gate_{event_id} "
            ":siemens"
        )
        spiketime = f'spiketime_{event_id}  :second'  # onset of the last dSpike
        gate = f'gate_{event_id}  :1'  # 0 before the first dSpike, then 1

        # Add equations to a compartment
        self._equations = inject_current(self._equations, comp,
                                         dspike_currents)
        self._equations += '\n'.join(['', current_rise_eqs, current_fall_eqs,
                                      g_rise_eqs, g_fall_eqs,
                                      spiketime, gate]
                                     )

        # Create and add custom dspike event
        event_name = f"spike_{event_id}"
        # A new dSpike may start (its currents act from the next step) once
        # the refractory period since the last onset has passed AND the last
        # dSpike has finished (no re-triggering while a window is open).
        next_step = f"{elapsed} + 1"
        condition = (f"V_{comp} >= Vth_{event_id} and "
                     f"(gate_{event_id} == 0 or "
                     f"({next_step} >= timestep(refractory_{event_id}, dt) and "
                     f"{next_step} >= {rise_end} and "
                     f"{next_step} >= {fall_end}))"
                     )

        self._events[event_name] = condition

        # Specify what is going to happen inside run_on_event()
        # Runs at the end of the step in which the threshold was crossed; the
        # dSpike's currents start with the next update, so that is its onset.
        # The onset, t + dt, takes two statements because Brian would compute the
        # sum in a temporary variable, which is rounded in single precision.
        action = {event_name: f"spiketime_{event_id} = t; "
                              f"spiketime_{event_id} += dt; gate_{event_id} = 1"}
        if not self._event_actions:
            self._event_actions = action
        else:
            self._event_actions.update(action)

        # Include params needed
        if not self._dspike_params:
            self._dspike_params = {}
        self._dspike_params[event_id] = dspike_params

    def _declared_params(self) -> dict:
        declared = super()._declared_params()
        for params in (self._dspike_params or {}).values():
            for name, value in params.items():
                if value is not None:
                    declared[name] = 'dspikes() or NeuronModel.config_dspikes'
        return declared

    def _time_param(self,
                    param: Union[Quantity, None],
                    name: str
                    ) -> Union[Quantity, None]:
        if param is None:
            return None
        if isinstance(param, Quantity):
            check_units(param, second, name)
            return param
        raise ValueError(
            f"Please provide a valid time parameter for '{self.name}'."
        )

    def _ionic_param(self,
                     param: Union[str, Quantity, None],
                     name: str
                     ) -> Union[Quantity, None]:
        default_params = EphysProperties.DEFAULT_PARAMS
        valid_params = {k: v for k, v in default_params.items() if k[0] == 'E'}
        if param is None:
            return None
        if isinstance(param, Quantity):
            check_units(param, volt, name)
            return param
        if isinstance(param, str):
            try:
                return default_params[param]
            except KeyError:
                raise ValueError(
                    f"Please provide a valid ionic parameter for '{self.name}'."
                    " Available options:\n"
                    f"{pp.pformat(valid_params)}"
                )
        else:
            raise ValueError(
                f"Please provide a valid ionic parameter for '{self.name}'."
                " Available options:\n"
                f"{pp.pformat(valid_params)}"
            )

    @property
    def events(self) -> dict:
        """
        Returns a dictionary of all dSpike events created for a single dendrite.

        Returns
        -------
        dict
            Keys: event names, values: events conditions.
        """
        return self._events if self._events else {}

    @property
    def event_names(self) -> list:
        """
        Returns a list of all dSpike event names created for a single dendrite.

        Returns
        -------
        list
        """
        if not self._events:
            return []
        return list(self._events.keys())
