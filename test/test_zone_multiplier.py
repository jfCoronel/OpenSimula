"""Zones with a multiplier: a Space or Load_space with ``multiplier`` N stands for N
equal zones, simulated once, whose systems serve the N of them. A zone with multiplier
N and a system N times bigger gives the same as one zone with the system: the same
temperatures, N times the energy of the system."""

import numpy as np
import pytest

from test_HVAC_DX_multizone import project, simulate, v
from test_radiators import load_space_radiators, office, with_radiant


def set_parameter(data, name, **parameters):
    for c in data["components"]:
        if c["name"] == name:
            c.update(parameters)
    return data


def test_dx_system_for_two_equal_zones():
    """A DX unit twice as big for a zone with multiplier 2: as the unit for one zone,
    and as two equal zones served by it with half of the air each."""
    one = simulate(project([2000], {"spaces": "zone_0"}))
    data = set_parameter(project([2000], {"spaces": "zone_0"}, scale=2), "zone_0", multiplier=2)
    two = simulate(data)
    assert np.allclose(v(two, "zone_0", "temperature"), v(one, "zone_0", "temperature"), atol=0.01)
    assert np.allclose(v(two, "zone_0", "abs_humidity"), v(one, "zone_0", "abs_humidity"), atol=0.01)
    assert np.allclose(v(two, "system", "Q_sensible"), 2 * v(one, "system", "Q_sensible"), rtol=1e-3, atol=1)
    assert np.allclose(v(two, "system", "power"), 2 * v(one, "system", "power"), rtol=1e-3, atol=1)
    # the heat of the system stored in the zone: that of one of them
    assert np.allclose(v(two, "zone_0", "system_sensible_heat"), v(one, "zone_0", "system_sensible_heat"),
                       rtol=1e-3, atol=1)
    pair = simulate(project([2000, 2000], {"spaces": ["zone_0", "zone_1"], "air_flow_fractions": [0.5, 0.5]},
                            scale=2))
    assert np.allclose(v(two, "zone_0", "temperature"), v(pair, "zone_1", "temperature"), atol=0.01)
    assert np.allclose(v(two, "system", "power"), v(pair, "system", "power"), rtol=1e-3, atol=1)


@pytest.mark.parametrize("fraction", [0.0, 0.3])
def test_radiators_of_a_space(fraction):
    """The office of the examples (a Space of a building) with multiplier 2 and twice
    the radiators: the same temperatures (also of its surfaces, with the radiant part),
    twice the heat of the radiators and the floor area in the indicators."""
    one = simulate(with_radiant(office(days=5), fraction))
    data = set_parameter(with_radiant(office(days=5, units=4), fraction), "office", multiplier=2)
    data["components"].append({"type": "Energy_indicators", "name": "energy"})
    two = simulate(data)
    assert np.allclose(v(two, "office", "temperature"), v(one, "office", "temperature"), atol=0.01)
    assert np.allclose(v(two, "radiators", "Q"), 2 * v(one, "radiators", "Q"), rtol=1e-3, atol=1)
    assert np.allclose(v(two, "office", "u_system_sensible_heat"), v(one, "office", "u_system_sensible_heat"),
                       rtol=1e-3, atol=1)
    area = one.component("office").parameter("floor_area").value
    assert two.component("energy").reference_area() == pytest.approx(2 * area)


def test_radiators_to_the_mass_of_a_load_space(monkeypatch):
    import test_radiators

    one, zone = load_space_radiators(0.8)
    original = test_radiators.simulate

    def doubled(data):  # the same with multiplier 2 and twice the radiators
        set_parameter(data, zone, multiplier=2)
        set_parameter(data, "radiators", number_of_units=4)
        return original(data)

    monkeypatch.setattr(test_radiators, "simulate", doubled)
    two, _ = load_space_radiators(0.8)
    assert np.allclose(v(two, zone, "temperature"), v(one, zone, "temperature"), atol=0.01)
    assert np.allclose(v(two, zone, "mass_temperature"), v(one, zone, "mass_temperature"), atol=0.01)
    assert np.allclose(v(two, "radiators", "Q"), 2 * v(one, "radiators", "Q"), rtol=1e-3, atol=1)


def test_comfort_zone_hours():
    """Comfort_indicators: the TOTAL zone-hours count a zone with multiplier N N times;
    BUILDING (time) does not change."""
    data = project([12000], {"spaces": "zone_0"}, days=1)  # more load than capacity
    data["components"].append({"type": "Comfort_indicators", "name": "comfort"})
    one = simulate(data)
    data2 = set_parameter(project([12000], {"spaces": "zone_0"}, scale=2, days=1), "zone_0", multiplier=2)
    data2["components"].append({"type": "Comfort_indicators", "name": "comfort"})
    two = simulate(data2)
    t1, t2 = one.component("comfort").report().zones, two.component("comfort").report().zones
    assert t1.loc["zone_0", "Hours outside"] > 0
    assert t2.loc["zone_0", "Hours outside"] == pytest.approx(t1.loc["zone_0", "Hours outside"])
    assert t2.loc["TOTAL", "Hours outside"] == pytest.approx(2 * t1.loc["TOTAL", "Hours outside"])
    assert t2.loc["BUILDING", "Hours outside"] == pytest.approx(t1.loc["BUILDING", "Hours outside"])


def test_radiant_floor_needs_multiplier_1():
    import opensimula as osm
    from test_radiant_floor import floor_office

    sim = osm.Simulation()
    sim.console_print = False
    pro = sim.new_project("p")
    pro.read_dict(set_parameter(floor_office(days=1), "office", multiplier=2))
    errors = " ".join(m.text for m in pro.component("floor_heating").check())
    assert "multiplier of its space must be 1" in errors
