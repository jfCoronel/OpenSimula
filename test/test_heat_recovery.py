"""Heat_recovery in an HVAC_MZW_system: a primary air unit (100 % outdoor air, without
coils) with heat recovery, serving two zones with their own terminal systems."""

import pathlib

import numpy as np
import pytest

import opensimula as osm

EX = pathlib.Path(osm.__file__).parent / "examples"


def project(recovery=None, coils=False, days=7, start="01/01/2001 00:00:00", latent=0.0,
            setpoints=("16", "22")):
    components = [
        {"type": "File_met", "name": "sevilla", "file_type": "MET", "file_name": str(EX / "sevilla.met")},
        {"type": "Fan", "name": "supply_fan", "nominal_air_flow": 0.2, "nominal_pressure": 300,
         "nominal_power": 100},
        {"type": "Fan", "name": "return_fan", "nominal_air_flow": 0.2, "nominal_pressure": 200,
         "nominal_power": 70},
    ]
    for name, load in (("zone_1", "-500"), ("zone_2", "-1500")):
        components.append({"type": "Load_space", "name": name, "sensible_load": load,
                           "latent_load": "200", "floor_area": 50, "infiltration": "0",
                           "load_infiltration": "0", "envelope_conductance": 1.5})
        components.append({"type": "HVAC_perfect_system", "name": f"terminal_{name[-1]}", "spaces": name,
                           "heating_setpoint": "21", "cooling_setpoint": "25"})
    ahu = {"type": "HVAC_MZW_system", "name": "ahu", "spaces": ["zone_1", "zone_2"],
           "air_flow_fractions": [0.5, 0.5], "return_air_flow_fractions": [0.5, 0.5],
           "air_flow": 0.2, "return_air_flow": 0.2, "outdoor_air_fraction": "1",
           "supply_fan": "supply_fan", "return_fan": "return_fan",
           "supply_heating_setpoint": setpoints[0], "supply_cooling_setpoint": setpoints[1]}
    if recovery is not None:
        components.append({"type": "Heat_recovery", "name": "recovery", "sensible_effectiveness": 0.7,
                           "latent_effectiveness": latent, "power": 20, "control": recovery})
        ahu["heat_recovery"] = "recovery"
    if coils:
        components.append({"type": "Water_coil", "name": "heating_coil", "nominal_air_flow": 0.2,
                           "nominal_heating_capacity": 3000, "nominal_heating_water_flow": 0.1})
        ahu["heating_coil"] = "heating_coil"
    components.append(ahu)
    return {"name": "hr", "time_step": 3600, "n_time_steps": 24 * days, "initial_time": start,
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


def test_mixed_air_between_the_supply_setpoints():
    """Regression: with the mixed air between the supply setpoints the coils give
    nothing (Q_required was not set: an error in the first time step, or the load of
    the previous iteration)."""
    pro = simulate(project(coils=True, days=3, setpoints=("10", "30")))
    T_MA = v(pro, "ahu", "T_MA")
    band = (T_MA > 10) & (T_MA < 30)
    assert band.sum() > 0
    assert np.all(v(pro, "ahu", "Q_sensible")[band] == 0)
    assert np.all(v(pro, "ahu", "state")[band] == 3)


def test_recovery_always_on():
    pro = simulate(project("NONE", days=3))
    T_OA, T_HR, T_RA, T_EA = (v(pro, "ahu", k) for k in ("T_OA", "T_HR", "T_RA", "T_EA"))
    cp = pro._sim_.props["C_PA"]
    # the outdoor air flow of the recovery (that of the iteration) and the exhaust one
    m_oa = v(pro, "ahu", "Q_heat_recovery") / (cp * (T_HR - T_OA))
    m_ex = v(pro, "ahu", "m_exhaust_air_flow")
    assert np.allclose(m_oa, v(pro, "ahu", "m_air_flow") * v(pro, "ahu", "outdoor_air_fraction"), rtol=0.02)
    assert np.all(v(pro, "ahu", "F_heat_recovery") == 1)
    # effectiveness on the smaller flow, and the heat of one stream is that of the other
    m_min = np.minimum(m_oa, m_ex)
    assert np.allclose(T_HR, T_OA + 0.7 * m_min / m_oa * (T_RA - T_OA))
    assert np.allclose(m_oa * (T_HR - T_OA), m_ex * (T_RA - T_EA))
    # 100 % outdoor air without coils: the mixed air is the outdoor air after the recovery
    assert np.allclose(v(pro, "ahu", "T_MA"), T_HR)
    assert np.all(v(pro, "ahu", "state") == 3) and np.all(v(pro, "ahu", "Q_sensible") == 0)


def test_bypass_towards_the_supply_setpoints():
    """In winter the zones (with large internal gains) need cold: the recovery is used
    only up to the heating supply setpoint, and less heating is left to the terminals
    than without recovery."""
    none = simulate(project(None, days=7))
    always = simulate(project("NONE", days=7))
    pro = simulate(project("SUPPLY_SETPOINTS", days=7))
    F = v(pro, "ahu", "F_heat_recovery")
    partial = (F > 0) & (F < 1)
    assert partial.sum() > 0 and np.any(F == 0)
    fan_dT = v(pro, "ahu", "T_SA") - v(pro, "ahu", "T_MA")
    assert np.allclose((v(pro, "ahu", "T_MA") + fan_dT)[partial], 16, atol=1e-6)
    # never beyond the setpoints because of the recovery
    T_SA = v(pro, "ahu", "T_SA")
    assert np.all(T_SA[F > 0] <= 16 + 1e-6)

    def terminals(p, sign):
        return sum(np.clip(sign * v(p, f"terminal_{i}", "Q_sensible"), 0, None).sum() for i in (1, 2))
    # always on: it warms the air the zones must cool; with the bypass much less cooling
    assert terminals(pro, -1) < 0.5 * terminals(always, -1)
    assert terminals(pro, 1) < terminals(none, 1)


def test_summer_recovery_cools_the_outdoor_air():
    pro = simulate(project("SUPPLY_SETPOINTS", days=7, start="15/07/2001 00:00:00"))
    hot = v(pro, "ahu", "T_OA") > 26
    assert hot.sum() > 10
    assert np.all(v(pro, "ahu", "T_HR")[hot] < v(pro, "ahu", "T_OA")[hot])
    assert np.all(v(pro, "ahu", "Q_heat_recovery")[hot] < 0)


def test_latent_effectiveness():
    pro = simulate(project("NONE", days=3, latent=0.6))
    w_OA = np.asarray(pro.component("sevilla").variable("abs_humidity").values[:72], dtype=float)
    w_HR, w_RA = v(pro, "ahu", "w_HR"), v(pro, "ahu", "w_RA")
    cp = pro._sim_.props["C_PA"]
    m_oa = v(pro, "ahu", "Q_heat_recovery") / (cp * (v(pro, "ahu", "T_HR") - v(pro, "ahu", "T_OA")))
    m_min = np.minimum(m_oa, v(pro, "ahu", "m_exhaust_air_flow"))
    assert np.allclose(w_HR, w_OA + 0.6 * m_min / m_oa * (w_RA - w_OA))
    assert np.allclose(v(pro, "ahu", "Q_heat_recovery_latent"),
                       m_oa * (w_HR - w_OA) / 1000 * pro._sim_.props["LAMBDA"])


def test_energy_and_comfort():
    data = project("SUPPLY_SETPOINTS", days=3)
    data["components"] += [{"type": "Energy_indicators", "name": "energy"},
                           {"type": "Comfort_indicators", "name": "comfort"}]
    pro = simulate(data)
    uses = pro.component("ahu").get_energy_use()
    transport = sum(u.values for u in uses if u.service == "AIR_TRANSPORT")
    power = v(pro, "ahu", "heat_recovery_power")
    assert np.allclose(power, np.where(v(pro, "ahu", "F_heat_recovery") > 0, 20, 0))
    assert np.allclose(transport, v(pro, "ahu", "supply_fan_power") + v(pro, "ahu", "return_fan_power") + power)
    # the primary air unit does not control the zones: their setpoints are those of the
    # terminals (21-25 °C), held by the ideal systems
    assert pro.component("ahu").get_zone_setpoints() == []
    control = next(iter(pro.component("comfort")._controls().values()))
    assert np.all(control.heating_setpoint == 21) and np.all(control.cooling_setpoint == 25)
    assert not np.any(v(pro, "comfort", "building_outside"))


def test_effectiveness_expressions():
    """The nominal effectiveness corrected by an expression of the flows and the inlet
    temperatures: at twice the nominal flow, 0.7 * (1 - 0.2) = 0.56."""
    data = project("NONE", days=2, latent=0.5)
    for c in data["components"]:
        if c["name"] == "recovery":
            c.update({"nominal_air_flow": 0.1, "sensible_effectiveness_expression": "1 - 0.2*(F_o - 1)",
                      "latent_effectiveness_expression": "1 + 0.01*(T_e - T_o)"})
    pro = simulate(data)
    T_OA, T_HR, T_RA = (v(pro, "ahu", k) for k in ("T_OA", "T_HR", "T_RA"))
    cp = pro._sim_.props["C_PA"]
    m_oa = v(pro, "ahu", "Q_heat_recovery") / (cp * (T_HR - T_OA))
    m_ex = v(pro, "ahu", "m_exhaust_air_flow")
    F_o = m_oa / pro._sim_.props["RHO_A"] / 0.1
    assert np.allclose(F_o, 2, rtol=0.03)
    eps = 0.7 * (1 - 0.2 * (F_o - 1))
    assert np.allclose(T_HR, T_OA + eps * np.minimum(m_oa, m_ex) / m_oa * (T_RA - T_OA))
    w_OA = np.asarray(pro.component("sevilla").variable("abs_humidity").values[:48], dtype=float)
    eps_l = 0.5 * (1 + 0.01 * (T_RA - T_OA))
    assert np.allclose(v(pro, "ahu", "w_HR"),
                       w_OA + eps_l * np.minimum(m_oa, m_ex) / m_oa * (v(pro, "ahu", "w_RA") - w_OA))
    # the default expressions: the nominal effectiveness, also with nominal_air_flow 0
    recovery = pro.component("recovery")
    recovery.parameter("sensible_effectiveness_expression").value = "1"
    assert recovery.effectiveness(0.24, 5, 0.24, 22)[0] == pytest.approx(0.7)
    recovery.parameter("sensible_effectiveness_expression").value = "3"
    assert recovery.effectiveness(0.24, 5, 0.24, 22)[0] == 1.0  # at most 1
