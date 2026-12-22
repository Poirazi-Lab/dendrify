"""
This module defines the NeuronModel and PointNeuronModel classes.

The NeuronModel class creates a multicompartmental neuron model by connecting
individual compartments and merging their equations, parameters, and custom
events. This model can then be used for creating a population of neurons through
Brian's NeuronGroup. This class also contains useful methods for managing model
properties and for automating the initialization of custom events and simulation
parameters.

The PointNeuronModel is like a NeuronModel but for point-neuron (single-compartment)
models.
"""

import pprint as pp
import re
from collections.abc import Mapping
from copy import deepcopy
from typing import List, Optional, Tuple, Union

import numpy as np
from brian2 import Equations, NeuronGroup, defaultclock
from brian2.core.functions import timestep
from brian2.equations.equations import FLOAT
from brian2.units import Quantity, ms, pA, second, volt

from .compartment import (Compartment, Dendrite, Soma, add_noise,
                          add_synapse)
from .ephysproperties import EphysProperties
from .equations import MEMBRANE_MODELS, library_point, model_defaults
from .utils import (DimensionlessCompartmentError, check_new_params,
                    check_not_added, check_units, get_logger, same_value)

logger = get_logger(__name__)

_ASSIGNMENT = re.compile(r'^\s*([A-Za-z_]\w*)\s*(?:\*\*|//|[-+*/%])?=(?!=)')


def _check_noise_method(equations: str, method):
    """Warn about integration methods that miscompute Dendrify's randn() noise.

    The noise term draws a new random number every time the equations are
    evaluated. 'rk4' averages four evaluations per step and reduces the noise
    amplitude to sqrt(10)/6 = 0.53 of sigma (5.31 instead of 10 pA in tests);
    multiplying sigma by 6/sqrt(10) = 1.9 restores it (10.07 pA, the same as
    'euler', with unchanged mean and correlation time). Single-draw methods
    ('euler', 'rk2', 'heun', 'milstein', 'exponential_euler') are exact.
    """
    if 'randn()' not in equations:
        return
    first = method[0] if isinstance(method, (list, tuple)) and method else method
    if first == 'rk4':
        logger.warning(
            "The model contains a noise current. With method='rk4', its "
            "amplitude is about 0.53 times sigma, because 'rk4' averages four "
            "random numbers per time step. For results comparable with "
            "'euler', multiply sigma by about 1.9 (6/sqrt(10)), or use "
            "'euler', 'rk2', 'heun' or 'milstein'.")
        return
    if not isinstance(first, str):
        logger.warning(
            "The model contains a noise current (randn() in the equations). "
            "Make sure your custom integration method evaluates it only once "
            "per time step; otherwise the noise amplitude will be wrong.")


def _check_assignments(code: str, variables, argument: str):
    """Raise if ``code`` assigns to a name that is not a model variable and
    is never used afterwards. Brian would treat such a name (typically a
    typo) as a temporary, so the statement would silently have no effect."""
    statements = [stmt for stmt in re.split(r'[;\n]', code) if stmt.strip()]
    for k, stmt in enumerate(statements):
        match = _ASSIGNMENT.match(stmt)
        if not match or match.group(1) in variables:
            continue
        name = match.group(1)
        later = ';'.join(statements[k + 1:])
        if not re.search(rf'(?<![\w]){re.escape(name)}(?![\w])', later):
            raise ValueError(
                f"'{name}' in {argument}='{code}' is not a variable of the "
                "model, so this assignment would have no effect. Check the "
                "spelling (e.g. 'V_soma').")


def _group_dt(kwargs: dict) -> Quantity:
    """The time step of a group created with ``kwargs``: its own ``clock`` or
    ``dt`` if given, else Brian's default clock."""
    if kwargs.get('clock') is not None:
        return kwargs['clock'].dt
    if kwargs.get('dt') is not None:
        return kwargs['dt']
    return defaultclock.dt


def _report_missing(equations: str, namespace: dict, names: List[str]):
    """Warn once about basic parameters that are used but undefined."""
    missing = [n for n in names if n not in namespace and
               re.search(rf'(?<![\w]){re.escape(n)}(?![\w])', equations)]
    if missing:
        logger.warning(
            "These parameters are used in the equations but have no value: "
            f"{', '.join(missing)}. Provide them (v_rest, and cm_abs/gl_abs "
            "or the geometry with cm/gl) before running the simulation.")


def _check_group_arguments(kwargs: dict, model):
    """Point to the methods of the model for what Brian calls namespace/model."""
    for name, method, what in (('namespace', 'add_params', 'parameters'),
                               ('model', 'add_equations', 'equations')):
        if name in kwargs:
            raise TypeError(
                f"make_neurongroup does not accept '{name}'. Use "
                f"{type(model).__name__}.{method} to add {what}.")


def _dspike_dtypes(equations: str, events, dtype):
    """The ``dtype`` argument of a NeuronGroup, with the dSpike onsets in double
    precision. Brian does the same for ``lastspike``: single precision cannot
    hold a time in seconds accurately enough to count time steps."""
    onsets = {f"spiketime_{event[len('spike_'):]}": np.float64
              for event in events}
    if not onsets:
        return dtype
    if dtype is None:
        dtype = {}
    elif not isinstance(dtype, Mapping):    # one dtype for all float variables
        dtype = {name: dtype for name, eq in Equations(equations).items()
                 if eq.var_type == FLOAT}
    return {**dtype, **onsets}


class NeuronModel:
    """
    Creates a multicompartmental neuron model by connecting individual
    compartments and merging their equations, parameters and custom events. This
    model can then be used for creating a population of neurons through Brian's
    :doc:`NeuronGroup <brian2:reference/brian2.groups.neurongroup.NeuronGroup>`.
    This class also contains useful methods for managing model properties and
    for automating the initialization of custom events and simulation parameters.

    .. tip::

       Dendrify aims to facilitate the development of reduced,
       **few-compartmental** I&F models that help us study how key dendritic
       properties may affect network-level functions. It is not designed to
       substitute morphologically and biophysically detailed neuron models,
       commonly used for highly-accurate, single-cell simulations. If you are
       interested in the latter category of models, please see Brian's
       :doc:`SpatialNeuron
       <brian2:reference/brian2.spatialneuron.spatialneuron.SpatialNeuron>`.

    Parameters
    ----------
    connections : list[tuple[Compartment, Compartment, str  | Quantity]]
        A description of how the various compartments belonging to the same
        neuron model should be connected.
    cm : ~brian2.units.fundamentalunits.Quantity, optional
        Specific capacitance (usually μF / cm^2).
    gl : ~brian2.units.fundamentalunits.Quantity, optional
        Specific leakage conductance (usually μS / cm^2).
    r_axial : ~brian2.units.fundamentalunits.Quantity, optional
        Axial resistance (usually Ohm * cm).
    v_rest : ~brian2.units.fundamentalunits.Quantity, optional
        Resting membrane voltage.
    scale_factor : float, optional
        A global area scale factor, by default ``1.0``.
    spine_factor : float, optional
        A dendritic area scale factor to account for spines, by default ``1.0``.
    shared_params : bool, optional
        If True, all compartments must share the values given here, and a
        compartment with a different value of its own raises an error. By
        default False.

    Note
    ----
    The values given here apply to every compartment that does not have its
    own. For example, with ``v_rest=-65*mV`` here and
    ``Soma(..., v_rest=-70*mV)``, the soma rests at -70 mV and all other
    compartments at -65 mV. ``spine_factor`` applies only to dendrites.

    Example
    -------
    >>> # Valid format: [*(x, y, z)], where
    >>> # x -> Soma or Dendrite object
    >>> # y -> Soma or Dendrite object other than x
    >>> # z -> 'half_cylinders' or 'cylinder_ + name' or brian2.nS unit
    >>> #      (by default 'half_cylinders')
    >>> soma = Soma(...)
    >>> prox = Dendrite(...)
    >>> dist = Dendrite(...)
    >>> connections = [(soma, prox, 15*nS), (prox, dist, 10*nS)]
    >>> model = NeuronModel(connections)
    """

    def __init__(
        self,
        connections: List[Tuple[Compartment,
                                Compartment,
                                Union[str, Quantity, None]]],
        cm: Optional[Quantity] = None,
        gl: Optional[Quantity] = None,
        r_axial: Optional[Quantity] = None,
        v_rest: Optional[Quantity] = None,
        scale_factor: Optional[float] = None,
        spine_factor: Optional[float] = None,
        shared_params: bool = False,
    ):
        self._compartments = None
        self._extra_equations = None
        self._extra_params = None
        self._graph = None
        self._parse_compartments(connections)
        self._set_properties(cm=cm, gl=gl,
                             r_axial=r_axial,
                             v_rest=v_rest,
                             scale_factor=scale_factor,
                             spine_factor=spine_factor,
                             shared_params=shared_params)

    def __str__(self):
        equations = self.equations
        parameters = pp.pformat(self.parameters)
        events = pp.pformat(self.events, width=120)
        event_names = pp.pformat(self.event_names)
        txt = (f"\nOBJECT\n{6*'-'}\n{self.__class__}\n\n\n"
               f"EQUATIONS\n{9*'-'}\n{equations}\n\n\n"
               f"PARAMETERS\n{10*'-'}\n{parameters}\n\n\n"
               f"EVENTS\n{6*'-'}\n{event_names}\n\n\n"
               f"EVENT CONDITIONS\n{16*'-'}\n{events}\n\n\n"
               )
        return txt

    def _parse_compartments(self, comp_list):
        # Ensure that all compartments have a unique names
        ids, names = [], []
        for tup in comp_list:
            for i in tup:
                if isinstance(i, Compartment):
                    ids.append(id(i))
                    names.append(i.name)
        if len(set(ids)) != len(set(names)):
            raise ValueError(
                ("Please make sure that all compartments included to a single  "
                 "NeuronModel have unique names.")
            )
        # Start parsing
        self._compartments = []
        self._graph = []
        # Copy compartments to avoid modifying the original objects
        copied_list = self._copy_compartments(comp_list)
        for tup in copied_list:
            pre, post = tup[0], tup[1]
            # Store graph-like representation for debugging or visualization
            self._graph.append((pre.name, post.name))
            # Include all compartments in a list for easy access
            if pre not in self._compartments:
                self._compartments.append(pre)
            if post not in self._compartments:
                self._compartments.append(post)
             # Call the connect method from the Compartment class
            if len(tup) == 2:
                pre.connect(post)
            else:
                pre.connect(post, g=tup[2])
            # Check if all compartments are dimensionless or not
            is_dimensionless = [i.dimensionless for i in self._compartments]
            if True in is_dimensionless and False in is_dimensionless:
                raise DimensionlessCompartmentError(
                    "When creating a NeuronModel, either all of its\n"
                    "compartments must be dimensionless or none of them. "
                    "To resolve this issue, you\n"
                    "can perform one of the following:\n\n"
                    "1. Discard these parameters [length, diameter, cm,"
                    "gl, r_axial]\n   if you want to create dimensionless "
                    "compartments.\n\n"
                    "2. Discard these parameters [cm_abs, gl_abs] if you want to\n"
                    "   create compartments with physical dimensions."
                )

    def _copy_compartments(self, comp_list):
        error_msg = (
            "\n\nValid format: [*(x, y, z)]\n"
            f"{26*'-'}\n"
            "x -> Soma or Dendrite object.\n"
            "y -> Soma or Dendrite object other than x.\n"
            "z -> 'half_cylinders' or 'cylinder_ + name' or conductance unit.\n"
            "     (default: 'half_cylinders' if left blank).\n\n"
            "Example:\n"
            "[(comp1, comp2), (comp2, comp3, 10*nS)] \n"
        )
        used = {}  # Keep track of copied compartments to avoid duplicates
        new_list = []
        for tup in comp_list:
            # Ensure that users provide correct format
            if len(tup) < 2 or len(tup) > 3:
                raise ValueError(
                    f"Invalid number of arguments provided. {error_msg}"
                )
            # Ensure that users do not use objects that make no sense
            if not (isinstance(tup[0], Compartment) and
                    isinstance(tup[1], Compartment)):
                raise TypeError(
                    f"Invalid compartment type provided. {error_msg}"
                )
            # Prohibit self connections
            if tup[0] is tup[1]:
                raise ValueError(
                    f"ERROR: Cannot connect '{tup[0].name}' to itself. "
                    f"{error_msg}"
                )

            if tup[0].name in used:
                pre = used[tup[0].name]
            else:
                pre = deepcopy(tup[0])
                used[pre.name] = pre
            if tup[1].name in used:
                post = used[tup[1].name]
            else:
                post = deepcopy(tup[1])
                used[post.name] = post
            if len(tup) == 2:
                new_tup = (pre, post)
            elif len(tup) == 3:
                new_tup = (pre, post, tup[2])
            new_list.append(new_tup)
        return new_list

    def _set_properties(self, shared_params=False, **properties):
        """Give the model-level properties to the compartments that do not have
        their own. With ``shared_params``, a compartment whose own value is
        different raises an error."""
        given = {k: v for k, v in properties.items() if v is not None}
        for comp in self._compartments:
            # prohibit dimensionless compartments from taking area-related params
            if comp.dimensionless and given.keys() - {'v_rest'}:
                raise DimensionlessCompartmentError(
                    f"The dimensionless compartment '{comp.name}' cannot take "
                    "the \nfollowing parameters: "
                    "[cm, gl, r_axial, scale_factor, spine_factor]."
                )
            ephys = comp._ephys_object
            for param, value in given.items():
                # spines only on dendrites
                if param == 'spine_factor' and isinstance(comp, Soma):
                    continue
                current = getattr(ephys, param)
                if current is None:
                    setattr(ephys, param, value)
                elif shared_params and not same_value(current, value):
                    raise ValueError(
                        f"'{param}' is set twice: {current} in '{comp.name}' "
                        f"and {value} in the NeuronModel. With "
                        "shared_params=True all compartments share the values "
                        "of the NeuronModel, so a compartment cannot have its "
                        f"own. Remove it from '{comp.name}', or use "
                        "shared_params=False.")

    def config_dspikes(self, event_name: str,
                       threshold: Union[Quantity, None] = None,
                       duration_rise: Union[Quantity, None] = None,
                       duration_fall: Union[Quantity, None] = None,
                       reversal_rise: Union[Quantity, str, None] = None,
                       reversal_fall: Union[Quantity, str, None] = None,
                       offset_fall: Union[Quantity, None] = None,
                       refractory: Union[Quantity, None] = None
                       ):
        """
        Configure the parameters for dendritic spiking. Only the arguments
        that are given are changed; all others keep their current values.

        Parameters
        ----------
        event_name : str
            A unique name referring to a specific dSpike type.
        threshold : ~brian2.units.fundamentalunits.Quantity, optional
            The membrane voltage threshold for dendritic spiking.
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
            The minimum time between the onsets of two dSpikes; a dSpike can
            also not start while the previous one is still active (see
            :meth:`.Dendrite.dspikes`).
        """

        # dSpike names in this model (event ids are '<name>_<compartment>')
        names = []
        for comp in self._compartments:
            if isinstance(comp, Dendrite) and comp._dspike_params:
                for event_id in comp._dspike_params:
                    name = event_id[:-len(comp.name) - 1]
                    if name not in names:
                        names.append(name)
        if event_name not in names:
            raise ValueError(
                f"Unknown dSpike name '{event_name}'. Available names: "
                f"{', '.join(names) or 'none'}.")

        check_units(threshold, volt, 'threshold')
        updates = []   # everything is checked before any dendrite changes
        for comp in self._compartments:
            event_id = f"{event_name}_{comp.name}"
            if event_id not in (getattr(comp, '_dspike_params', None) or {}):
                continue
            d = {f"Vth_{event_id}": threshold,
                 f"duration_rise_{event_id}": comp._time_param(duration_rise, 'duration_rise'),
                 f"duration_fall_{event_id}": comp._time_param(duration_fall, 'duration_fall'),
                 f"E_rise_{event_name}": comp._ionic_param(reversal_rise, 'reversal_rise'),
                 f"E_fall_{event_name}": comp._ionic_param(reversal_fall, 'reversal_fall'),
                 f"offset_fall_{event_id}": comp._time_param(offset_fall, 'offset_fall'),
                 f"refractory_{event_id}": comp._time_param(refractory, 'refractory')}
            # Only the arguments that were given change; the others keep their
            # current values.
            given = {k: v for k, v in d.items() if v is not None}
            for added in (comp._extra_params, self._extra_params):
                check_not_added(added, given, 'config_dspikes()')
            updates.append((comp._dspike_params[event_id], given))
        for params, given in updates:
            params.update(given)

    def make_neurongroup(self,
                         N: int,
                         method: str = 'euler',
                         threshold: Optional[str] = None,
                         reset: Optional[str] = None,
                         second_reset: Optional[str] = None,
                         spike_width: Optional[Quantity] = None,
                         refractory: Union[Quantity, str, bool] = False,
                         init_rest: bool = True,
                         init_events: bool = True,
                         show: bool = False,
                         events: Optional[dict] = None,
                         **kwargs
                         ) -> NeuronGroup:
        """
        Returns a Brian2 NeuronGroup object from a NeuronModel. A second reset
        can give somatic action potentials a more realistic shape, which also
        unlocks dendritic backpropagation. This method can also take the other
        parameters that are accepted by Brian's
        :doc:`NeuronGroup <brian2:reference/brian2.groups.neurongroup.NeuronGroup>`.

        Parameters
        ----------
        N : int
            The number of neurons in the group.
        method : str, optional
            The numerical integration method. Either a string with the name of a
            registered method (e.g. "euler") or a function that receives an
            `Equations` object and returns the corresponding abstract code, by
            default ``'euler'``.
        threshold : str, optional
            The condition which produces spikes. Should be a single line boolean
            expression.
        reset : str, optional
            The (possibly multi-line) string with the code to execute on reset.
        refractory : (Quantity, str), optional
            Either the length of the refractory period (e.g. ``2*ms``), a string
            expression that evaluates to the length of the refractory period
            after each spike (e.g. ``'(1 + rand())*ms'``), or a string expression
            evaluating to a boolean value, given the condition under which the
            neuron stays refractory after a spike (e.g. ``'v > -20*mV'``).
        second_reset : str, optional
            Code executed ``spike_width`` after each somatic spike (e.g.
            ``'V_soma = -55*mV'``), for more realistic somatic spikes: ``reset``
            sets the spike peak and ``second_reset`` the post-spike voltage.
            Requires ``refractory`` to be longer than ``spike_width`` by at
            least one time step (a string ``refractory`` is not checked).
        spike_width : Quantity, optional
            The time interval between the two resets.
        init_rest : bool, optional
            Option to automatically initialize the voltages of all compartments
            at the specified resting potentials, by default True.
        init_events : bool, optional
            Option to automatically initialize all custom events that are
            required for dendritic spiking, by default True.
        show : bool, optional
            Option to print the automatically initialized parameters, by default
            False.
        events : dict, optional
            Your own custom events, as ``{name: condition}`` (e.g.
            ``{'plateau': 'V_dend > -50*mV'}``). They are added to the dSpikes
            and the second reset. Use ``run_on_event`` of the returned group to
            set what an event does. An event happens at every time step in which
            its condition is true.
        **kwargs: optional
            All other parameters accepted by Brian's NeuronGroup, except
            ``namespace`` and ``model`` (use :meth:`add_params` and
            :meth:`add_equations`).

        Returns
        -------
        NeuronGroup
            The neuron group. A second reset, if given, is part of the group.
        """
        _check_group_arguments(kwargs, self)
        all_events = dict(self.events)
        for name, condition in (events or {}).items():
            if name in all_events or name in ('spike', 'second_reset'):
                raise ValueError(
                    f"The event name '{name}' is already used by Dendrify or "
                    "Brian. Please rename your event.")
            all_events[name] = condition

        use_second_reset = second_reset is not None or spike_width is not None
        if use_second_reset:
            if second_reset is None or spike_width is None:
                raise ValueError(
                    "If you wish to have a more realistic action potential "
                    "shape, please provide valid values for both "
                    "[second_reset] and [spike_width].")
            check_units(spike_width, second, 'spike_width')
            if refractory is False or refractory is None:
                raise ValueError(
                    "A second reset needs a refractory period longer than "
                    "spike_width; otherwise the neuron spikes again before "
                    "the second reset.")
            if isinstance(refractory, Quantity):
                # Brian compares times in whole steps, so the check does too
                # (0.85 ms and 0.8 ms are both 8 steps at dt = 0.1 ms).
                dt = _group_dt(kwargs)
                if timestep(refractory, dt) <= timestep(spike_width, dt):
                    raise ValueError(
                        f"refractory ({refractory}) must be longer than "
                        f"spike_width ({spike_width}) by at least one time "
                        f"step (dt = {dt}); otherwise the neuron spikes again "
                        "before the second reset.")

        equations = self.equations
        namespace = self.parameters
        kwargs['dtype'] = _dspike_dtypes(equations, self.event_names,
                                         kwargs.get('dtype'))
        if use_second_reset:
            # The second reset is a custom event of the group itself: it fires
            # exactly spike_width after each spike (Brian's lastspike).
            if 'spike_width_second_reset' in namespace:
                raise ValueError("'spike_width_second_reset' is reserved for "
                                 "the second reset; please rename it.")
            namespace['spike_width_second_reset'] = spike_width
            all_events['second_reset'] = (
                'timestep(t - lastspike, dt) == '
                'timestep(spike_width_second_reset, dt)')
        _check_noise_method(equations, method)
        _report_missing(equations, namespace,
                        [f'{var}_{comp.name}' for comp in self._compartments
                         for var in ('EL', 'C', 'gL')])

        group = NeuronGroup(N,
                            method=method,
                            threshold=threshold,
                            reset=reset,
                            refractory=refractory,
                            model=equations,
                            events=all_events,
                            namespace=namespace,
                            **kwargs)

        if init_rest:
            for comp in self._compartments:
                v_rest = comp._ephys_object.v_rest
                if v_rest is None:
                    logger.warning(
                        "No resting potential for '%s', so V_%s was not "
                        "initialised. Pass v_rest to the compartment or the "
                        "NeuronModel, or set it on the group.",
                        comp.name, comp.name)
                    continue
                if show:
                    print(f"V_{comp.name} = {repr(v_rest)}")
                setattr(group, f'V_{comp.name}', v_rest)

        if init_events:
            if self.event_actions:
                for event, action in self.event_actions.items():
                    if show:
                        print(f"run_on_event('{event}', '{action}')")
                    # Brian's default slot ('after_resets'): the action runs
                    # in the step of the threshold crossing and sets the
                    # onset to the next step, so recorded conductances line
                    # up with the ones used by the integrator.
                    group.run_on_event(event, action)

        if use_second_reset:
            _check_assignments(second_reset, group.variables, 'second_reset')
            # Like the dSpike actions, the second reset is part of the group, so a
            # Network that contains the group runs it.
            group.run_on_event('second_reset', second_reset)

        return group

    def add_params(self, params_dict: dict):
        """
        Adds custom parameters to a NeuronModel. This is also where to change
        the parameters that all compartments share, such as ``E_AMPA`` (see
        :func:`.default_params`).

        It only adds parameters. A value that is set elsewhere (e.g. with
        ``v_rest``, a coupling conductance, or an argument of
        :meth:`.Compartment.synapse` or :meth:`.Dendrite.dspikes`) raises an
        error.

        Parameters
        ----------
        params_dict : dict
            A dictionary of parameters.
        """
        for comp in self._compartments:
            check_new_params(params_dict, comp._declared_params())
            for name, value in params_dict.items():
                added = comp._extra_params or {}
                if name in added and not same_value(added[name], value):
                    raise ValueError(
                        f"'{name}' was already added to '{comp.name}', with the "
                        f"value {added[name]}. Set it only once.")
        self._extra_params = {**(self._extra_params or {}), **params_dict}

    def add_equations(self, eqs: str):
        """
        Allows adding custom equations.

        Parameters
        ----------
        eqs : str
            A string of Brian-compatible equations.
        """
        if not self._extra_equations:
            self._extra_equations = f"{eqs}"
        else:
            if eqs not in self._extra_equations:
                self._extra_equations += f"\n{eqs}"
            else:
                logger.warning(
                    "The equations you are trying to add already exist in the model."
                )

    def replace_equations(self, eqs_old: str, eqs_new: str):
        """
        Replaces existing equations with custom ones.

        The text is searched in the equations of every compartment, but not
        in equations added with :meth:`add_equations`. Keep the line that sums
        the currents of each compartment (``I_<name> = I_ext_<name> ...``):
        synapses, noise, dSpikes and couplings are added to it.

        Parameters
        ----------
        eqs_old : str
            The existing equations to be replaced.
        eqs_new : str
            The custom equations.
        """
        eqs_found = False
        for comp in self._compartments:
            if eqs_old in comp._equations:
                comp._equations = comp._equations.replace(eqs_old, eqs_new)
                eqs_found = True
        if not eqs_found:
            logger.warning(
                "The equations to be replaced are not found in the model."
            )

    def as_graph(self, figsize: tuple = (6, 4), fontsize: int = 10, fontcolor: str = 'white',
                 scale_nodes: float = 1, color_soma: str = '#4C6C92',
                 color_dendrites: str = '#A7361C', alpha: float = 1,
                 scale_edges: float = 1, seed: Optional[int] = None):
        """
        Plots a graph-like representation of a NeuronModel using the
        :doc:`Graph <networkx:reference/classes/graph>` class and the
        :doc:`Fruchterman-Reingold force-directed algorithm
        <networkx:reference/generated/networkx.drawing.layout.spring_layout>`
        from `Networkx <https://networkx.org/>`_.

        Parameters
        ----------
        figsize : tuple, optional
            Figure size in inches, by default ``(6, 4)``.
        fontsize : int, optional
            The size in pt of each node's name, by default ``10``.
        fontcolor : str, optional
            The color of each node's name, by default ``'white'``.
        scale_nodes : float, optional
            Percentage change in node size, by default ``1``.
        color_soma : str, optional
            Somatic node color, by default ``'#4C6C92'``.
        color_dendrites : str, optional
            Dendritic nodes color, by default ``'#A7361C'``.
        alpha : float, optional
            Nodes color opacity, by default ``1``.
        scale_edges : float, optional
            The percentage change in edges length, by default ``1``.
        seed : int, optional
            Set the random state for deterministic node layouts, by default
            ``None``.

        Returns
        -------
        tuple
            The matplotlib ``(fig, ax)``, for further customisation or saving.
        """
        import matplotlib.pyplot as plt
        import networkx as nx

        # Separate soma from dendrites
        soma, dendrites = [], []
        for comp in self._compartments:
            target = soma if isinstance(comp, Soma) else dendrites
            target.append(comp.name)

        # Make graph
        G = nx.Graph()
        G.add_edges_from(self._graph)

        # Visualize it
        fig, ax = plt.subplots(figsize=figsize)
        for d in ['right', 'top', 'left', 'bottom']:
            ax.spines[d].set_visible(False)
        layout = dict(k=0.05*scale_edges, iterations=100, seed=seed)
        if soma:  # pin the (first) soma at the centre
            layout.update(fixed=soma[:1], pos={soma[0]: (0, 0)})
        pos = nx.spring_layout(G, **layout)
        nx.draw_networkx_nodes(G, pos, nodelist=dendrites,
                               node_color=color_dendrites,
                               node_size=1200*scale_nodes, margins=0.1,
                               ax=ax, alpha=alpha)
        nx.draw_networkx_nodes(G, pos, nodelist=soma, node_color=color_soma,
                               node_size=1200*scale_nodes, ax=ax, alpha=alpha)
        nx.draw_networkx_edges(G, pos, alpha=0.5, width=1, ax=ax)
        nx.draw_networkx_labels(G, pos, ax=ax, font_color=fontcolor,
                                font_size=fontsize)
        ax.set_title('Model graph', weight='bold')
        fig.tight_layout()
        plt.show()
        return fig, ax

    @property
    def equations(self) -> str:
        """
        Returns a string containing all model equations.

        Returns
        -------
        str
            All model equations.
        """
        all_eqs = [i._equations for i in self._compartments]
        if self._extra_equations:
            all_eqs.append(self._extra_equations)
        return '\n\n'.join(all_eqs)

    @property
    def parameters(self) -> dict:
        """
        Returns a dictionary containing all model parameters: the library
        defaults, the values of the individual compartments, and those added
        with :meth:`add_params`.

        Returns
        -------
        dict
            All model parameters.

        Raises
        ------
        ValueError
            If two compartments set different values for the same name. Names
            without a compartment suffix are shared by the whole model, so
            they must be set once.
        """
        owners = {}   # name -> the compartment that set it
        d_out = dict(EphysProperties.DEFAULT_PARAMS)
        for comp in self._compartments:
            for key, value in comp._resolved_parameters().items():
                if key in owners and not same_value(d_out[key], value):
                    # dSpikes of the same name share their reversal potentials
                    where = ('config_dspikes' if key.startswith(('E_rise_', 'E_fall_'))
                             else 'add_params')
                    raise ValueError(
                        f"'{key}' is set to {d_out[key]} in '{owners[key]}' and "
                        f"to {value} in '{comp.name}'. A parameter without a "
                        "compartment suffix is shared by the whole model. Set "
                        f"it only once, with NeuronModel.{where}.")
                d_out[key] = value
                owners[key] = comp.name
        d_out.update(self._extra_params or {})
        return d_out

    @property
    def events(self) -> dict:
        """
        Returns a dictionary containing all model custom events for dendritic
        spiking.

        Returns
        -------
        dict
            All model custom events for dendritic spiking.
        """
        d_out = {}
        dendrites = [i for i in self._compartments if isinstance(i, Dendrite)]
        all_events = [i._events for i in dendrites if i._events]
        for d in all_events:
            d_out.update(d)
        return d_out

    @property
    def event_names(self) -> list:
        """
        Returns a list of all event names for dendritic spiking.

        Returns
        -------
        list
            All event names for dendritic spiking
        """
        return list(self.events.keys())

    @property
    def event_actions(self) -> dict:
        """
        Returns a dictionary containing all event actions for dendritic
        spiking.

        Returns
        -------
        list
            All event actions for dendritic spiking
        """
        d_out = {}
        dendrites = [i for i in self._compartments if isinstance(i, Dendrite)]
        all_actions = [i._event_actions for i in dendrites if i._event_actions]
        for d in all_actions:
            d_out.update(d)
        return d_out


class PointNeuronModel:
    """
    Like a :class:`.NeuronModel` but for point-neuron (single-compartment)
    models.

    Parameters
    ----------
    model : str, optional
        A keyword for accessing Dendrify's library models. Available options:
        ``'leakyIF'`` (default), ``'passive'``, ``'adaptiveIF'``, ``'adex'``,
        ``'cadex'``, ``'cadIF'``. To customise a model, start from one of these and use
        :meth:`add_equations` or :meth:`replace_equations`.
    length : ~brian2.units.fundamentalunits.Quantity, optional
        The point neuron's length.
    diameter : ~brian2.units.fundamentalunits.Quantity, optional
        The point neuron's diameter.
    cm : ~brian2.units.fundamentalunits.Quantity, optional
        Specific capacitance (usually μF / cm^2).
    gl : ~brian2.units.fundamentalunits.Quantity, optional
        Specific leakage conductance (usually μS / cm^2).
    cm_abs : ~brian2.units.fundamentalunits.Quantity, optional
        Absolute capacitance (usually pF).
    gl_abs : ~brian2.units.fundamentalunits.Quantity, optional
        Absolute leakage conductance (usually nS).
    v_rest : ~brian2.units.fundamentalunits.Quantity, optional
        Resting membrane voltage.
    """

    def __init__(
        self,
        model: str = 'leakyIF',
        length: Optional[Quantity] = None,
        diameter: Optional[Quantity] = None,
        cm: Optional[Quantity] = None,
        gl: Optional[Quantity] = None,
        cm_abs: Optional[Quantity] = None,
        gl_abs: Optional[Quantity] = None,
        v_rest: Optional[Quantity] = None,
    ):
        self._equations = None
        self._params = None     # set by Dendrify (synapses, noise, ...)
        self._declared = {}     # name -> method that set it (synapse, noise)
        self._synapses = None
        self._extra_equations = None
        self._extra_params = None
        # Add membrane equations:
        self._create_equations(model)
        # Keep track of electrophysiological properties:
        self._ephys_object = EphysProperties(
            name=None,
            length=length,
            diameter=diameter,
            cm=cm,
            gl=gl,
            cm_abs=cm_abs,
            gl_abs=gl_abs,
            v_rest=v_rest,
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
                f"Unknown model '{model}'. Available models: "
                f"{', '.join(MEMBRANE_MODELS)}."
            )
        self._equations = library_point[model]
        defaults = model_defaults(model, '')
        if defaults:
            self._params = {**defaults, **(self._params or {})}


    def replace_equations(self, eqs_old: str, eqs_new: str):
        """
        Replaces existing equations with custom ones, in the model equations
        and in equations added with :meth:`add_equations`.

        Parameters
        ----------
        eqs_old : str
            The existing equations to be replaced.
        eqs_new : str
            The custom equations.
        """
        found = False
        if eqs_old in self._equations:
            self._equations = self._equations.replace(eqs_old, eqs_new)
            found = True
        if self._extra_equations and eqs_old in self._extra_equations:
            self._extra_equations = self._extra_equations.replace(eqs_old, eqs_new)
            found = True
        if not found:
            logger.warning(
                "The equations to be replaced are not found in the model."
            )

    def synapse(self,
                channel: str,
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
        ``s_<channel>_<tag>`` by one in the ``on_pre`` of a Brian
        :class:`~brian2.synapses.synapses.Synapses` object. The current is
        multiplied by the weight ``w_<channel>_<tag>`` (default 1).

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
            equations (e.g. ``g_AMPA_x``).
        t_rise : :class:`~brian2.units.fundamentalunits.Quantity`, optional
            Rise time constant (required for ``'GABA_B'``).
        t_decay : :class:`~brian2.units.fundamentalunits.Quantity`, optional
            Decay time constant (the fast decay for ``'GABA_B'``, where it is
            required). If omitted, give it later with :meth:`add_params`
            (e.g. ``t_AMPA_decay_x``).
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
        >>> neuron = PointNeuronModel(...)
        >>> # an AMPA synapse with instant rise & exponential decay:
        >>> neuron.synapse('AMPA', tag='X', g=1*nS, t_decay=5*ms)
        >>> # same channel, different conductance & source:
        >>> neuron.synapse('AMPA', tag='Y', g=2*nS, t_decay=5*ms)
        >>> # a different channel with both rise & decay kinetics:
        >>> neuron.synapse('NMDA', tag='X', g=1*nS, t_rise=5*ms, t_decay=50*ms)
        >>> # a GABA_B synapse with fast and slow decay:
        >>> neuron.synapse('GABA_B', tag='X', g=1*nS, t_rise=40*ms,
        ...               t_decay=200*ms, t_decay_slow=750*ms)
        """

        add_synapse(self, '', channel, tag, g, t_rise, t_decay, scale_g,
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
        add_noise(self, '', tau, sigma, mean)

    def make_neurongroup(self, N: int, **kwargs) -> NeuronGroup:
        """
        Creates a Brian :class:`~brian2.groups.neurongroup.NeuronGroup` from
        the model's equations and parameters, and sets the membrane voltage
        of every neuron to ``v_rest``.

        Parameters
        ----------
        N : int
            The number of neurons in the group.
        **kwargs
            Passed to :class:`~brian2.groups.neurongroup.NeuronGroup`, e.g.
            ``threshold``, ``reset``, ``refractory`` and ``method``. Unlike
            :meth:`.NeuronModel.make_neurongroup`, ``method`` has no default
            here, so Brian chooses it. With noise, ``method='rk4'`` prints a
            warning (see :meth:`noise`). ``namespace`` and ``model`` are not
            accepted (use :meth:`add_params` and :meth:`add_equations`).

        Returns
        -------
        :class:`~brian2.groups.neurongroup.NeuronGroup`
        """
        _check_group_arguments(kwargs, self)
        equations = self.equations
        namespace = self.parameters
        _check_noise_method(equations, kwargs.get('method', 'euler'))
        _report_missing(equations, namespace, ['EL', 'C', 'gL'])
        group = NeuronGroup(N, model=equations, namespace=namespace, **kwargs)
        if self._ephys_object.v_rest is None:
            logger.warning("No resting potential was given, so V was not "
                           "initialised. Pass v_rest or set it on the group.")
        else:
            group.V = self._ephys_object.v_rest
        return group

    def add_params(self, params_dict: dict):
        """
        Adds custom parameters, e.g. those of an adaptive model or of custom
        equations, and changes shared parameters such as ``E_AMPA`` (see
        :func:`.default_params`).

        It only adds parameters. A value that is set elsewhere (``v_rest``,
        ``cm``, ``gl``, or an argument of :meth:`synapse` or :meth:`noise`)
        raises an error.

        Parameters
        ----------
        params_dict : dict
            A dictionary of parameters.
        """
        check_new_params(params_dict, {**self._ephys_object.declared_parameters(),
                                       **self._declared})
        self._extra_params = {**(self._extra_params or {}), **params_dict}

    def add_equations(self, eqs: str):
        """
        Allows adding custom equations.

        Parameters
        ----------
        eqs : str
            A string of Brian-compatible equations.
        """
        if eqs in self.equations:
            logger.warning(
                "The equations you are trying to add already exist in the model."
            )
        elif not self._extra_equations:
            self._extra_equations = f"{eqs}"
        else:
            self._extra_equations += f"\n{eqs}"

    @property
    def parameters(self) -> dict:
        """
        Returns all the parameters of the model: the library defaults, the
        values of its properties (``EL``, ``C``, ``gL``) and mechanisms, and
        those added with :meth:`add_params`.

        Returns
        -------
        dict
        """
        return {**EphysProperties.DEFAULT_PARAMS,
                **self._ephys_object.derived_parameters(),
                **(self._params or {}), **(self._extra_params or {})}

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
        if self._extra_equations:
            return f"{self._equations}\n\n{self._extra_equations}"
        return self._equations

    @staticmethod
    def g_norm_factor(trise: Quantity, tdecay: Quantity):
        """Same as :meth:`.Compartment.g_norm_factor`."""
        return Compartment.g_norm_factor(trise, tdecay)

    @property
    def dimensionless(self) -> bool:
        """
        Checks if a compartment has been flagged as dimensionless.

        Returns
        -------
        bool
        """
        return bool(self._ephys_object._dimensionless)
