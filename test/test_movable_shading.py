"""Movable shading of the openings: `shading_factor` of Opening_type, the fraction of
the solar radiation on an opening that goes through its shading, an expression of month,
hour, T_ext and E_sol (the irradiance on the opening)."""

import json
import pathlib

import numpy as np

import opensimula as osm

EX = pathlib.Path(osm.__file__).parent / "examples"


def office(shading=None, start="01/07/2001 00:00:00", days=5):
    """The office of example 04 (two south windows), free floating."""
    d = json.loads((EX / "04_windows_and_gains.json").read_text(encoding="utf-8"))
    d["initial_time"], d["n_time_steps"] = start, 24 * days
    for c in d["components"]:
        if c["type"] in ("File_met", "File_data"):
            c["file_name"] = str(EX / pathlib.Path(c["file_name"]).name)
        if c["type"] == "Opening_type" and shading is not None:
            c["shading_factor"] = shading
    return d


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


def test_constant_shading_factor():
    """Half of the radiation through the window (and absorbed by it); the incident
    radiation does not change."""
    free = simulate(office())
    shaded = simulate(office("0.5"))
    w = "south_window_1"
    assert np.allclose(v(free, w, "shading_factor"), 1)
    assert np.allclose(v(shaded, w, "shading_factor"), 0.5)
    assert np.allclose(v(shaded, w, "E_dir"), v(free, w, "E_dir"))
    for variable in ("E_dir_tra", "E_dif_tra"):
        assert np.allclose(v(shaded, w, variable), 0.5 * v(free, w, variable))
    assert v(shaded, "office", "temperature").max() < v(free, "office", "temperature").max() - 1


def test_shading_in_summer_with_much_sun():
    """An expression with the month and the irradiance: in summer, with more than
    300 W/m² on the window, only 8 % of the radiation goes through."""
    expression = "0.08 if 6 <= month <= 9 and E_sol > 300 else 1"
    for start, summer in (("01/07/2001 00:00:00", True), ("01/01/2001 00:00:00", False)):
        free = simulate(office(start=start))
        pro = simulate(office(expression, start=start))
        w = "south_window_1"
        E_sol = v(free, w, "E_dir") + v(free, w, "E_dif")
        expected = np.where(summer & (E_sol > 300), 0.08, 1.0)
        assert np.allclose(v(pro, w, "shading_factor"), expected)
        assert (expected < 1).any() == summer
        assert np.allclose(v(pro, w, "E_dir_tra"), expected * v(free, w, "E_dir_tra"))


def test_shading_factor_is_limited():
    pro = simulate(office("1.5 - 2 * (hour > 12)", days=1))
    f = v(pro, "south_window_1", "shading_factor")
    assert f.min() == 0 and f.max() == 1
