"""Space thermal_bridges: steady-state conductance (W/K) between outdoor air and the space."""

import json
import pathlib

import numpy as np
import pytest

import opensimula as osm

EXAMPLES = pathlib.Path(osm.__file__).parent / "examples"
UA = 25.0  # W/K


def simulate(thermal_bridges=0.0, extra_ach="0", start="01/01/2001 00:00:00", days=7):
    data = json.loads((EXAMPLES / "05_ideal_system.json").read_text(encoding="utf-8"))
    data["initial_time"] = start
    data["n_time_steps"] = 24 * days
    for c in data["components"]:
        if c["type"] == "File_met":
            c["file_name"] = str(EXAMPLES / pathlib.Path(c["file_name"]).name)
        if c["type"] == "Space":
            c["thermal_bridges"] = thermal_bridges
        if c["type"] == "Space_type":
            c["infiltration"] = f"0.5 * (1 - f) + {extra_ach}"
    sim = osm.Simulation()
    sim.console_print = False
    pro = sim.new_project("p")
    pro.read_dict(data)
    pro.simulate(progress=lambda i, n: None)
    return sim, pro


def values(pro, comp, var):
    return np.asarray(pro.component(comp).variable(var).values)


@pytest.mark.parametrize("start", ["01/01/2001 00:00:00", "01/07/2001 00:00:00"])
def test_thermal_bridges_as_an_equivalent_infiltration(start):
    # UA in W/K is the same as an infiltration of UA / (rho c_p) m³/s
    sim, bridges = simulate(thermal_bridges=UA, start=start)
    ach = UA / (sim.props["RHO_A"] * sim.props["C_PA"]) / 129.6 * 3600
    _, air = simulate(extra_ach=repr(ach), start=start)
    for var in ("temperature", "system_sensible_heat", "surfaces_convective"):
        np.testing.assert_allclose(values(bridges, "office", var), values(air, "office", var),
                                   rtol=1e-6, atol=1e-6, err_msg=var)
    T = values(bridges, "office", "temperature")
    T_ext = values(bridges, "sevilla", "temperature")
    q = values(bridges, "office", "thermal_bridges_heat")
    np.testing.assert_allclose(q, UA * (T_ext - T))
    extra_air = (values(air, "office", "infiltration_sensible_heat")
                 - values(bridges, "office", "infiltration_sensible_heat"))
    np.testing.assert_allclose(q, extra_air, rtol=1e-6, atol=1e-6)


def test_no_thermal_bridges_by_default():
    _, pro = simulate()
    assert pro.component("office").parameter("thermal_bridges").value == 0
    assert not values(pro, "office", "thermal_bridges_heat").any()
