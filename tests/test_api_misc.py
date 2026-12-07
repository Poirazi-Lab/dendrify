"""Remaining public API: printing, accessors, warning paths and customisation."""
import logging

import numpy as np
import pytest
from brian2.units import cm, mV, ms, nS, ohm, pF, uF, um, uS

from dendrify import Compartment, Dendrite, NeuronModel, PointNeuronModel, Soma
from dendrify.ephysproperties import EphysProperties
from dendrify.utils import DimensionlessCompartmentError


# --------------------------------------------------------------------------- #
# Missing geometry: values are None and a message is logged
# --------------------------------------------------------------------------- #
def test_missing_geometry_gives_none(caplog):
    e = EphysProperties(name='d', length=10*um)  # no diameter
    with caplog.at_level(logging.WARNING):
        assert e.area is None
        assert e.capacitance is None
        assert e.g_leakage is None
        assert e.g_cylinder is None
        assert EphysProperties.g_couple(e, e) is None
    assert caplog.records


def test_dimensionless_without_values_gives_none():
    e = EphysProperties(name='d', cm_abs=10*pF)
    assert e.g_leakage is None
    e2 = EphysProperties(name='d', gl_abs=1*nS)
    assert e2.capacitance is None


def test_ephys_str():
    assert 'ATTRIBUTES' in str(EphysProperties(name='d', cm_abs=1*pF))


# --------------------------------------------------------------------------- #
# Compartment accessors and printing
# --------------------------------------------------------------------------- #
def test_compartment_geometry_accessors():
    c = Soma('soma', length=20*um, diameter=20*um, cm=1*uF/cm**2, gl=50*uS/cm**2)
    assert c.area == c._ephys_object.area
    assert c.capacitance == c._ephys_object.capacitance
    assert c.g_leakage == c._ephys_object.g_leakage


def test_compartment_and_dendrite_str():
    assert 'EQUATIONS' in str(Compartment('c', cm_abs=1*pF, gl_abs=1*nS))
    d = Dendrite('d', cm_abs=1*pF, gl_abs=1*nS)
    d.dspikes('Na', g_rise=1*nS, g_fall=1*nS)
    assert 'spike_Na_d' in str(d)


def test_dendrite_without_events():
    d = Dendrite('d')
    assert d.events == {} and d.event_names == []


def test_duplicate_or_missing_equation_edits_warn(caplog):
    c = Soma('soma')
    with caplog.at_level(logging.WARNING):
        c.add_equations(c.equations.splitlines()[0])
        c.replace_equations('not there', 'x')
    assert len(caplog.records) == 2


def test_connect_rejects_non_conductance_types():
    a, b = Soma('a', cm_abs=1*pF, gl_abs=1*nS), Dendrite('b', cm_abs=1*pF, gl_abs=1*nS)
    with pytest.raises(ValueError):
        a.connect(b, g=5)


def test_invalid_time_and_reversal_types():
    d = Dendrite('d')
    with pytest.raises(ValueError):
        d._timestep(5, 0.1*ms)
    with pytest.raises(ValueError):
        d._ionic_param(5)


# --------------------------------------------------------------------------- #
# NeuronModel customisation
# --------------------------------------------------------------------------- #
def model():
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    return NeuronModel([(soma, dend, 15*nS)], v_rest=-60*mV)


def test_model_add_and_replace_equations(caplog):
    m = model()
    m.add_equations('dz/dt = -z/(10*ms) : 1')
    m.add_equations('dq/dt = -q/(10*ms) : 1')
    assert 'dz/dt' in m.equations and 'dq/dt' in m.equations
    m.replace_equations('I_ext_soma  :amp', 'I_ext_soma  :amp (constant)')
    assert '(constant)' in m.equations
    with caplog.at_level(logging.WARNING):
        m.add_equations('dz/dt = -z/(10*ms) : 1')
        m.replace_equations('not there', 'x')
    assert len(caplog.records) == 2


def test_model_level_area_params_rejected_for_dimensionless():
    soma = Soma('soma', cm_abs=200*pF, gl_abs=10*nS)
    dend = Dendrite('dend', cm_abs=50*pF, gl_abs=2.5*nS)
    with pytest.raises(DimensionlessCompartmentError):
        NeuronModel([(soma, dend, 15*nS)], cm=1*uF/cm**2)


@pytest.mark.xfail(reason="A16: a misspelled variable in second_reset becomes a "
                          "temporary, so the second reset silently does nothing")
def test_second_reset_with_unknown_variable_raises():
    with pytest.raises(ValueError):
        model().make_neurongroup(1, threshold='V_soma > -40*mV', reset='V_soma = 40*mV',
                                 second_reset='V_somma = -50*mV', spike_width=0.8*ms,
                                 refractory=4*ms)


# --------------------------------------------------------------------------- #
# PointNeuronModel accessors and printing
# --------------------------------------------------------------------------- #
def test_point_accessors_and_str():
    p = PointNeuronModel(length=20*um, diameter=20*um, cm=1*uF/cm**2, gl=50*uS/cm**2,
                         v_rest=-65*mV)
    assert p.area == p._ephys_object.area
    assert p.capacitance == p._ephys_object.capacitance
    assert p.g_leakage == p._ephys_object.g_leakage
    assert not p.dimensionless
    assert 'EQUATIONS' in str(p)
    p.add_equations('dz/dt = -z/(10*ms) : 1')
    p.add_equations('dq/dt = -q/(10*ms) : 1')
    assert 'dq/dt' in p.equations


def test_point_and_compartment_norm_factor_agree():
    np.testing.assert_allclose(PointNeuronModel.g_norm_factor(2*ms, 7*ms),
                               Compartment.g_norm_factor(2*ms, 7*ms))
