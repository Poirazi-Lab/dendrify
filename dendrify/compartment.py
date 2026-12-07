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
from brian2.units import Quantity, ms, pA, second, siemens, volt

from .ephysproperties import EphysProperties
from .equations import MEMBRANE_MODELS, SYNAPTIC_CHANNELS, library, model_defaults
from .utils import (DimensionlessCompartmentError, DuplicateEquationsError,
                    check_units, get_logger, inject_current, same_value)

logger = get_logger(__name__)



def synapse_template_key(channel, g, t_rise, t_decay, scale_g):
    """Validate the arguments of ``synapse()`` and return the library key of
    the synaptic model: ``channel`` (instant rise) or ``channel + '_rd'``
    (rise and decay kinetics)."""
    if channel not in SYNAPTIC_CHANNELS:
        raise ValueError(
            f"Unknown synaptic channel '{channel}'. Available channels: "
            f"{', '.join(SYNAPTIC_CHANNELS)}."
        )
    check_units(g, siemens, 'g')
    check_units(t_rise, second, 't_rise')
    check_units(t_decay, second, 't_decay')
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
        ``'cadIF'``. To customise a model, start from one of these and use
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
        scale_factor: Optional[float] = 1.0,
        spine_factor: Optional[float] = 1.0
    ):
        self.name = name
        self._equations = None
        self._params = None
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

        g_to_self = f'g_{other.name}_{self.name}'
        g_to_other = f'g_{self.name}_{other.name}'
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
                scale_g: bool = False):
        """
        Adds synaptic currents equations and parameters. When only the decay
        time constant ``t_decay`` is provided, the synaptic model assumes an
        instantaneous rise of the synaptic conductance followed by an exponential
        decay. When both the  rise ``t_rise`` and decay ``t_decay`` constants are
        provided, synapses are modelled as a sum of two exponentials. For more
        information see:
        `Modeling Synapses by Arnd Roth & Mark C. W. van Rossum
        <https://doi.org/10.7551/mitpress/9780262013277.003.0007>`_

        Parameters
        ----------
        channel : str
            Synaptic channel type. Available options: ``'AMPA'``, ``'NMDA'``,
            ``'GABA'``.
        tag : str
            A unique name to distinguish synapses of the same type.
        g : :class:`~brian2.units.fundamentalunits.Quantity`
            Maximum synaptic conductance
        t_rise : :class:`~brian2.units.fundamentalunits.Quantity`
            Rise time constant
        t_decay : :class:`~brian2.units.fundamentalunits.Quantity`
            Decay time constant
        scale_g : bool, optional
            Option to add a normalization factor to scale the maximum
            conductance at 1 when synapses are modelled as a difference of
            exponentials (have both rise and decay kinetics), by default
            ``False``.

        Examples
        --------
        >>> comp = Compartment('comp')
        >>> # adding an AMPA synapse with instant rise & exponential decay:
        >>> comp.synapse('AMPA', tag='X', g=1*nS, t_decay=5*ms)
        >>> # same channel, different conductance & source:
        >>> comp.synapse('AMPA', tag='Y', g=2*nS, t_decay=5*ms)
        >>> # different channel with both rise & decay kinetics:
        >>> comp.synapse('NMDA', tag='X' g=1*nS, t_rise=5*ms, t_decay=50*ms)
        """

        synapse_id = "_".join([channel, tag, self.name])

        if self._synapses:
            # Check if this synapse already exists
            if synapse_id in self._synapses:
                raise DuplicateEquationsError(
                    f"The equations of '{channel}_{tag}' have already been "
                    f"added to '{self.name}'. \nPlease use a different "
                    f"combination of [channel, tag] when calling the synapse() "
                    "method \nmultiple times on a single compartment. You might"
                    " also see this error if you are using \nJupyter/iPython "
                    "which store variable values in memory. Try cleaning all "
                    "variables or \nrestart the kernel before running your "
                    "code. If this problem persists, please report it \n"
                    "by creating a new issue here: "
                    "https://github.com/Poirazi-Lab/dendrify/issues."
                )
        else:
            self._synapses = []

        key = synapse_template_key(channel, g, t_rise, t_decay, scale_g)
        current_name = f'I_{channel}_{tag}_{self.name}'
        current_eqs = library[key].format(self.name, tag)

        self._equations = inject_current(self._equations, self.name,
                                         current_name)
        self._equations += '\n'+current_eqs

        if not self._params:
            self._params = {}

        weight = f"w_{channel}_{tag}_{self.name}"
        self._params[weight] = 1.0

        # If user provides values, add them to _params
        if g is not None:
            self._params[f'g_{channel}_{tag}_{self.name}'] = g
        if t_rise is not None:
            self._params[f't_{channel}_rise_{tag}_{self.name}'] = t_rise
        if t_decay is not None:
            self._params[f't_{channel}_decay_{tag}_{self.name}'] = t_decay
        if scale_g and key.endswith('_rd') and g is not None:
            norm_factor = Compartment.g_norm_factor(t_rise, t_decay)
            self._params[f'g_{channel}_{tag}_{self.name}'] *= norm_factor

        self._synapses.append(synapse_id)

    def noise(self, tau: Quantity = 20*ms, sigma: Quantity = 1*pA,
              mean: Quantity = 0*pA):
        """
        Adds a stochastic noise current (Ornstein-Uhlenbeck process). For more
        information see the Noise section of :doc:`brian2:user/models`.

        .. note::

           The noise term is implemented with ``randn()`` and is exact for
           the ``'euler'`` method (and for ``'rk2'``, ``'heun'``,
           ``'milstein'``, ``'exponential_euler'``). ``'rk4'`` averages four
           random draws per step and would shrink the noise amplitude, so
           ``make_neurongroup`` rejects it. Brian's ``xi`` is not used because
           it currently assigns seeded random numbers to compartments in an
           order that can change between Python sessions.

        Parameters
        ----------
        tau : :class:`~brian2.units.fundamentalunits.Quantity`, optional
            Time constant of the Gaussian noise, by default ``20*ms``
        sigma : :class:`~brian2.units.fundamentalunits.Quantity`, optional
            Standard deviation of the Gaussian noise, by default ``1*pA``
        mean : :class:`~brian2.units.fundamentalunits.Quantity`, optional
            Mean of the Gaussian noise, by default ``0*pA``
        """
        noise_current = f'I_noise_{self.name}'

        if noise_current in self.equations:
            raise DuplicateEquationsError(
                f"The equations of '{noise_current}' have already been "
                f"added to '{self.name}'. \nYou might be seeing this error if "
                "you are using Jupyter/iPython "
                "which store variable values \nin memory. Try cleaning all "
                "variables or restart the kernel before running your "
                "code. If this \nproblem persists, please report it "
                "by creating a new issue here:\n"
                "https://github.com/Poirazi-Lab/dendrify/issues."
            )
        noise_eqs = library['noise'].format(self.name)
        self._equations = inject_current(self._equations, self.name,
                                         noise_current)
        self._equations += '\n'+noise_eqs

        # Add _params:
        if not self._params:
            self._params = {}
        self._params[f'tau_noise_{self.name}'] = tau
        self._params[f'sigma_noise_{self.name}'] = sigma
        self._params[f'mean_noise_{self.name}'] = mean
    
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
        Adds custom parameters to a compartment.

        Parameters
        ----------
        params_dict : dict
            A dictionary of parameters to be added to the compartment.
        """
        if not self._params:
            self._params = {}
        self._params.update(params_dict)

    @property
    def parameters(self) -> dict:
        """
        Returns all the parameters that have been generated for a single
        compartment. Precedence, from lowest to highest: library defaults
        (see :func:`.default_params`), values derived from the compartment's
        properties (``EL``, ``C``, ``gL``), and values added explicitly
        (e.g. with :meth:`add_params`).

        Returns
        -------
        dict
        """
        d_out = dict(EphysProperties.DEFAULT_PARAMS)
        d_out.update(self._resolved_parameters())
        return d_out

    def _resolved_parameters(self, warn: bool = False) -> dict:
        """The compartment's own parameters, without the library defaults.
        Explicit values override derived ones; with ``warn=True`` a different
        override is reported."""
        derived = self._ephys_object.derived_parameters()
        explicit = {}
        sources = [self._params, self._g_couples,
                   *(getattr(self, '_dspike_params', None) or {}).values()]
        for source in sources:
            if source:
                explicit.update({k: v for k, v in source.items() if v is not None})
        if warn:
            for key, value in explicit.items():
                if key in derived and not same_value(derived[key], value):
                    logger.warning(
                        "'%s' = %s was set explicitly and overrides the value "
                        "%s derived from the properties of '%s'.",
                        key, value, derived[key], self.name)
        return {**derived, **explicit}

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
        ``'cadIF'``. To customise a model, start from one of these and use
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
        scale_factor: Optional[float] = 1.0,
        spine_factor: Optional[float] = 1.0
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

    Parameters
    ----------
    name : str
        A unique name used to tag compartment-specific equations and parameters.
        It is also used to distinguish the various compartments belonging to the
        same :class:`.NeuronModel`.
    model : str, optional
        A keyword for accessing Dendrify's library models. Dendritic compartments
        are by default set to ``'passive'``. Available options: ``'passive'``,
        ``'leakyIF'``, ``'adaptiveIF'``, ``'adex'``, ``'cadIF'``.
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
        scale_factor: Optional[float] = 1.0,
        spine_factor: Optional[float] = 1.0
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

        .. hint::

           The dendritic spiking mechanism as implemented here has three
           distinct phases.

           **INACTIVE PHASE:**\n
           When the dendritic voltage is subthreshold OR the simulation step is
           within the refractory period. dSpikes cannot be generated during this
           phase.

           **RISE PHASE:**\n
           When the dendritic voltage crosses the dSpike threshold AND the
           refractory period has elapsed AND the previous dSpike has finished.
           This triggers the activation of a positive current, from the next
           time step, that lasts exactly ``duration_rise``. Also a new
           refractory period begins, counted from this onset.

           **FALL PHASE:**\n
           This phase starts automatically ``offset_fall`` after the onset of
           the rise phase. A negative current is activated and lasts exactly
           ``duration_fall``.

           All durations are times, converted with the simulation's current
           ``dt``, so they stay exact if ``dt`` is changed (also between runs).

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
            (``offset_fall + duration_fall`` or ``duration_rise``). For example,
            a 500 ms current followed by 50 ms of recovery needs
            ``refractory=550*ms``.
        """

        # The following code creates all necessary equations for dspikes:
        comp = self.name
        event_id = f"{name}_{comp}"
        event_name = f"spike_{event_id}"

        if self._events:
            # Check if this event already exists
            if event_name in self._events:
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
        else:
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
        action = {f"spike_{event_id}": f"spiketime_{event_id} = t + dt; gate_{event_id} = 1"}
        if not self._event_actions:
            self._event_actions = action
        else:
            self._event_actions.update(action)

        # Include params needed
        if not self._dspike_params:
            self._dspike_params = {}

        check_units(threshold, volt, 'threshold')
        check_units(g_rise, siemens, 'g_rise')
        check_units(g_fall, siemens, 'g_fall')
        params = [
            threshold,
            g_rise,
            g_fall,
            self._ionic_param(reversal_rise),
            self._ionic_param(reversal_fall),
            self._time_param(duration_rise),
            self._time_param(duration_fall),
            self._time_param(offset_fall),
            self._time_param(refractory)]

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

        d = dict(zip(variables, params))
        self._dspike_params[event_id] = d

    def _time_param(self,
                    param: Union[Quantity, None]
                    ) -> Union[Quantity, None]:
        if param is None:
            return None
        if isinstance(param, Quantity):
            check_units(param, second, 'time parameter')
            return param
        raise ValueError(
            f"Please provide a valid time parameter for '{self.name}'."
        )

    def _ionic_param(self,
                     param: Union[str, Quantity, None],
                     ) -> Union[Quantity, None]:
        default_params = EphysProperties.DEFAULT_PARAMS
        valid_params = {k: v for k, v in default_params.items() if k[0] == 'E'}
        if param is None:
            return None
        if isinstance(param, Quantity):
            check_units(param, volt, 'reversal potential')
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
