"""HVAC_DX_system serving several zones (ducted unit, the SIS_Conductos of HULC): the
same supply air to all of them, air_flow_fractions of the air flow each, controlled by
the thermostat of one zone (control "SPACE", control_space) or by the return air of all
of them (control "RETURN_AIR")."""

import pathlib

import numpy as np
import pytest

import opensimula as osm

EX = pathlib.Path(osm.__file__).parent / "examples"


def unit(scale=1):
    return {"type": "DX_unit", "name": "unit", "nominal_air_flow": 0.4 * scale,
            "nominal_total_cooling_capacity": 6000 * scale, "nominal_sensible_cooling_capacity": 4800 * scale,
            "nominal_cooling_power": 2000 * scale, "nominal_heating_capacity": 6500 * scale,
            "nominal_heating_power": 2000 * scale, "indoor_fan_power": 0}


def project(loads, system, scale=1, start="15/01/2001 00:00:00", days=3):
    """Zones defined by their loads (W, positive: heating load) and the DX system."""
    components = [{"type": "File_met", "name": "sevilla", "file_type": "MET",
                   "file_name": str(EX / "sevilla.met")}, unit(scale)]
    for i, load in enumerate(loads):
        components.append({"type": "Load_space", "name": f"zone_{i}", "sensible_load": str(load),
                           "floor_area": 30, "infiltration": "0", "load_infiltration": "0"})
    components.append({"type": "HVAC_DX_system", "name": "system", "equipment": "unit",
                       "air_flow": 0.4 * scale, "heating_setpoint": "21", "cooling_setpoint": "25",
                       **system})
    return {"name": "dx", "time_step": 3600, "n_time_steps": 24 * days, "initial_time": start,
            "simulation_file_met": "sevilla", "components": components}


def simulate(data):
    sim = osm.Simulation()
    sim.console_print = False
    pro = sim.new_project("p")
    pro.read_dict(data)
    errors = [m.text for m in sim.message_list() if m.level == "ERROR"]
    assert not errors, errors
    pro.simulate(progress=lambda i, n: None)
    return pro


def v(pro, component, variable):
    return np.asarray(pro.component(component).variable(variable).values, dtype=float)


def test_two_equal_zones_as_one_zone():
    """Two equal zones with half of the air of a unit twice as big: each one as the zone
    of a single zone unit."""
    one = simulate(project([2000], {"spaces": "zone_0"}))
    two = simulate(project([2000, 2000], {"spaces": ["zone_0", "zone_1"],
                                          "air_flow_fractions": [0.5, 0.5]}, scale=2))
    for zone in ("zone_0", "zone_1"):
        assert np.allclose(v(two, zone, "temperature"), v(one, "zone_0", "temperature"), atol=0.01)
    assert np.allclose(v(two, "system", "Q_sensible"), 2 * v(one, "system", "Q_sensible"), rtol=1e-3, atol=1)
    assert np.allclose(v(two, "system", "power"), 2 * v(one, "system", "power"), rtol=1e-3, atol=1)


def test_thermostat_in_one_zone():
    """The zone of the thermostat at its setpoint; the other one, with more load, gets the
    same air and stays colder. All the heat of the unit goes to the zones."""
    loads = [1500, 3000]  # heating loads
    pro = simulate(project(loads, {"spaces": ["zone_0", "zone_1"], "air_flow_fractions": [0.5, 0.5]}))
    T0, T1 = v(pro, "zone_0", "temperature"), v(pro, "zone_1", "temperature")
    heating = np.isin(v(pro, "system", "state"), [1, 2])
    assert heating.sum() > 24
    assert np.allclose(T0[heating], 21, atol=0.05)
    assert np.all(T1[heating] < T0[heating] - 0.5)
    # the return air is the mean of the zones
    assert np.allclose(v(pro, "system", "T_RA")[heating], 0.5 * (T0 + T1)[heating], atol=0.01)
    # with the thermostat in the other zone, that one is at the setpoint
    pro = simulate(project(loads, {"spaces": ["zone_0", "zone_1"], "air_flow_fractions": [0.5, 0.5],
                                   "control_space": "zone_1"}))
    heating = np.isin(v(pro, "system", "state"), [1, 2])
    assert np.allclose(v(pro, "zone_1", "temperature")[heating], 21, atol=0.05)
    assert np.all(v(pro, "zone_0", "temperature")[heating] > 21.5)


def test_return_air_control():
    loads = [1500, 3000]
    pro = simulate(project(loads, {"spaces": ["zone_0", "zone_1"], "air_flow_fractions": [0.3, 0.7],
                                   "control": "RETURN_AIR"}))
    heating = np.isin(v(pro, "system", "state"), [1, 2])
    assert heating.sum() > 24
    T_return = 0.3 * v(pro, "zone_0", "temperature") + 0.7 * v(pro, "zone_1", "temperature")
    assert np.allclose(T_return[heating], 21, atol=0.05)
    assert np.allclose(v(pro, "system", "T_RA")[heating], 21, atol=0.05)
    # comfort: both zones have the setpoints of the system
    zones = [z.zone.parameter("name").value for z in pro.component("system").get_zone_setpoints()]
    assert zones == ["zone_0", "zone_1"]


def test_checks():
    sim = osm.Simulation()
    sim.console_print = False
    pro = sim.new_project("p")
    pro.read_dict(project([0, 0], {"spaces": ["zone_0", "zone_1"], "air_flow_fractions": [0.5, 0.4],
                                   "control_space": "zone_9"}))
    errors = " ".join(m.text for m in pro.component("system").check())
    assert "sum 1" in errors and "control_space must be one of its spaces" in errors


def test_heat_recovery():
    """Heat recovery between the outdoor air and the return air: in winter it warms the
    outdoor air (less heating); with the unit cooling and the outdoor air colder than
    the return air, the outdoor air bypasses it."""
    def with_recovery(recovery, loads=(1500, 3000), start="15/01/2001 00:00:00"):
        system = {"spaces": ["zone_0", "zone_1"], "air_flow_fractions": [0.5, 0.5],
                  "outdoor_air_fraction": "0.4"}
        data = project(list(loads), system, start=start)
        if recovery:
            data["components"].insert(0, {"type": "Heat_recovery", "name": "hr",
                                          "sensible_effectiveness": 0.7, "power": 50})
            data["components"][-1]["heat_recovery"] = "hr"
        return simulate(data)

    without, recovery = with_recovery(False), with_recovery(True)
    T_oa = v(recovery, "system", "T_OA")
    on = v(recovery, "system", "F_heat_recovery") == 1
    assert on.sum() > 24
    # the outdoor air after it: T_OA + 0.7 (T_RA - T_OA)
    T_ra = v(recovery, "system", "T_RA")
    assert np.allclose(v(recovery, "system", "T_HR")[on], (T_oa + 0.7 * (T_ra - T_oa))[on], atol=0.01)
    assert np.all(v(recovery, "system", "Q_heat_recovery")[on] > 0)
    assert v(recovery, "system", "Q_sensible").sum() < 0.9 * v(without, "system", "Q_sensible").sum()
    # its power, as air transport
    uses = {(u.carrier, u.service): u.values.sum() for u in recovery.component("system").get_energy_use()}
    assert uses[("ELECTRICITY", "AIR_TRANSPORT")] == pytest.approx(50 * on.sum())
    # cooling with cold outdoor air: bypass
    cooling = with_recovery(True, loads=(-3000, -3000))
    state = v(cooling, "system", "state")
    cold = np.isin(state, [-1, -2]) & (v(cooling, "system", "T_OA") < v(cooling, "system", "T_RA"))
    assert cold.sum() > 0
    assert np.all(v(cooling, "system", "F_heat_recovery")[cold] == 0)


def test_heat_recovery_partial():
    """With a small load, all the recovery would take the zone over the heating setpoint:
    only the part needed is used (partial bypass), the unit does not heat and the
    simulation converges (no on/off between iterations)."""
    data = project([300, 300], {"spaces": ["zone_0", "zone_1"], "air_flow_fractions": [0.5, 0.5],
                                "outdoor_air_fraction": "0.4"})
    data["components"].insert(0, {"type": "Heat_recovery", "name": "hr", "sensible_effectiveness": 0.7})
    data["components"][-1]["heat_recovery"] = "hr"
    pro = simulate(data)
    assert pro._sim_df["converged"].all()
    F = v(pro, "system", "F_heat_recovery")
    partial = (F > 0.01) & (F < 0.99)
    assert partial.sum() > 0
    assert np.allclose(v(pro, "zone_0", "temperature")[partial], 21, atol=0.05)
    assert np.allclose(v(pro, "system", "Q_sensible")[partial], 0, atol=1)


def test_state_of_heating():
    """state 1 heating below the capacity (the zone at the setpoint), 2 at the capacity
    (the zone below it); as in cooling (-1, -2)."""
    pro = simulate(project([1500], {"spaces": "zone_0"}))
    state, T = v(pro, "system", "state"), v(pro, "zone_0", "temperature")
    assert (state == 1).sum() > 0 and np.allclose(T[state == 1], 21, atol=0.05)
    pro = simulate(project([7000], {"spaces": "zone_0"}, days=1))
    state, T = v(pro, "system", "state"), v(pro, "zone_0", "temperature")
    assert (state == 2).sum() > 0 and np.all(T[state == 2] < 20.99)
