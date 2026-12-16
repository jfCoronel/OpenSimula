"""Project warm_up_days: the days before initial_time are simulated and dropped."""

import json
import pathlib

import numpy as np
import pytest

import opensimula as osm

EXAMPLES = pathlib.Path(osm.__file__).parent / "examples"


def simulate(start, days, warm_up_days=0, name="10_energy_and_comfort"):
    data = json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))
    if name == "06_dx_system":  # Space with a DX system, the floor on the ground
        data["components"].append({"type": "Material", "name": "soil", "conductivity": 1.9,
                                   "density": 1490, "specific_heat": 1800})
        for c in data["components"]:
            if c["name"] == "floor_surface":
                c.update(surface_type="UNDERGROUND", ground_material="soil")
    data["initial_time"] = start
    data["n_time_steps"] = 24 * days
    data["warm_up_days"] = warm_up_days
    for c in data["components"]:
        if c["type"] in ("File_met", "File_data"):
            c["file_name"] = str(EXAMPLES / pathlib.Path(c["file_name"]).name)
    sim = osm.Simulation()
    sim.console_print = False
    pro = sim.new_project("p")
    pro.read_dict(data)
    steps = []
    pro.simulate(progress=lambda i, n: steps.append(n))
    return pro, steps


def all_variables(pro):
    return {(comp.parameter("name").value, key): var.values
            for comp in pro.component_list()
            for key, var in comp.variable_dict().items()}


@pytest.fixture(scope="module", params=["10_energy_and_comfort", "06_dx_system"])
def runs(request):
    # 7 days of warm-up before 8 January = the last 7 days of a run from 1 January
    long, _ = simulate("01/01/2001 00:00:00", days=14, name=request.param)
    warm, steps = simulate("08/01/2001 00:00:00", days=7, warm_up_days=7, name=request.param)
    return long, warm, steps


def test_warm_up_equals_the_previous_days_simulated(runs):
    long, warm, _ = runs
    long_vars, warm_vars = all_variables(long), all_variables(warm)
    assert long_vars.keys() == warm_vars.keys()
    n = 24 * 7
    for key, values in warm_vars.items():
        if key[0] in ("energy", "comfort"):  # indicators: computed on the period
            continue
        assert len(values) == n, key
        np.testing.assert_allclose(values, long_vars[key][n:], rtol=1e-9, atol=1e-9,
                                   err_msg=str(key))


def test_dates_and_indicators_of_the_period_only(runs):
    long, warm, steps = runs
    assert steps[-1] == 24 * 14  # progress counts the warm-up
    assert len(warm.simulation_dataframe()) == 24 * 7
    assert warm.simulation_dataframe()["dates"].iloc[0] == warm.dates()[0]
    assert warm.dates()[0].day == 8
    for comp in warm.component_list():
        if comp.parameter("type").value in ("Energy_indicators", "Comfort_indicators"):
            for var in comp.variable_dict().values():
                assert len(var.values) == 24 * 7
    # the indicators of the period are those of the last week of the long run
    energy = [c for c in warm.component_list()
              if c.parameter("type").value == "Energy_indicators"]
    for comp in energy:
        name = comp.parameter("name").value
        for key, var in comp.variable_dict().items():
            np.testing.assert_allclose(
                var.values, long.component(name).variable(key).values[24 * 7:],
                rtol=1e-9, atol=1e-9, err_msg=key)


def test_warm_up_before_1_january_wraps_the_weather():
    # warms up with the end of December of the typical year
    pro, _ = simulate("01/01/2001 00:00:00", days=2, warm_up_days=3)
    met = [c for c in pro.component_list() if c.parameter("type").value == "File_met"][0]
    T = met.variable("temperature").values
    assert len(T) == 48
    cold, _ = simulate("01/01/2001 00:00:00", days=2)
    np.testing.assert_allclose(T, cold.component(met.parameter("name").value)
                               .variable("temperature").values)


def test_file_data_simulation_rows_start_at_the_period():
    sim = osm.Simulation()
    sim.console_print = False
    pro = sim.new_project("p")
    pro.read_dict({"name": "p", "time_step": 3600, "n_time_steps": 48, "warm_up_days": 1,
                   "components": [{"type": "File_data", "name": "datas", "file_type": "CSV",
                                   "file_name": str(pathlib.Path(__file__).parent
                                                    / "data_example.csv"),
                                   "file_step": "SIMULATION"}]})
    pro.simulate(progress=lambda i, n: None)
    t = pro.component("datas").variable("temperature").values
    assert len(t) == 48
    assert t[0] == 15.1
    assert t[-1] == 13.6
