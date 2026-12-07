"""Playground runs headless: builds, simulates and reacts to a slider change."""
import matplotlib.pyplot as plt
import numpy as np
import pytest
from brian2.units import ms, nS

from dendrify import Playground


@pytest.fixture
def playground():
    pg = Playground()
    pg.run()          # show() is a no-op under the Agg backend
    yield pg
    plt.close('all')


def test_initial_simulation_produces_dspikes(playground):
    assert len(playground.M.t) > 0
    assert np.max(playground.M.g_pos[0]) > 0


def test_slider_change_reruns_simulation(playground):
    playground.sliders[2].set_val(0)        # g_rise -> 0 nS
    playground._update_sliders(None)
    assert np.max(playground.M.g_pos[0]) == 0*nS


def test_invalid_parameter_keys_raise():
    with pytest.raises(KeyError):
        Playground().set_model_params({'Cm': 1})


def test_text_boxes_and_reset(playground):
    playground.neuron_boxes[0].set_val('100')      # C in pF
    playground._update_neuron_params(None)
    playground.sim_boxes[1].set_val('50')          # stimulus duration in ms
    playground._update_simulation_params(None)
    assert playground.simulation_params['stim_time'] == 50*ms
    playground._reset(None)
