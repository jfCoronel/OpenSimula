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
