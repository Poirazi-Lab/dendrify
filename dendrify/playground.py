from time import time

import numpy as np
from brian2.core.functions import timestep
from brian2.units import Quantity, ms, mV, mvolt, nS, pA, pF
from matplotlib.pyplot import rc_context, show, subplots
from matplotlib.widgets import Button, RadioButtons, Slider, TextBox

PLOT_STYLE = {
    "axes.edgecolor": '0.97',
    "axes.facecolor": '0.97',
    "axes.labelsize": 10,
    "axes.titlesize": 11,
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "grid.color": "0.8",
    'grid.linestyle': ":",
    "legend.edgecolor": 'none',
    "legend.fontsize": 10,
    "xtick.color": 'none',
    "xtick.labelcolor": 'black',
    "xtick.labelsize": 10,
    "ytick.color": 'none',
    "ytick.labelcolor": 'black',
    "ytick.labelsize": 10
}


def simulate_dspike_compartment(C, gL, EL, current, threshold, g_rise, g_fall,
                                duration_rise, duration_fall, offset_fall,
                                refractory, reversal_rise, reversal_fall,
                                idle_period, stim_time, post_stim_time, dt):
    """
    Simulates a single compartment with one dSpike mechanism, using exactly the
    rules of :meth:`.Dendrite.dspikes` (forward Euler, half-open windows,
    refractoriness counted from the onset, no re-triggering while active).

    All arguments are Brian quantities. The current is injected during
    ``stim_time``, after ``idle_period``. ``tests/test_playground.py`` checks
    that the result equals a Dendrify ``Dendrite`` simulated with Brian.

    Returns
    -------
    tuple of numpy arrays
        Time (ms), voltage (mV), rise and fall conductances (nS), each recorded
        at the start of every time step (like a default StateMonitor).
    """
    f = lambda q, unit: float(q / unit)  # noqa: E731  plain floats in SI-like units
    dt_ms = f(dt, ms)
    n_idle, n_stim, n_post = (timestep(x, dt) for x in (idle_period, stim_time, post_stim_time))
    n_steps = n_idle + n_stim + n_post
    rise_end = timestep(duration_rise, dt)
    fall_start = timestep(offset_fall, dt)
    fall_end = fall_start + timestep(duration_fall, dt)
    wait = max(timestep(refractory, dt), rise_end, fall_end)

    # Work in mV, nS, pF, pA and ms (consistent: nS * mV = pA, pA / pF = mV/ms)
    C_, gL_, EL_, I_ = f(C, pF), f(gL, nS), f(EL, mV), f(current, pA)
    vth, g_r, g_f = f(threshold, mV), f(g_rise, nS), f(g_fall, nS)
    E_r, E_f = f(reversal_rise, mV), f(reversal_fall, mV)

    v = np.empty(n_steps)
    g_pos = np.zeros(n_steps)
    g_neg = np.zeros(n_steps)
    V, onset = EL_, None
    for k in range(n_steps):
        v[k] = V
        gr = gf = 0.0
        if onset is not None:
            elapsed = k - onset
            if elapsed < rise_end:
                gr = g_r
            if fall_start <= elapsed < fall_end:
                gf = g_f
        g_pos[k], g_neg[k] = gr, gf
        I_ext = I_ if n_idle <= k < n_idle + n_stim else 0.0
        V = V + dt_ms * (gL_ * (EL_ - V) + I_ext + gr * (E_r - V) + gf * (E_f - V)) / C_
        # threshold check after the update; the dSpike starts with the next step
        if V >= vth and (onset is None or k + 1 - onset >= wait):
            onset = k + 1
    t = np.arange(n_steps) * dt_ms
    return t, v, g_pos, g_neg


def _spread_row(buttons):
    """Spread one-line radio buttons over the width of their Axes: the first
    stays at the left margin, the last ends at the same margin from the right.
    Clicks are matched to the current positions of the circles and labels."""
    ax = buttons.ax
    renderer = ax.figure.canvas.get_renderer()
    circles = ax.collections[0]
    xs = circles.get_offsets()[:, 0]
    margin = xs[0]
    widths = [label.get_position()[0] - x
              + label.get_window_extent(renderer).width / ax.bbox.width
              for x, label in zip(xs, buttons.labels)]
    gap = (1 - 2 * margin - sum(widths)) / max(len(widths) - 1, 1)
    offsets = circles.get_offsets()
    x = margin
    for i, (label, width) in enumerate(zip(buttons.labels, widths)):
        label.set_x(label.get_position()[0] - xs[i] + x)
        offsets[i, 0] = x
        x += width + gap
    circles.set_offsets(offsets)


class Playground:
    """
    A class that creates a graphical user interface for interactively visualizing,
    exploring, and calibrating dendritic spikes in Dendrify.

    The dSpike mechanism is identical to :meth:`.Dendrite.dspikes`; it is
    simulated with a small dedicated engine so that the plots update instantly
    when parameters change.
    """
    SIMULATION_PARAMS = {
        'idle_period': 5 * ms,
        'stim_time': 100 * ms,
        'post_stim_time': 50 * ms,
        'dt': 0.1 * ms
    }

    MODEL_PARAMS = {
        'C': 80 * pF,
        'gL': 3 * nS,
        'EL': -70. * mvolt,
        'reversal_fall': -89 * mV
    }

    SLIDER_PARAMS = {
        'current': [0, 200, 120, 2, pA],
        'threshold': [-70, 0, -40, 0.5, mV],
        'g_rise': [0, 40, 20, 0.5, nS],
        'g_fall': [0, 40, 20, 0.5, nS],
        'duration_rise': [0, 50, 2, 0.5, ms],
        'duration_fall': [0, 50, 3, 0.5, ms],
        'offset_fall': [0, 55, 1, 0.5, ms],
        'refractory': [0, 100, 5, 0.5, ms]
    }

    # Reversal potential of the rise phase, chosen with radio buttons: the
    # E_Na and E_Ca defaults of Dendrify. The first one is selected at start.
    REVERSAL_RISE = {
        'Na': 70 * mV,
        'Ca': 136 * mV
    }

    def __init__(self):
        self.simulation_params = self.SIMULATION_PARAMS.copy()
        self.model_params = self.MODEL_PARAMS.copy()
        self.slider_params = self.SLIDER_PARAMS.copy()
        self.timeit = False

    def run(self, timeit=False) -> None:
        """
        Initializes the graphical environment, allowing the user to interact with
        the model by adjusting slider values, neuron parameters, and simulation
        parameters.

        Parameters
        ----------
        timeit : bool
            If True, prints the time taken to run a simulation.
        """
        self.timeit = timeit
        with rc_context(PLOT_STYLE):
            self._setup_plot()
            self._run_simulation()
            self._initial_plot()

        for slider in self.sliders:
            slider.on_changed(self._update_sliders)
        self.reversal_buttons.on_clicked(self._update_sliders)

        for neuron_box in self.neuron_boxes:
            neuron_box.on_submit(self._update_neuron_params)
            neuron_box.initial_text = neuron_box.text

        for sim_box in self.sim_boxes:
            sim_box.on_submit(self._update_simulation_params)
            sim_box.initial_text = sim_box.text

        self.reset_button.on_clicked(self._reset)

        show()

    def set_model_params(self, user_model_params: dict[str, Quantity]) -> None:
        """
        Updates the default model parameters with new values provided by the user.

        Parameters
        ----------
        user_model_params : dict[str, ~brian2.units.fundamentalunits.Quantity]
            A dictionary containing the new model parameters. Valid keys are:
            ``'C'``, ``'gL'``, ``'EL'``, and ``'reversal_fall'``. The
            corresponding values are expected to be in units of ``pF``, ``nS``,
            ``mV``, and ``mV``, respectively.

        Examples
        --------
        >>> playground.set_model_params({'C': 100 * pF, 'gL': 2 * nS, 'EL': -65 * mV})
        """
        self._update_params(self.model_params, user_model_params)

    def set_slider_params(self, user_slider_params: dict[str, list]) -> None:
        """
        Updates the default slider parameters with new values provided by the user.

        Parameters
        ----------
        user_slider_params : dict[str, list]
            A dictionary containing the new slider parameters. Valid keys are:

            - ``'current'``
            - ``'threshold'``
            - ``'g_rise'``
            - ``'g_fall'``
            - ``'duration_rise'``
            - ``'duration_fall'``
            - ``'offset_fall'``
            - ``'refractory'``

            The corresponding values must be in the format:
            ``[min value, max value, initial value, step, unit]``. The first
            four elements are numbers. The unit is a Brian
            :class:`~brian2.units.fundamentalunits.Quantity`. The reversal
            potential of the rise phase is chosen with radio buttons (Na or Ca).

        Examples
        --------
        >>> playground.set_slider_params({'current': [0, 300, 150, 5, pA],
        ...                               'threshold': [-65, 0, -30, 1.0, mV]})
        """
        self._update_params(self.slider_params, user_slider_params)

    def _update_params(self, params, user_params):
        invalid_keys = [key for key in user_params if key not in params]
        if invalid_keys:
            raise KeyError(f"Invalid keys: {invalid_keys}. Valid keys are: {list(params.keys())}")
        params.update(user_params)

    def _slider_values(self):
        """Current slider values as quantities."""
        return {name: slider.val * spec[-1]  # spec = [min, max, init, step, unit]
                for slider, (name, spec) in zip(self.sliders, self.slider_params.items())}

    def _reversal_rise(self):
        """The reversal potential selected with the radio buttons."""
        labels = [label.get_text() for label in self.reversal_buttons.labels]
        index = labels.index(self.reversal_buttons.value_selected)
        return list(self.REVERSAL_RISE.values())[index]

    def _run_simulation(self):
        if self.timeit:
            start = time()
        self.t, self.V, self.g_pos, self.g_neg = simulate_dspike_compartment(
            **self.model_params, **self._slider_values(),
            reversal_rise=self._reversal_rise(), **self.simulation_params)
        if self.timeit:
            print(f"Simulation run in {time()-start:.4f} s")

    def _setup_plot(self):
        scale = 0.75
        fig, axes = subplots(2, 1, figsize=[16*scale, 9*scale], sharex=True)
        ax1, ax2 = axes
        fig.canvas.manager.set_window_title('dSpike Playground')
        fig.subplots_adjust(top=0.95, bottom=0.07, left=0.09, right=0.6, hspace=0.15, wspace=0.2)
        ax1.set_ylabel('Voltage (mV)')
        ax2.set_ylabel('Conductance (nS)')
        ax2.set_xlabel('Time (ms)')
        ax1.grid(True)
        ax2.grid(True)
        ax1.set_title('Membrane response', fontsize=11, fontweight='bold', loc='left')
        ax2.set_title('dSpike channels', fontsize=11, fontweight='bold', loc='left')

        self.sliders = self._create_sliders(fig)
        self.reversal_buttons = self._create_reversal_buttons(fig)
        self.neuron_boxes = self._create_neuron_boxes(fig)
        self.sim_boxes = self._create_simulation_boxes(fig)
        self.reset_button = self._create_reset_button(fig)

        self.fig, self.ax1, self.ax2 = fig, ax1, ax2

    def _initial_plot(self):
        self.line1, = self.ax1.plot(self.t, self.V)
        self.line2, = self.ax2.plot(self.t, self.g_pos, label='g_rise', c='black')
        self.line3, = self.ax2.plot(self.t, -self.g_neg, label='- g_fall', c='firebrick')
        self.ax2.legend()

    def _create_sliders(self, fig):
        sliders = []
        for i, (label, (valmin, valmax, valinit, valstep, unit)) in enumerate(self.slider_params.items()):
            ax = fig.add_axes([0.78, 0.92 - i * 0.045, 0.15, 0.025])
            slider = Slider(
                ax,
                f'{label} ({unit})  ', valmin, valmax,
                valinit=valinit, valstep=valstep, track_color='0.92'
            )
            sliders.append(slider)
            if i == 0:
                ax.set_title('Parameters', fontsize=11, fontweight='bold', loc='left', x=-0.8, y=1.1)
        return sliders

    def _create_reversal_buttons(self, fig):
        # The row after the sliders, labelled like them: the buttons side by
        # side with matplotlib >= 3.11, stacked with older versions.
        row = 0.92 - len(self.sliders) * 0.045
        ax = fig.add_axes([0.78, row, 0.15, 0.025])
        ax.set_facecolor('none')
        labels = [f'{ion} ({value / mV:g})' for ion, value in self.REVERSAL_RISE.items()]
        try:
            buttons = RadioButtons(ax, labels, active=0, activecolor='C0',
                                   layout='horizontal')
            _spread_row(buttons)
        except TypeError:  # matplotlib < 3.11 has no layout argument
            ax.set_position([0.78, row - 0.04, 0.15, 0.07])
            buttons = RadioButtons(ax, labels, active=0, activecolor='C0')
        ax.text(-0.02, 0.5, 'reversal_rise (mV)  ', transform=ax.transAxes,
                ha='right', va='center')
        return buttons

    def _create_reset_button(self, fig):
        ax_reset = fig.add_axes([0.82, 0.07, 0.07, 0.035])
        return Button(ax_reset, 'Reset', color='indianred', hovercolor='0.95')

    def _create_neuron_boxes(self, fig):
        text_boxes = {
            'C (pF)  ': (self.model_params["C"] / pF),
            'gL (nS)  ': (self.model_params["gL"] / nS),
            'EL (mV)  ': (self.model_params["EL"] / mV)
        }
        text_box_axes = [fig.add_axes([0.78, 0.445 - i * 0.05, 0.15, 0.03]) for i in range(len(text_boxes))]
        text_boxes_widgets = [
            TextBox(ax, label, initial=f'{value:.1f}', textalignment='center', color='0.95', hovercolor='1')
            for ax, (label, value) in zip(text_box_axes, text_boxes.items())
        ]
        text_box_axes[0].set_title('Neuron', fontsize=11, fontweight='bold', loc='left', x=-0.8, y=1.1)
        return text_boxes_widgets

    def _create_simulation_boxes(self, fig):
        text_boxes = {
            'idle_period (ms)  ': (self.simulation_params["idle_period"] / ms),
            'stim_time (ms)  ': (self.simulation_params["stim_time"] / ms),
            'post_stim_time (ms)  ': (self.simulation_params["post_stim_time"] / ms)
        }
        text_box_axes = [fig.add_axes([0.78, 0.24 - i * 0.05, 0.15, 0.03]) for i in range(len(text_boxes))]
        text_boxes_widgets = [
            TextBox(ax, label, initial=f'{value:.1f}', textalignment='center', color='0.95', hovercolor='1')
            for ax, (label, value) in zip(text_box_axes, text_boxes.items())
        ]
        text_box_axes[0].set_title('Protocol', fontsize=11, fontweight='bold', loc='left', x=-0.8, y=1.1)
        return text_boxes_widgets

    def _reset(self, event):
        for slider in self.sliders:
            slider.reset()
        self.reversal_buttons.set_active(0)
        for neuron_box in self.neuron_boxes:
            neuron_box.set_val(neuron_box.initial_text)
        for sim_box in self.sim_boxes:
            sim_box.set_val(sim_box.initial_text)

    def _update_sliders(self, val):
        self._run_simulation()
        self._update_plot()

    def _update_neuron_params(self, expr):
        try:
            self.model_params.update({
                'C': float(self.neuron_boxes[0].text) * pF,
                'gL': float(self.neuron_boxes[1].text) * nS,
                'EL': float(self.neuron_boxes[2].text) * mV
            })
        except ValueError:
            return  # ignore incomplete or invalid input while typing
        self._run_simulation()
        self._update_plot()

    def _update_simulation_params(self, expr):
        try:
            self.simulation_params.update({
                'idle_period': float(self.sim_boxes[0].text) * ms,
                'stim_time': float(self.sim_boxes[1].text) * ms,
                'post_stim_time': float(self.sim_boxes[2].text) * ms
            })
        except ValueError:
            return
        self._run_simulation()
        self._update_plot(change_x=True)

    def _update_plot(self, change_x=False):
        if change_x:
            for line in (self.line1, self.line2, self.line3):
                line.set_xdata(self.t)
            self.ax1.set_xlim(left=self.t.min(), right=self.t.max())
            self.ax2.set_xlim(left=self.t.min(), right=self.t.max())

        self.line1.set_ydata(self.V)
        self.line2.set_ydata(self.g_pos)
        self.line3.set_ydata(-self.g_neg)
        self.ax1.set_ylim(top=self.V.max() + 2, bottom=self.V.min() - 2)
        self.ax2.set_ylim(top=self.g_pos.max() + 2, bottom=-self.g_neg.max() - 2)
        # draw_idle merges the redraw requests that pile up while a slider
        # is dragged, so the figure is rendered at most once per GUI cycle.
        self.fig.canvas.draw_idle()
