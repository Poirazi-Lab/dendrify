"""EphysProperties: geometry-derived quantities against analytic formulas."""
from math import pi

import pytest
from brian2.units import cm, mV, nS, ohm, pF, uF, um, uS

import dendrify
from dendrify.ephysproperties import EphysProperties
from dendrify.utils import DimensionlessCompartmentError
from helpers import assert_quantity_close


def physical(**kw):
    params = dict(name='d', length=100*um, diameter=2*um, cm=1*uF/cm**2,
                  gl=50*uS/cm**2, r_axial=150*ohm*cm, v_rest=-70*mV)
    params.update(kw)
    return EphysProperties(**params)


def test_area_is_open_cylinder_times_factors():
    e = physical(scale_factor=2.0, spine_factor=1.5)
    assert_quantity_close(e.area, pi * 100*um * 2*um * 3.0)


def test_capacitance_and_leak_scale_with_area():
    e = physical()
    assert_quantity_close(e.capacitance, e.area * 1*uF/cm**2)
    assert_quantity_close(e.g_leakage, e.area * 50*uS/cm**2)


def test_g_cylinder_matches_axial_resistance():
    e = physical()
    r_axial = 4 * 150*ohm*cm * 100*um / (pi * (2*um)**2)
    assert_quantity_close(e.g_cylinder, 1 / r_axial)


def test_g_couple_is_series_of_two_half_cylinders():
    a, b = physical(), physical(name='b', length=50*um, diameter=1*um)
    ra = 4 * 150*ohm*cm * 100*um / (pi * (2*um)**2)
    rb = 4 * 150*ohm*cm * 50*um / (pi * (1*um)**2)
    expected = 1 / ((ra + rb) / 2)
    assert_quantity_close(EphysProperties.g_couple(a, b), expected)
    assert_quantity_close(EphysProperties.g_couple(b, a), expected)


def test_dimensionless_uses_absolute_values():
    e = EphysProperties(name='d', cm_abs=50*pF, gl_abs=2*nS, v_rest=-65*mV)
    assert e.capacitance == 50*pF
    assert e.g_leakage == 2*nS
    assert e.area is None


def test_dimensionless_rejects_geometry():
    with pytest.raises(DimensionlessCompartmentError):
        EphysProperties(name='d', cm_abs=50*pF, length=10*um)


def test_dimensionless_cannot_compute_coupling():
    a = EphysProperties(name='a', cm_abs=50*pF, gl_abs=2*nS)
    with pytest.raises(DimensionlessCompartmentError):
        EphysProperties.g_couple(a, physical())
    with pytest.raises(DimensionlessCompartmentError):
        a.g_cylinder


def test_parameters_have_suffixed_names_and_defaults():
    params = physical().parameters
    assert params['EL_d'] == -70*mV
    assert_quantity_close(params['C_d'], physical().capacitance)
    assert_quantity_close(params['gL_d'], physical().g_leakage)
    for key, value in EphysProperties.DEFAULT_PARAMS.items():
        assert params[key] == value


def test_parameters_without_name_are_unsuffixed():
    params = EphysProperties(cm_abs=50*pF, gl_abs=2*nS, v_rest=-65*mV).parameters
    assert {'EL', 'C', 'gL'} <= params.keys()


def test_update_default_params_changes_defaults():
    dendrify.update_default_params({'E_GABA': -70*mV})
    assert dendrify.default_params()['E_GABA'] == -70*mV
    assert physical().parameters['E_GABA'] == -70*mV


@pytest.mark.xfail(reason="A14: default_params() returns the live dict")
def test_default_params_returns_a_copy():
    d = dendrify.default_params()
    d['E_GABA'] = -1*mV
    assert EphysProperties.DEFAULT_PARAMS['E_GABA'] == -80*mV


@pytest.mark.xfail(reason="A9: v_rest=0*mV is treated as missing")
def test_zero_resting_potential_is_kept():
    assert physical(v_rest=0*mV).parameters['EL_d'] == 0*mV
